"""Bit-sliced, device-local FEC representation for the RQ2 forwarding fragment.

The model is exact for destination-prefix forwarding with one output per rule,
unchanged headers, and fixed links.  Each device stores action-equivalence
classes as adaptive packet-class masks.  Verification propagates masks through
the labelled functional graph; updates maintain the FEC partition and use an
old/new bit-sliced predecessor closure to refresh only affected source/classes.
"""

from array import array
from bisect import bisect_left
from collections import Counter, deque
import sys

from common import DROP
from incremental import PrefixTable, prefix_bounds, IPV4_END


def _bits(mask):
    while mask:
        bit = mask & -mask
        mask ^= bit
        yield bit.bit_length() - 1


class FECMask:
    """Adaptive immutable mask: Python integer when dense, packed uint32s when sparse."""

    __slots__ = ("nbits", "count", "_dense", "_sparse")

    def __init__(self, nbits, count, dense=None, sparse=None):
        self.nbits = nbits
        self.count = count
        self._dense = dense
        self._sparse = sparse

    @classmethod
    def from_int(cls, value, nbits):
        if value == 0:
            return None
        count = value.bit_count()
        dense_bytes = sys.getsizeof(value)
        # bytes objects have a fixed header; estimate the sparse payload size
        # without constructing it.  Dense masks are common in the topology
        # workloads, so do not enumerate every set bit just to discard the
        # sparse candidate.
        sparse_bytes = sys.getsizeof(b"") + 4 * count
        if sparse_bytes >= dense_bytes:
            return cls(nbits, count, dense=value)
        packed = bytearray(4 * count)
        offset = 0
        for index in _bits(value):
            packed[offset:offset + 4] = index.to_bytes(4, "little", signed=False)
            offset += 4
        return cls(nbits, count, sparse=bytes(packed))

    @property
    def encoding(self):
        return "sparse" if self._sparse is not None else "dense"

    @property
    def storage_bytes(self):
        if self._sparse is not None:
            return sys.getsizeof(self._sparse)
        return sys.getsizeof(self._dense)

    def to_int(self):
        if self._sparse is None:
            return self._dense
        value = 0
        for offset in range(0, len(self._sparse), 4):
            index = int.from_bytes(self._sparse[offset:offset + 4], "little")
            value |= 1 << index
        return value

    def intersect(self, bits):
        if self._sparse is None:
            return self._dense & bits
        result = 0
        for offset in range(0, len(self._sparse), 4):
            index = int.from_bytes(self._sparse[offset:offset + 4], "little")
            bit = 1 << index
            if bits & bit:
                result |= bit
        return result

    def contains(self, index):
        bit = 1 << index
        if self._sparse is None:
            return bool(self._dense & bit)
        lo, hi = 0, self.count
        while lo < hi:
            mid = (lo + hi) // 2
            offset = mid * 4
            item = int.from_bytes(self._sparse[offset:offset + 4], "little")
            if item < index:
                lo = mid + 1
            else:
                hi = mid
        if lo >= self.count:
            return False
        offset = lo * 4
        return int.from_bytes(self._sparse[offset:offset + 4], "little") == index



def _uint_array(values):
    """Pack non-negative identifiers using the narrowest native unsigned type."""
    values = list(values)
    maximum = max(values, default=0)
    if maximum <= 0xFF:
        code = "B"
    elif maximum <= 0xFFFF:
        code = "H"
    elif maximum <= 0xFFFFFFFF:
        code = "I"
    else:
        code = "Q"
    return array(code, values)


def _code_array(values, code_count):
    """Pack action IDs in one byte whenever the device has at most 256 actions."""
    if code_count <= 256:
        # array('I') exposes a raw byte buffer to bytearray(); iterate explicitly
        # so one action ID becomes exactly one byte rather than four.
        return bytearray(int(value) for value in values)
    return _uint_array(values)


class PackedFEC:
    """Compact per-device action FECs: packed action IDs plus contiguous bit masks."""

    __slots__ = ("targets", "ports", "masks", "nbits", "mask_width")

    def __init__(self, targets, ports, masks, nbits):
        self.targets = targets
        self.ports = ports
        self.masks = masks
        self.nbits = nbits
        self.mask_width = (nbits + 7) // 8

    @classmethod
    def from_mapping(cls, mapping, nbits):
        items = sorted(mapping.items())
        targets = _uint_array(action[0] for action, _mask in items)
        ports = _uint_array(action[1] for action, _mask in items)
        width = (nbits + 7) // 8
        masks = b"".join(
            mask.to_bytes(width, "little", signed=False)
            for _action, mask in items
        )
        return cls(targets, ports, masks, nbits)

    @classmethod
    def estimated_storage_bytes(cls, mapping, nbits):
        actions = list(mapping)
        targets = _uint_array(action[0] for action in actions)
        ports = _uint_array(action[1] for action in actions)
        width = (nbits + 7) // 8
        probe = cls.__new__(cls)
        return (
            sys.getsizeof(probe) + sys.getsizeof(targets)
            + sys.getsizeof(ports) + sys.getsizeof(bytes(len(actions) * width))
        )

    @property
    def storage_bytes(self):
        return (
            sys.getsizeof(self) + sys.getsizeof(self.targets)
            + sys.getsizeof(self.ports) + sys.getsizeof(self.masks)
        )

    @property
    def mask_payload_bytes(self):
        return len(self.masks)

    def __len__(self):
        return len(self.targets)

    def items(self):
        width = self.mask_width
        for index, (target, port) in enumerate(zip(self.targets, self.ports)):
            start = index * width
            yield (target, port), int.from_bytes(
                self.masks[start:start + width], "little", signed=False
            )

    def values(self):
        width = self.mask_width
        for index in range(len(self.targets)):
            start = index * width
            yield int.from_bytes(
                self.masks[start:start + width], "little", signed=False
            )


class PackedSuccessorIndex:
    """Compact target-to-class-mask index without per-target Python dict entries."""

    __slots__ = ("targets", "masks", "nbits", "mask_width")

    def __init__(self, targets, masks, nbits):
        self.targets = targets
        self.masks = masks
        self.nbits = nbits
        self.mask_width = (nbits + 7) // 8

    @classmethod
    def from_mapping(cls, mapping, nbits):
        items = sorted((target, mask) for target, mask in mapping.items() if mask)
        targets = _uint_array(target for target, _mask in items)
        width = (nbits + 7) // 8
        overflow = [
            (target, mask.bit_length()) for target, mask in items
            if mask.bit_length() > nbits
        ]
        if overflow:
            raise ValueError(
                f"successor mask exceeds class count: nbits={nbits}, "
                f"offending target/bit-length pairs={overflow[:8]}"
            )
        masks = b"".join(
            mask.to_bytes(width, "little", signed=False)
            for _target, mask in items
        )
        return cls(targets, masks, nbits)

    @property
    def storage_bytes(self):
        return (
            sys.getsizeof(self) + sys.getsizeof(self.targets)
            + sys.getsizeof(self.masks)
        )

    def __len__(self):
        return len(self.targets)

    def _mask_at(self, index):
        start = index * self.mask_width
        return int.from_bytes(
            self.masks[start:start + self.mask_width], "little", signed=False
        )

    def items(self):
        for index, target in enumerate(self.targets):
            yield target, self._mask_at(index)

    def get(self, target, default=0):
        index = bisect_left(self.targets, target)
        if index < len(self.targets) and self.targets[index] == target:
            return self._mask_at(index)
        return default

    def __contains__(self, target):
        index = bisect_left(self.targets, target)
        return index < len(self.targets) and self.targets[index] == target

    def __eq__(self, other):
        if isinstance(other, PackedSuccessorIndex):
            return (
                self.nbits == other.nbits
                and self.targets == other.targets
                and self.masks == other.masks
            )
        if isinstance(other, dict):
            return dict(self.items()) == other
        return NotImplemented

    def insert_class_bit(self, boundary_index, new_count):
        remapped = {
            target: _insert_class_bit(mask, boundary_index)
            for target, mask in self.items()
        }
        return type(self).from_mapping(remapped, new_count)

    def delete_class_bit(self, boundary_index, new_count):
        remapped = {
            target: _delete_class_bit(mask, boundary_index)
            for target, mask in self.items()
        }
        return type(self).from_mapping(remapped, new_count)


def _insert_class_bit(mask, boundary_index):
    # A boundary at index i splits old class i-1 into new classes i-1 and i.
    lower = mask & ((1 << boundary_index) - 1)
    split_bit = mask & (1 << (boundary_index - 1))
    upper = mask >> boundary_index
    return lower | (split_bit << 1) | (upper << (boundary_index + 1))


def _delete_class_bit(mask, boundary_index):
    # Merge old classes i-1 and i; equality is checked before this is called.
    lower = mask & ((1 << boundary_index) - 1)
    upper = mask >> (boundary_index + 1)
    return lower | (upper << boundary_index)


def _merge_class_bit_or(mask, boundary_index):
    # Audit masks use OR so that a merged class is counted changed/safe if
    # either child interval was changed/safe before the final partition merge.
    left = bool(mask & (1 << (boundary_index - 1)))
    right = bool(mask & (1 << boundary_index))
    merged = _delete_class_bit(mask, boundary_index)
    if left or right:
        merged |= 1 << (boundary_index - 1)
    return merged


class BitSlicedFECModel:
    """Incremental FEC factorization with bit-sliced loop/reachability verification.

    FEC keys include both next-hop and output port.  The graph projection groups
    those FECs by next-hop because the RQ2 loop/reachability properties observe
    forwarding successors.  A port-only change updates FEC storage but does not
    invalidate those two graph properties.
    """

    def __init__(self, names, links, initial, endpoint_names):
        self.names = list(names)
        self.links = links
        self.sink = len(names)
        self.endpoint_names = list(endpoint_names)
        self.endpoint_ids = {self.names.index(name) for name in self.endpoint_names}
        self.rules = initial.copy()
        self.tables = [PrefixTable() for _ in names]
        self.endpoint_users = Counter()
        for rule_id, (device, prefix, port) in initial.items():
            self.tables[device].add(rule_id, prefix, port)
            self.endpoint_users.update(prefix_bounds(prefix))
        self.boundaries = sorted({0, IPV4_END} | self.endpoint_users.keys())
        self.fecs, self.fallback = self._build_fecs()
        # Successor masks are a graph-oriented index shared by verification
        # and update closure.  Keep them across batches: rebuilding them from
        # all per-device action vectors on every update was a major hot path.
        self.successor_masks = self._edge_masks()
        self.loop_cache = None
        self.reach_cache = None
        self.last_safe_masks = [0] * len(self.names)
        self.last_update_audit = self._empty_audit()

    @property
    def classes_count(self):
        return len(self.boundaries) - 1

    @staticmethod
    def _empty_audit():
        return {
            "changed_interval_count": 0,
            "changed_device_count": 0,
            "safe_source_count": 0,
            "safe_source_class_pairs": 0,
            "safe_source_fraction": 0.0,
            "max_safe_sources_per_interval": 0,
        }

    def _action(self, device, address):
        port = self.tables[device].resolve(address)
        return self.links.get((device, port), self.sink), port

    def _make_device_representation(self, actions):
        """Choose packed FEC masks or a compact action-ID vector for one device.

        Build the action-ID alternative and integer group masks in one pass,
        then estimate the FEC payload before allocating FECMask wrappers and
        sparse encodings.  The previous implementation fully constructed both
        alternatives before choosing one, wasting time on every fallback device.
        """
        groups = {}
        action_ids = {}
        action_table = []
        encoded = array("I")
        for class_index, action in enumerate(actions):
            groups[action] = groups.get(action, 0) | (1 << class_index)
            index = action_ids.get(action)
            if index is None:
                index = len(action_table)
                action_ids[action] = index
                action_table.append(action)
            encoded.append(index)

        action_targets = _uint_array(action[0] for action in action_table)
        action_ports = _uint_array(action[1] for action in action_table)
        codes = _code_array(encoded, len(action_table))
        fallback = (action_targets, action_ports, codes)
        fallback_bytes = (
            sys.getsizeof(fallback) + sys.getsizeof(action_targets)
            + sys.getsizeof(action_ports) + sys.getsizeof(codes)
        )

        # Compare the complete compact layouts. FEC is retained only when its
        # packed per-action class masks beat the per-class action-ID vector.
        fec_bytes = PackedFEC.estimated_storage_bytes(groups, len(actions))
        if fallback_bytes <= fec_bytes:
            return None, fallback
        return PackedFEC.from_mapping(groups, len(actions)), None

    def _build_fecs(self):
        # Process one device at a time: do not materialize an N-by-K action
        # matrix even transiently while constructing the factorized model.
        fecs, fallbacks = [], []
        addresses = self.boundaries[:-1]
        for device in range(len(self.names)):
            actions = [self._action(device, address) for address in addresses]
            fec, fallback = self._make_device_representation(actions)
            fecs.append(fec)
            fallbacks.append(fallback)
            del actions
        return fecs, fallbacks

    def _device_actions(self, device):
        """Expand one device only, in O(K) membership work, for a local update."""
        fec = self.fecs[device]
        if fec is None:
            targets, ports, codes = self.fallback[device]
            return [(targets[index], ports[index]) for index in codes]
        actions = [None] * self.classes_count
        for action, mask in fec.items():
            for class_index in _bits(mask):
                actions[class_index] = action
        if any(action is None for action in actions):
            raise AssertionError(f"incomplete FEC partition at {self.names[device]}")
        return actions

    @staticmethod
    def _successor_masks_for_fec(fec):
        """Project local action FECs to successor-labelled class masks."""
        grouped = {}
        for (target, _port), mask in fec.items():
            grouped[target] = grouped.get(target, 0) | mask
        return grouped

    @staticmethod
    def _fallback_action(fallback, class_index):
        targets, ports, codes = fallback
        action_id = codes[class_index]
        return targets[action_id], ports[action_id]

    def _device_successor_masks(self, device):
        """Build one device's successor-to-class index from its action storage."""
        fec = self.fecs[device]
        if fec is not None:
            return self._successor_masks_for_fec(fec)
        targets, _ports, codes = self.fallback[device]
        grouped = {}
        for class_index, action_id in enumerate(codes):
            target = targets[action_id]
            grouped[target] = grouped.get(target, 0) | (1 << class_index)
        return grouped

    def _edge_masks(self):
        """Build the initial successor-labelled index, one device at a time."""
        return [
            PackedSuccessorIndex.from_mapping(
                self._device_successor_masks(device), self.classes_count
            )
            for device in range(len(self.names))
        ]

    def _outgoing_masks(self, device, class_mask):
        """Yield successor labels using the persistent graph-oriented index."""
        for target, mask in self.successor_masks[device].items():
            bits = mask & class_mask
            if bits:
                yield target, bits

    def _mask_map_insert(self, mapping, boundary_index, new_count):
        result = {}
        for key, mask in mapping.items():
            value = _insert_class_bit(mask, boundary_index)
            if value:
                result[key] = value
        return PackedFEC.from_mapping(result, new_count)

    @staticmethod
    def _insert_fallback_code(fallback, boundary_index):
        targets, ports, codes = fallback
        updated = (
            bytearray(codes) if isinstance(codes, bytearray)
            else array(codes.typecode, codes)
        )
        updated.insert(boundary_index, updated[boundary_index - 1])
        return targets, ports, updated

    def _remap_caches_insert(self, boundary_index, new_count):
        if self.loop_cache is not None:
            self.loop_cache = [
                _insert_class_bit(mask, boundary_index) for mask in self.loop_cache
            ]
        if self.reach_cache is not None:
            self.reach_cache = [
                {dest: _insert_class_bit(mask, boundary_index)
                 for dest, mask in row.items()}
                for row in self.reach_cache
            ]

    def _split_at(self, boundary):
        index = bisect_left(self.boundaries, boundary)
        if index < len(self.boundaries) and self.boundaries[index] == boundary:
            return
        if index == 0 or index >= len(self.boundaries):
            raise ValueError("cannot split outside the IPv4 partition")
        new_count = self.classes_count + 1
        for device in range(len(self.names)):
            if self.fecs[device] is not None:
                self.fecs[device] = self._mask_map_insert(
                    self.fecs[device], index, new_count
                )
            else:
                self.fallback[device] = self._insert_fallback_code(
                    self.fallback[device], index
                )
        self._remap_caches_insert(index, new_count)
        self.successor_masks = [
            row.insert_class_bit(index, new_count)
            for row in self.successor_masks
        ]
        self.boundaries.insert(index, boundary)

    def _action_at(self, device, class_index):
        fec = self.fecs[device]
        if fec is None:
            return self._fallback_action(self.fallback[device], class_index)
        bit = 1 << class_index
        for action, mask in fec.items():
            if mask & bit:
                return action
        raise AssertionError(
            f"device {self.names[device]} has no FEC membership for class {class_index}"
        )

    def actions_at(self, class_index):
        """Materialize one class only; used by the independent test oracle."""
        return tuple(self._action_at(device, class_index)
                     for device in range(len(self.names)))

    def _walk_source(self, source, class_mask, track):
        pending = [0] * len(self.names)
        seen = [0] * len(self.names)
        seen[source] = class_mask
        queue = deque()
        queued = set()
        looping = 0
        reached = {}

        def dispatch(target, bits):
            if not bits or target == self.sink:
                return
            pending[target] |= bits
            if target not in queued:
                queued.add(target)
                queue.append(target)

        for target, bits in self._outgoing_masks(source, class_mask):
            dispatch(target, bits)

        while queue:
            device = queue.popleft()
            queued.remove(device)
            incoming = pending[device]
            pending[device] = 0
            repeated = incoming & seen[device]
            looping |= repeated
            fresh = incoming & ~seen[device]
            if not fresh:
                continue
            seen[device] |= fresh
            if track == "reach" and device in self.endpoint_ids and device != source:
                reached[device] = reached.get(device, 0) | fresh
            for target, bits in self._outgoing_masks(device, fresh):
                dispatch(target, bits)
        return looping, reached

    def _recompute_loop_class(self, class_index, affected_mask, cache):
        """Reclassify loop status for affected sources in O(|affected|).

        A forwarding graph in one packet class is functional: every device has
        exactly one successor.  A single iterative color walk therefore
        classifies all affected sources, instead of running a fresh graph walk
        from every source.  If a path exits the affected set, its suffix is
        unchanged and the old cached loop bit is a valid terminal result.
        """
        if not affected_mask:
            return
        bit = 1 << class_index
        affected = list(_bits(affected_mask))
        in_scope = bytearray(len(self.names))
        successors = [self.sink] * len(self.names)
        for source in affected:
            in_scope[source] = 1
            for target, class_bits in self.successor_masks[source].items():
                if class_bits & bit:
                    successors[source] = target
                    break
            else:
                raise AssertionError(
                    f"missing successor for {self.names[source]} in class {class_index}"
                )

        # 0=unseen, 1=on current path, 2=known acyclic, 3=known looping.
        state = bytearray(len(self.names))
        for start in affected:
            if state[start]:
                continue
            path = []
            node = start
            while True:
                if node == self.sink:
                    looping = False
                    break
                if not in_scope[node]:
                    # Safe-Set closure guarantees that a path leaving this set
                    # cannot subsequently enter a changed node.
                    looping = bool(cache[node] & bit)
                    break
                node_state = state[node]
                if node_state == 2:
                    looping = False
                    break
                if node_state == 3 or node_state == 1:
                    looping = True
                    break
                state[node] = 1
                path.append(node)
                node = successors[node]

            for source in reversed(path):
                state[source] = 3 if looping else 2
                if looping:
                    cache[source] |= bit
                else:
                    cache[source] &= ~bit

    def _build_loop_cache(self):
        full = (1 << self.classes_count) - 1
        self.loop_cache = [0] * len(self.names)
        for class_index in range(self.classes_count):
            self._recompute_loop_class(class_index, (1 << len(self.names)) - 1,
                                       self.loop_cache)

    def _build_reach_cache(self):
        full = (1 << self.classes_count) - 1
        cache = [{} for _ in self.names]
        for source in sorted(self.endpoint_ids):
            cache[source] = self._walk_source(source, full, "reach")[1]
        self.reach_cache = cache

    def _update_caches(self, safe_masks):
        if self.loop_cache is not None:
            affected_classes = 0
            for mask in safe_masks:
                affected_classes |= mask
            for class_index in _bits(affected_classes):
                affected_sources = 0
                bit = 1 << class_index
                for source, mask in enumerate(safe_masks):
                    if mask & bit:
                        affected_sources |= 1 << source
                self._recompute_loop_class(
                    class_index, affected_sources, self.loop_cache
                )
        if self.reach_cache is not None:
            for source in sorted(self.endpoint_ids):
                affected = safe_masks[source]
                if not affected:
                    continue
                row = self.reach_cache[source]
                for destination in list(row):
                    remaining = row[destination] & ~affected
                    if remaining:
                        row[destination] = remaining
                    else:
                        del row[destination]
                new_reach = self._walk_source(source, affected, "reach")[1]
                for destination, mask in new_reach.items():
                    row[destination] = row.get(destination, 0) | mask

    def _safe_closure(self, changed_masks, old_edges, new_edges):
        reverse = [[] for _ in self.names]
        for source, old_map in enumerate(old_edges):
            new_map = new_edges[source]
            # Visit the union without allocating a temporary set per device.
            for target, old_mask in old_map.items():
                if target == self.sink:
                    continue
                edge_mask = old_mask | new_map.get(target, 0)
                if edge_mask:
                    reverse[target].append((source, edge_mask))
            for target, new_mask in new_map.items():
                if target == self.sink or target in old_map:
                    continue
                if new_mask:
                    reverse[target].append((source, new_mask))
        safe = list(changed_masks)
        queue = deque(source for source, mask in enumerate(safe) if mask)
        queued = set(queue)
        while queue:
            target = queue.popleft()
            queued.discard(target)
            target_mask = safe[target]
            for predecessor, edge_mask in reverse[target]:
                addition = target_mask & edge_mask
                delta = addition & ~safe[predecessor]
                if delta:
                    safe[predecessor] |= delta
                    if predecessor not in queued:
                        queued.add(predecessor)
                        queue.append(predecessor)
        return safe

    def _update_audit(self, changed_masks, safe_masks):
        changed_classes = 0
        changed_devices = set()
        for device, mask in enumerate(changed_masks):
            if mask:
                changed_devices.add(device)
                changed_classes |= mask
        changed_interval_count = changed_classes.bit_count()
        safe_pairs = sum(mask.bit_count() for mask in safe_masks)
        safe_union = sum(1 for mask in safe_masks if mask)
        max_safe = 0
        for class_index in _bits(changed_classes):
            bit = 1 << class_index
            max_safe = max(max_safe, sum(bool(mask & bit) for mask in safe_masks))
        denominator = changed_interval_count * len(self.names)
        return {
            "changed_interval_count": changed_interval_count,
            "changed_device_count": len(changed_devices),
            "safe_source_count": safe_union,
            "safe_source_class_pairs": safe_pairs,
            "safe_source_fraction": safe_pairs / denominator if denominator else 0.0,
            "max_safe_sources_per_interval": max_safe,
        }

    def _delete_boundary(self, boundary):
        index = bisect_left(self.boundaries, boundary)
        if index == 0 or index >= len(self.boundaries) - 1:
            return
        left, right = index - 1, index
        for device in range(len(self.names)):
            if self._action_at(device, left) != self._action_at(device, right):
                raise AssertionError(
                    f"cannot merge class boundary {boundary}: actions differ at {self.names[device]}"
                )
        new_count = self.classes_count - 1
        new_fecs = []
        new_fallback = list(self.fallback)
        for device, fec in enumerate(self.fecs):
            if fec is None:
                targets, ports, codes = self.fallback[device]
                updated = (
                    bytearray(codes) if isinstance(codes, bytearray)
                    else array(codes.typecode, codes)
                )
                updated.pop(index)
                new_fallback[device] = (targets, ports, updated)
                new_fecs.append(None)
                continue
            raw = {}
            for action, mask in fec.items():
                value = _delete_class_bit(mask, index)
                if value:
                    raw[action] = value
            new_fecs.append(PackedFEC.from_mapping(raw, new_count))
        self.fecs = new_fecs
        self.fallback = new_fallback
        self.successor_masks = [
            row.delete_class_bit(index, new_count)
            for row in self.successor_masks
        ]
        if self.loop_cache is not None:
            self.loop_cache = [
                _delete_class_bit(mask, index) for mask in self.loop_cache
            ]
        if self.reach_cache is not None:
            self.reach_cache = [
                {dest: _delete_class_bit(mask, index) for dest, mask in row.items()}
                for row in self.reach_cache
            ]
        self.boundaries.pop(index)

    def apply_batch(self, updates):
        if not updates:
            self.last_safe_masks = [0] * len(self.names)
            self.last_update_audit = self._empty_audit()
            return
        seen_rule_ids = set()
        affected = {}
        retired_boundaries = set()
        for _operation, rule_id, replacement in updates:
            if rule_id in seen_rule_ids:
                raise ValueError(f"rule {rule_id} occurs more than once in one atomic batch")
            seen_rule_ids.add(rule_id)
            previous = self.rules.get(rule_id)
            if previous == replacement:
                continue
            if previous is not None:
                device, prefix, _port = previous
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
                    self._split_at(boundary)
                self.endpoint_users.update(bounds)
                affected.setdefault(device, []).append(bounds)
                self.rules[rule_id] = replacement

        if not affected:
            self.last_safe_masks = [0] * len(self.names)
            self.last_update_audit = self._empty_audit()
            return

        # Splits above remap the persistent graph index.  Snapshot only its
        # outer list; device maps are immutable until that device is updated.
        old_edges = self.successor_masks.copy()
        updates_by_device = {}
        for device, ranges in affected.items():
            ordered = sorted(ranges)
            merged = []
            for start, end in ordered:
                if merged and start <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], end))
                else:
                    merged.append((start, end))
            indices = set()
            for start, end in merged:
                first = bisect_left(self.boundaries, start)
                last = bisect_left(self.boundaries, end)
                indices.update(range(first, last))
            updates_by_device[device] = sorted(indices)

        for device, indices in updates_by_device.items():
            # Reuse unchanged class actions from the existing representation and
            # resolve only the edited intervals. Rebuilding one device's compact
            # representation lets it switch between FEC and action-ID storage.
            actions = self._device_actions(device)
            for class_index in indices:
                actions[class_index] = self._action(
                    device, self.boundaries[class_index]
                )
            self.fecs[device], self.fallback[device] = (
                self._make_device_representation(actions)
            )
            self.successor_masks[device] = PackedSuccessorIndex.from_mapping(
                self._device_successor_masks(device), self.classes_count
            )

        new_edges = self.successor_masks
        full = (1 << self.classes_count) - 1
        changed_masks = [0] * len(self.names)
        for device in range(len(self.names)):
            same = 0
            for target, old_mask in old_edges[device].items():
                new_mask = new_edges[device].get(target, 0)
                same |= old_mask & new_mask
            changed_masks[device] = full & ~same

        safe_masks = self._safe_closure(changed_masks, old_edges, new_edges)
        self._update_caches(safe_masks)

        # Keep the audit aligned with the final interval partition.  If an
        # obsolete boundary is merged, a class remains changed/safe when
        # either of its two pre-merge child classes was changed/safe.
        for boundary in sorted(retired_boundaries):
            if self.endpoint_users[boundary] == 0:
                self.endpoint_users.pop(boundary, None)
                index = bisect_left(self.boundaries, boundary)
                if 0 < index < len(self.boundaries) - 1:
                    changed_masks = [
                        _merge_class_bit_or(mask, index) for mask in changed_masks
                    ]
                    safe_masks = [
                        _merge_class_bit_or(mask, index) for mask in safe_masks
                    ]
                self._delete_boundary(boundary)

        self.last_safe_masks = safe_masks
        self.last_update_audit = self._update_audit(changed_masks, safe_masks)

    def apply(self, update):
        self.apply_batch([update])

    def verdict(self, track):
        if track == "loop":
            if self.loop_cache is None:
                self._build_loop_cache()
        elif track == "reach":
            if self.reach_cache is None:
                self._build_reach_cache()
        else:
            raise ValueError(f"unknown verification track {track!r}")

        rows = []
        previous = None
        for class_index, (start, end) in enumerate(
                zip(self.boundaries, self.boundaries[1:])):
            bit = 1 << class_index
            if track == "loop":
                observations = sorted(
                    self.names[source] for source, mask in enumerate(self.loop_cache)
                    if mask & bit
                )
            else:
                observations = []
                for source in sorted(self.endpoint_ids):
                    for destination, mask in self.reach_cache[source].items():
                        if mask & bit:
                            observations.append([self.names[source], self.names[destination]])
                observations.sort()
            frozen = tuple(tuple(item) if isinstance(item, list) else item
                           for item in observations)
            if frozen == previous:
                rows[-1]["end_exclusive"] = end
            else:
                rows.append({
                    "start": start,
                    "end_exclusive": end,
                    "observations": (list(observations) if track == "loop" else observations),
                })
                previous = frozen
        return rows

    def fec_statistics(self):
        fec_devices = [fec for fec in self.fecs if fec is not None]
        group_count = sum(len(fec) for fec in fec_devices)
        membership_count = sum(
            mask.bit_count() for fec in fec_devices for mask in fec.values()
        )
        payload_bytes = sum(fec.mask_payload_bytes for fec in fec_devices)
        fec_structure_bytes = sum(fec.storage_bytes for fec in fec_devices)
        fallback_bytes = sum(
            sys.getsizeof(fallback) + sys.getsizeof(targets)
            + sys.getsizeof(ports) + sys.getsizeof(codes)
            for fallback in self.fallback if fallback is not None
            for targets, ports, codes in (fallback,)
        )
        successor_index_bytes = sum(
            row.storage_bytes for row in self.successor_masks
        )
        return {
            "fec_group_count": group_count,
            "fec_membership_count": membership_count,
            "mean_memberships_per_fec": (
                membership_count / group_count if group_count else 0.0
            ),
            "fec_sparse_mask_count": 0,
            "fec_dense_mask_count": 0,
            "fec_packed_mask_count": group_count,
            "fec_mask_payload_bytes": payload_bytes,
            "fec_mask_wrapper_bytes": 0,
            "fec_fallback_device_count": sum(fec is None for fec in self.fecs),
            "fec_fallback_class_assignments": sum(
                len(codes) for fallback in self.fallback if fallback is not None
                for _targets, _ports, codes in (fallback,)
            ),
            "fec_fallback_bytes": fallback_bytes,
            "fec_successor_index_bytes": successor_index_bytes,
            "fec_structure_bytes": (
                fec_structure_bytes + fallback_bytes + successor_index_bytes
            ),
        }
