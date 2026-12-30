package org.dsrvm.external;

import java.io.BufferedReader;
import java.io.FileReader;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.snlab.flash.ModelManager.ConflictFreeChanges;
import org.snlab.flash.ModelManager.InverseModel;
import org.snlab.flash.CE2D.EarlyDetector;
import org.snlab.flash.CE2D.PropertyChecker;
import org.snlab.flash.CE2D.Setting;
import org.snlab.network.Device;
import org.snlab.network.Network;
import org.snlab.network.Port;
import org.snlab.network.Rule;

/**
 * A narrow adapter over the pinned Flash public model API.
 *
 * It uses Flash's InverseModel for batched forwarding-table changes and the
 * native CE2D EarlyDetector on newly closed devices. A separate
 * PropertyChecker.checkLoop pass is retained as a full-model snapshot oracle.
 * The early detector and snapshot oracle are reported separately.
 */
public final class FlashLoopAdapter {
    private static final String DROP = "__DSRVM_DROP__";

    private static final class RuleSpec {
        final int id;
        final String device;
        final long address;
        final int prefix;
        final String out;

        RuleSpec(int id, String device, long address, int prefix, String out) {
            this.id = id;
            this.device = device;
            this.address = address;
            this.prefix = prefix;
            this.out = out;
        }
    }

    private static final class Batch {
        final String id;
        final List<String[]> operations = new ArrayList<>();
        Batch(String id) { this.id = id; }
    }

    private static Port outputPort(Network network, Map<String, Device> devices, RuleSpec spec) {
        Device source = devices.get(spec.device);
        if (source == null) throw new IllegalArgumentException("unknown rule device " + spec.device);
        if ("__drop__".equals(spec.out)) {
            Port drop = source.getPort(DROP);
            return drop != null ? drop : source.addPort(DROP);
        }
        if (!devices.containsKey(spec.out)) {
            throw new IllegalArgumentException("unknown next-hop device " + spec.out);
        }
        return source.getPort(spec.device + ">" + spec.out);
    }

    private static Rule makeRule(Network network, Map<String, Device> devices, RuleSpec spec) {
        return new Rule(devices.get(spec.device), spec.address, spec.prefix,
                outputPort(network, devices, spec));
    }

    private static void debugLoopCyclePredicates(
            Map<String, Device> devices, Map<Port, HashSet<Integer>> portToPredicate) {
        // Diagnostic for the four-hop positive-loop workload used by the k=4
        // external-baseline smoke test. Enabled only with -Dflash.debugCycle=true.
        String[][] edges = {
            {"edge-0-0", "agg-0-0"},
            {"agg-0-0", "edge-0-1"},
            {"edge-0-1", "agg-0-1"},
            {"agg-0-1", "edge-0-0"}
        };
        Set<Integer> common = null;
        for (String[] edge : edges) {
            String src = edge[0], dst = edge[1];
            Port port = devices.get(src).getPort(src + ">" + dst);
            HashSet<Integer> labels = portToPredicate.get(port);
            String peer = port.getPeerDevice() == null
                    ? "null" : port.getPeerDevice().getName();
            System.out.printf(
                    "DEBUG_CYCLE edge=%s->%s peer=%s labels=%s%n",
                    src, dst, peer, labels == null ? "null" : labels.toString());
            if (labels == null) {
                common = new HashSet<>();
            } else if (common == null) {
                common = new HashSet<>(labels);
            } else {
                common.retainAll(labels);
            }
        }
        System.out.printf("DEBUG_CYCLE common_predicate_ids=%s%n",
                common == null ? "null" : common.toString());
    }


    @SuppressWarnings("unchecked")
    private static void seedPreviouslyClosed(EarlyDetector detector, Set<Device> devices)
            throws ReflectiveOperationException {
        // The pinned Flash detector keeps this set private and monotonic for
        // one epoch. For each DSRVM batch we create a fresh detector, mark
        // untouched devices as already closed, and pass updated devices as
        // newClosed. This preserves the detector's intended epoch semantics.
        Field field = EarlyDetector.class.getDeclaredField("closedDevices");
        field.setAccessible(true);
        Set<Device> closed = (Set<Device>) field.get(detector);
        closed.addAll(devices);
    }

    private static RuleSpec parseRule(String[] t, int offset) {
        return new RuleSpec(
                Integer.parseInt(t[offset]),
                t[offset + 1],
                Long.parseLong(t[offset + 2]),
                Integer.parseInt(t[offset + 3]),
                t[offset + 4]);
    }

    private static Map<String, Object> readWorkload(String filename) throws Exception {
        List<String> devices = new ArrayList<>();
        List<String[]> links = new ArrayList<>();
        Map<Integer, RuleSpec> initial = new HashMap<>();
        List<Batch> batches = new ArrayList<>();
        Batch activeBatch = null;

        try (BufferedReader reader = new BufferedReader(new FileReader(filename))) {
            String line;
            while ((line = reader.readLine()) != null) {
                String trimmed = line.trim();
                if (trimmed.isEmpty() || trimmed.startsWith("#")) continue;
                String[] t = trimmed.split("\\s+");
                switch (t[0]) {
                    case "DEVICE":
                        devices.add(t[1]);
                        break;
                    case "LINK":
                        links.add(new String[] {t[1], t[2], t[3], t[4]});
                        break;
                    case "RULE": {
                        RuleSpec spec = parseRule(t, 1);
                        if (initial.put(spec.id, spec) != null) {
                            throw new IllegalArgumentException("duplicate initial rule " + spec.id);
                        }
                        break;
                    }
                    case "BATCH":
                        if (activeBatch != null) throw new IllegalArgumentException("nested batch");
                        activeBatch = new Batch(t[1]);
                        batches.add(activeBatch);
                        break;
                    case "END":
                        if (activeBatch == null) throw new IllegalArgumentException("END outside batch");
                        activeBatch = null;
                        break;
                    case "ADD":
                    case "REPLACE":
                    case "REMOVE":
                        if (activeBatch == null) throw new IllegalArgumentException("update outside batch");
                        activeBatch.operations.add(t);
                        break;
                    default:
                        throw new IllegalArgumentException("unknown input row: " + trimmed);
                }
            }
        }
        if (activeBatch != null) throw new IllegalArgumentException("unterminated batch");
        Map<String, Object> out = new HashMap<>();
        out.put("devices", devices);
        out.put("links", links);
        out.put("initial", initial);
        out.put("batches", batches);
        return out;
    }

    @SuppressWarnings("unchecked")
    public static void main(String[] args) throws Exception {
        if (args.length != 1) {
            System.err.println("Usage: FlashLoopAdapter <flash-workload.txt>");
            System.exit(2);
        }

        Map<String, Object> workload = readWorkload(args[0]);
        List<String> names = (List<String>) workload.get("devices");
        List<String[]> links = (List<String[]>) workload.get("links");
        Map<Integer, RuleSpec> initial = (Map<Integer, RuleSpec>) workload.get("initial");
        List<Batch> batches = (List<Batch>) workload.get("batches");

        long buildStart = System.nanoTime();
        Network network = new Network("DSRVM-RQ2");
        Map<String, Device> devices = new HashMap<>();

        // Flash's network loaders assign every device a dense, unique UID
        // before constructing InverseModel. PersistentPorts relies on the
        // invariant 0 <= uid < Device.cnt; omitting this initialization leaves
        // every UID at 0 and Device.cnt at 0, causing subMap(from > to) during
        // the first model update.
        Device.cnt = 0;
        for (String name : names) {
            Device d = network.addDevice(name);
            d.uid = Device.cnt++;
            devices.put(name, d);
        }
        if (Device.cnt != devices.size()) {
            throw new IllegalStateException(
                    "Flash device UID initialization failed: cnt=" + Device.cnt
                    + ", devices=" + devices.size());
        }
        for (String[] link : links) {
            network.addLink(link[0], link[1], link[2], link[3]);
        }

        InverseModel model = new InverseModel(network);
        Map<Integer, Rule> active = new HashMap<>();
        List<Rule> initialRules = new ArrayList<>();
        for (RuleSpec spec : initial.values()) {
            Rule r = makeRule(network, devices, spec);
            active.put(spec.id, r);
            initialRules.add(r);
        }
        ConflictFreeChanges initialChanges = model.insertMiniBatch(initialRules);
        model.update(initialChanges);
        long built = System.nanoTime();
        long buildMs = built - buildStart;
        Map<Integer, RuleSpec> activeSpecs = new HashMap<>(initial);
        PropertyChecker initialChecker = new PropertyChecker();
        initialChecker.checkLoop(network, model.getPortToPredicate(), null);
        long initialChecked = System.nanoTime();

        System.out.printf(
                "BUILD build_ms=%.6f verify_ms=%.6f%n",
                buildMs / 1e6, (initialChecked - built) / 1e6);
        System.out.printf(
                "SNAP index=0 event=initial maintenance_ms=0.000000 early_detect_ms=0.000000 "
                + "early_found=0 full_verify_ms=%.6f loop=%d%n",
                (initialChecked - built) / 1e6, initialChecker.hasLoop ? 1 : 0);

        int snapshot = 0;
        for (Batch batch : batches) {
            long maintenanceStart = System.nanoTime();
            List<Rule> insertions = new ArrayList<>();
            List<Rule> deletions = new ArrayList<>();
            Set<Device> newClosed = new HashSet<>();
            boolean hasReplacement = false;
            for (String[] t : batch.operations) {
                switch (t[0]) {
                    case "ADD": {
                        RuleSpec spec = parseRule(t, 1);
                        if (active.containsKey(spec.id)) {
                            throw new IllegalArgumentException("ADD of active rule " + spec.id);
                        }
                        Rule r = makeRule(network, devices, spec);
                        insertions.add(r);
                        active.put(spec.id, r);
                        activeSpecs.put(spec.id, spec);
                        newClosed.add(devices.get(spec.device));
                        break;
                    }
                    case "REMOVE": {
                        int id = Integer.parseInt(t[1]);
                        Rule old = active.remove(id);
                        RuleSpec oldSpec = activeSpecs.remove(id);
                        if (old == null || oldSpec == null) {
                            throw new IllegalArgumentException("REMOVE of missing rule " + id);
                        }
                        deletions.add(old);
                        newClosed.add(devices.get(oldSpec.device));
                        break;
                    }
                    case "REPLACE": {
                        hasReplacement = true;
                        RuleSpec spec = parseRule(t, 1);
                        Rule old = active.get(spec.id);
                        RuleSpec oldSpec = activeSpecs.get(spec.id);
                        if (old == null || oldSpec == null) {
                            throw new IllegalArgumentException("REPLACE of missing rule " + spec.id);
                        }
                        deletions.add(old);
                        Rule replacement = makeRule(network, devices, spec);
                        insertions.add(replacement);
                        active.put(spec.id, replacement);
                        activeSpecs.put(spec.id, spec);
                        newClosed.add(devices.get(oldSpec.device));
                        newClosed.add(devices.get(spec.device));
                        break;
                    }
                    default:
                        throw new IllegalArgumentException("unsupported op " + t[0]);
                }
            }

            if (hasReplacement) {
                // In the pinned Flash revision, miniBatch() first inserts the
                // replacement rule into IndexedRules and only then removes the
                // old rule. For an equal-prefix/equal-priority replacement,
                // identifyChangesDeletion() can therefore see the replacement
                // as an overlap and fail to emit the old-action withdrawal.
                // Apply the logical batch as two unobserved internal phases:
                // withdraw all old rules, then install all new rules. No
                // detector/checker runs between phases; the externally visible
                // snapshot remains the completed source batch.
                if (!deletions.isEmpty()) {
                    ConflictFreeChanges withdrawals =
                            model.miniBatch(new ArrayList<>(), deletions);
                    model.update(withdrawals);
                }
                if (!insertions.isEmpty()) {
                    ConflictFreeChanges installations =
                            model.insertMiniBatch(insertions);
                    model.update(installations);
                }
            } else {
                ConflictFreeChanges changes = model.miniBatch(insertions, deletions);
                model.update(changes);
            }
            if (Boolean.getBoolean("flash.debugCycle") && "loop-insert".equals(batch.id)) {
                debugLoopCyclePredicates(devices, model.getPortToPredicate());
            }
            long maintained = System.nanoTime();

            // This is Flash's native CE2D early detector. The set of newly
            // closed devices is the set touched by this complete RQ2 batch.
            EarlyDetector earlyDetector = new EarlyDetector();
            earlyDetector.useSingleThread = true;
            Set<Device> unchangedClosed = new HashSet<>(devices.values());
            unchangedClosed.removeAll(newClosed);
            long earlyStart = System.nanoTime();
            seedPreviouslyClosed(earlyDetector, unchangedClosed);
            earlyDetector.detectLoop(
                    new Setting(0, 0, earlyStart), network, newClosed,
                    model.getPortToPredicate(), null);
            long earlyChecked = System.nanoTime();

            // A fresh full checker is retained as a snapshot oracle only.
            PropertyChecker checker = new PropertyChecker();
            checker.checkLoop(network, model.getPortToPredicate(), null);
            long fullChecked = System.nanoTime();

            snapshot++;
            System.out.printf(
                    "SNAP index=%d event=%s maintenance_ms=%.6f early_detect_ms=%.6f "
                    + "early_found=%d full_verify_ms=%.6f loop=%d%n",
                    snapshot, batch.id,
                    (maintained - maintenanceStart) / 1e6,
                    (earlyChecked - earlyStart) / 1e6,
                    earlyDetector.hasLoop() ? 1 : 0,
                    (fullChecked - earlyChecked) / 1e6,
                    checker.hasLoop ? 1 : 0);
        }
    }
}
