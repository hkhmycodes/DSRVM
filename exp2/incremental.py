"""Online evaluation of the DSRVM transition relation for IPv4 prefix rules."""

from bisect import bisect_left
from collections import Counter

from common import DROP


IPV4_END = 1 << 32


def prefix_bounds(prefix):
    return int(prefix.network_address), int(prefix.broadcast_address) + 1


class PrefixTable:
    """Index the rules of one device by prefix length and network address."""

    def __init__(self):
        self.by_length = {}
        self.lengths = ()

    def add(self, rule_id, prefix, port):
        length = prefix.prefixlen
        if length not in self.by_length:
            self.by_length[length] = {}
            self.lengths = tuple(sorted(self.by_length, reverse=True))
        rules = self.by_length[length].setdefault(int(prefix.network_address), {})
        rules[rule_id] = port

    def remove(self, rule_id, prefix):
        length = prefix.prefixlen
        address = int(prefix.network_address)
        networks = self.by_length[length]
        rules = networks[address]
        del rules[rule_id]
        if not rules:
            del networks[address]
        if not networks:
            del self.by_length[length]
            self.lengths = tuple(sorted(self.by_length, reverse=True))

    def resolve(self, address):
        for length in self.lengths:
            shift = 32 - length
            rules = self.by_length[length].get(address >> shift << shift)
            if rules:
                return rules[min(rules)]
        return DROP


class PacketClass:
    """Forwarding actions and cached graph observations for one address interval."""

    __slots__ = ("actions", "observations")

    def __init__(self, actions):
        self.actions = actions
        self.observations = {}

    def verify(self, track, names):
        if track not in self.observations:
            successors = [target for target, _ in self.actions]
            sink = len(names)
            if track == "loop":
                # Once a walk hits a classified node, its entire prefix has
                # that node's outcome. Repeating a node marks the walk looping.
                looping = [None] * sink + [False]
                for source in range(sink):
                    current = source
                    visited = set()
                    while looping[current] is None and current not in visited:
                        visited.add(current)
                        current = successors[current]
                    enters_cycle = looping[current] is not False
                    for device in visited:
                        looping[device] = enters_cycle
                result = sorted(name for device, name in enumerate(names) if looping[device])
            else:
                result = []
                for source, name in enumerate(names):
                    current = successors[source]
                    visited = {source}
                    while current != sink and current not in visited:
                        result.append((name, names[current]))
                        visited.add(current)
                        current = successors[current]
                result.sort()
            self.observations[track] = tuple(result)
        return self.observations[track]


def predecessor_set(predecessors, seeds, other=None):
    """Return the seeds and all their ancestors in one or both graphs."""
    seen = pending = seeds
    while pending:
        bit = pending & -pending
        pending ^= bit
        device = bit.bit_length() - 1
        parents = predecessors[device]
        if other is not None:
            parents |= other[device]
        added = parents & ~seen
        pending |= added
        seen |= added
    return seen


class SourcePacketClass(PacketClass):
    """An interval with reverse edges and cached verdicts for each source."""

    __slots__ = ("successors", "predecessors", "looping", "reach", "safe_sources")

    def __init__(self, actions, successors=None, predecessors=None):
        super().__init__(actions)
        if successors is None:
            successors = tuple(target for target, _ in actions)
            predecessors = [0] * (len(actions) + 1)
            for device, target in enumerate(successors):
                predecessors[target] |= 1 << device
        self.successors = successors
        self.predecessors = tuple(predecessors)
        self.looping = None
        self.reach = None
        self.safe_sources = 0

    def updated(self, actions, edits):
        successors = list(self.successors)
        predecessors = list(self.predecessors)
        changed = 0
        for device, (target, _) in edits:
            old_target = self.successors[device]
            if old_target != target:
                bit = 1 << device
                changed |= bit
                successors[device] = target
                predecessors[old_target] &= ~bit
                predecessors[target] |= bit

        updated = SourcePacketClass(actions, tuple(successors), predecessors)
        if not changed:
            # Reachability and loop checks observe the successor, not its port.
            updated.looping = self.looping
            updated.reach = self.reach
            updated.observations = self.observations.copy()
            return updated

        safe = predecessor_set(predecessors, changed, self.predecessors)
        updated.safe_sources = safe
        if self.looping is not None:
            # An unchanged node in the safe set still takes its next step
            # within the set. Only changed nodes can lead to a cached outcome
            # outside it. The sink is also outside and is always loop-free.
            acyclic_exits = 0
            for device, (target, _) in edits:
                bit = 1 << device
                if bit & changed and not (1 << target) & (safe | self.looping):
                    acyclic_exits |= bit
            looping = 0 if acyclic_exits == changed else safe & ~predecessor_set(
                predecessors, acyclic_exits)
            updated.looping = (self.looping & ~safe) | looping
            if updated.looping == self.looping and "loop" in self.observations:
                updated.observations["loop"] = self.observations["loop"]

        if self.reach is not None:
            reach = list(self.reach)
            pending = safe
            while pending:
                bit = pending & -pending
                pending ^= bit
                source = bit.bit_length() - 1
                reach[source] = updated.reachable(source, safe, self.reach)
            updated.reach = tuple(reach)
            if updated.reach == self.reach and "reach" in self.observations:
                updated.observations["reach"] = self.observations["reach"]
        return updated

    def reachable(self, source, safe=None, previous=None):
        sink = len(self.actions)
        source_bit = 1 << source
        visited = source_bit
        current = self.successors[source]
        while current != sink:
            bit = 1 << current
            if visited & bit:
                break
            visited |= bit
            if safe is not None and not safe & bit:
                # The safe set contains every predecessor that can enter it.
                visited |= previous[current]
                break
            current = self.successors[current]
        return visited & ~source_bit

    def verify(self, track, names):
        if track not in self.observations:
            if track == "loop":
                if self.looping is None:
                    sink = 1 << len(names)
                    self.looping = (sink - 1) & ~predecessor_set(self.predecessors, sink)
                result = sorted(name for device, name in enumerate(names)
                                if self.looping & (1 << device))
            else:
                if self.reach is None:
                    self.reach = tuple(self.reachable(source) for source in range(len(names)))
                result = []
                for source, mask in enumerate(self.reach):
                    while mask:
                        bit = mask & -mask
                        mask ^= bit
                        result.append((names[source], names[bit.bit_length() - 1]))
                result.sort()
            self.observations[track] = tuple(result)
        return self.observations[track]


def _serialise_device_table(table):
    """Compact, pickle-friendly longest-prefix index for a worker process."""
    levels = []
    for length in table.lengths:
        entries = []
        for network, rules in table.by_length[length].items():
            rule_id = min(rules)
            entries.append((network, rules[rule_id]))
        levels.append((length, tuple(entries)))
    return tuple(levels)


def _resolve_device_work(task):
    """Worker: compute one device's transition slice for selected intervals."""
    device, levels, link_targets, queries, sink = task
    maps = {length: dict(entries) for length, entries in levels}
    lengths = tuple(length for length, _ in levels)
    links = dict(link_targets)
    result = []
    for index, address in queries:
        port = DROP
        for length in lengths:
            shift = 32 - length
            network = (address >> shift) << shift
            candidate = maps[length].get(network)
            if candidate is not None:
                port = candidate
                break
        result.append((index, (links.get(port, sink), port)))
    return device, result


def _update_packet_class_work(task):
    """Worker: apply one packet-class graph update and maintain its Safe Set."""
    index, old, actions, edits, selective = task
    if selective:
        updated = old.updated(actions, edits)
    else:
        updated = PacketClass(actions)
    return index, updated


def _verify_packet_class_work(task):
    """Worker: calculate a packet-class verdict and return its updated cache."""
    index, packet_class, track, names = task
    packet_class.verify(track, names)
    return index, packet_class


def _executor_chunksize(executor, task_count):
    """Bound scheduling overhead while leaving several chunks per worker."""
    workers = max(1, getattr(executor, "_max_workers", 1))
    return max(1, (task_count + workers * 4 - 1) // (workers * 4))


class CumulativeModel:
    """Online relation with device-local updates and optional worker orchestration.

    Each device worker owns one local prefix table. The coordinator maintains the
    global interval partition, joins device slices into packet-class graphs, and
    publishes a verdict only after an entire update batch has been applied.
    """

    def __init__(self, names, links, initial, *, selective=True, executor=None):
        self.names = names
        self.links = links
        self.rules = initial.copy()
        self.tables = [PrefixTable() for _ in names]
        self.endpoint_users = Counter()
        self.selective = selective
        self.executor = executor
        for rule_id, (device, prefix, port) in initial.items():
            self.tables[device].add(rule_id, prefix, port)
            self.endpoint_users.update(prefix_bounds(prefix))
        self.boundaries = sorted({0, IPV4_END} | self.endpoint_users.keys())
        packet_class = SourcePacketClass if selective else PacketClass
        addresses = tuple(enumerate(self.boundaries[:-1]))

        if executor is None:
            per_device = [
                [self.action(device, address) for _, address in addresses]
                for device in range(len(names))
            ]
        else:
            tasks = [self._device_task(device, addresses)
                     for device in range(len(names))]
            per_device = [None] * len(names)
            for device, values in executor.map(
                    _resolve_device_work, tasks,
                    chunksize=_executor_chunksize(executor, len(tasks))):
                per_device[device] = [action for _, action in sorted(values)]

        self.classes = [
            packet_class(tuple(per_device[device][index]
                               for device in range(len(names))))
            for index in range(len(addresses))
        ]

    def _device_task(self, device, queries):
        link_targets = tuple((port, target)
                             for (source, port), target in self.links.items()
                             if source == device)
        return (device, _serialise_device_table(self.tables[device]),
                link_targets, tuple(queries), len(self.names))

    def action(self, device, address):
        port = self.tables[device].resolve(address)
        return self.links.get((device, port), len(self.names)), port

    def split_at(self, boundary):
        index = bisect_left(self.boundaries, boundary)
        if self.boundaries[index] != boundary:
            self.boundaries.insert(index, boundary)
            # Both pieces have identical forwarding before the batch is applied.
            self.classes.insert(index, self.classes[index - 1])

    @staticmethod
    def _normalise_ranges(ranges):
        if not ranges:
            return []
        ordered = sorted(ranges)
        merged = [ordered[0]]
        for start, end in ordered[1:]:
            previous_start, previous_end = merged[-1]
            if start <= previous_end:
                merged[-1] = (previous_start, max(previous_end, end))
            else:
                merged.append((start, end))
        return merged

    def apply_batch(self, updates, *, audit=False, executor=None):
        """Apply a transaction of rule updates, then publish one post-batch state.

        Updates must have disjoint rule IDs within a batch. Different devices are
        processed independently by workers; interval/action merging and verdict
        publication remain coordinator responsibilities.
        """
        if not updates:
            return [] if audit else None
        if executor is None:
            executor = self.executor

        seen_rule_ids = set()
        affected = {}
        retired_boundaries = set()
        for operation, rule_id, replacement in updates:
            if rule_id in seen_rule_ids:
                raise ValueError(f"rule {rule_id} occurs more than once in one atomic batch")
            seen_rule_ids.add(rule_id)
            previous = self.rules.get(rule_id)
            if previous == replacement:
                continue
            if previous is not None:
                device, prefix, _ = previous
                self.tables[device].remove(rule_id, prefix)
                bounds = prefix_bounds(prefix)
                self.endpoint_users.subtract(bounds)
                affected.setdefault(device, []).append(bounds)
                retired_boundaries.update(bounds)
                del self.rules[rule_id]
            if replacement is not None:
                device, prefix, port = replacement
                self.tables[device].add(rule_id, prefix, port)
                bounds = prefix_bounds(prefix)
                for boundary in bounds:
                    self.split_at(boundary)
                self.endpoint_users.update(bounds)
                affected.setdefault(device, []).append(bounds)
                self.rules[rule_id] = replacement

        if not affected:
            return [] if audit else None

        queries_by_device = {}
        for device, ranges in affected.items():
            indices = set()
            for start, end in self._normalise_ranges(ranges):
                first = bisect_left(self.boundaries, start)
                last = bisect_left(self.boundaries, end)
                indices.update(range(first, last))
            queries_by_device[device] = tuple(
                (index, self.boundaries[index]) for index in sorted(indices)
            )

        tasks = [self._device_task(device, queries)
                 for device, queries in sorted(queries_by_device.items())]
        if executor is None:
            device_results = [_resolve_device_work(task) for task in tasks]
        else:
            device_results = list(executor.map(
                _resolve_device_work, tasks,
                chunksize=_executor_chunksize(executor, len(tasks))))

        class_edits = {}
        for device, values in device_results:
            for index, action in values:
                if action != self.classes[index].actions[device]:
                    class_edits.setdefault(index, []).append((device, action))

        class_tasks = []
        for index, edits in sorted(class_edits.items()):
            old = self.classes[index]
            actions = list(old.actions)
            for device, action in edits:
                actions[device] = action
            class_tasks.append((index, old, tuple(actions), tuple(edits), self.selective))

        if executor is None:
            class_results = [_update_packet_class_work(task) for task in class_tasks]
        else:
            class_results = list(executor.map(
                _update_packet_class_work, class_tasks,
                chunksize=_executor_chunksize(executor, len(class_tasks))))
        for index, packet_class in class_results:
            self.classes[index] = packet_class

        impacts = []
        if audit:
            for index, edits in sorted(class_edits.items()):
                packet_class = self.classes[index]
                safe = getattr(packet_class, "safe_sources", 0)
                impacts.append({
                    "start": self.boundaries[index],
                    "end_exclusive": self.boundaries[index + 1],
                    "changed_devices": [self.names[device] for device, _ in edits],
                    "safe_sources": [name for device, name in enumerate(self.names)
                                     if safe & (1 << device)],
                })

        # Remove obsolete prefix boundaries only after all rules in the batch
        # have been applied and all affected class actions have been committed.
        for boundary in sorted(retired_boundaries):
            if self.endpoint_users[boundary]:
                continue
            self.endpoint_users.pop(boundary, None)
            if boundary in (0, IPV4_END):
                continue
            index = bisect_left(self.boundaries, boundary)
            if index < len(self.boundaries) and self.boundaries[index] == boundary:
                if self.classes[index - 1].actions != self.classes[index].actions:
                    raise AssertionError(
                        f"cannot merge interval at {boundary}: forwarding differs")
                del self.boundaries[index]
                del self.classes[index]
        return impacts if audit else None

    def apply(self, update, *, audit=False, executor=None):
        """Backward-compatible single-update API."""
        return self.apply_batch([update], audit=audit, executor=executor)

    def verdict(self, track, *, executor=None):
        if executor is None:
            executor = self.executor
        missing = [(index, packet_class, track, self.names)
                   for index, packet_class in enumerate(self.classes)
                   if track not in packet_class.observations]
        if missing:
            if executor is None:
                results = [_verify_packet_class_work(task) for task in missing]
            else:
                results = list(executor.map(
                    _verify_packet_class_work, missing,
                    chunksize=_executor_chunksize(executor, len(missing))))
            for index, packet_class in results:
                self.classes[index] = packet_class

        ranges = []
        previous = None
        for start, end, packet_class in zip(
                self.boundaries, self.boundaries[1:], self.classes):
            observations = packet_class.observations[track]
            if observations == previous:
                ranges[-1]["end_exclusive"] = end
            else:
                formatted = (list(observations) if track == "loop"
                             else [list(pair) for pair in observations])
                ranges.append({"start": start, "end_exclusive": end,
                               "observations": formatted})
                previous = observations
        return ranges

