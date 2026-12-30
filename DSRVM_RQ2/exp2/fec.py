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


_NATIVE_BIT_COUNT = getattr(int, "bit_count", None)
if _NATIVE_BIT_COUNT is not None:
    def _bit_count(value):
        """Use CPython's native population count when available."""
        return _NATIVE_BIT_COUNT(value)
else:
    def _bit_count(value):
        """Portable population count for Python versions before 3.10."""
        return bin(value).count("1")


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
        count = _bit_count(value)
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

    def iter_merged(self, other):
        """Merge sorted indexes, decoding each stored mask at most once."""
        if self.nbits != other.nbits:
            raise ValueError("cannot merge indexes with different class counts")
        left = right = 0
        left_count, right_count = len(self.targets), len(other.targets)
        while left < left_count or right < right_count:
            if right >= right_count or (
                left < left_count and self.targets[left] < other.targets[right]
            ):
                yield self.targets[left], self._mask_at(left), 0
                left += 1
            elif left >= left_count or other.targets[right] < self.targets[left]:
                yield other.targets[right], 0, other._mask_at(right)
                right += 1
            else:
                yield self.targets[left], self._mask_at(left), other._mask_at(right)
                left += 1
                right += 1

    def replace_class_targets(self, replacements):
        """Move selected class bits between successor rows without rebuilding per class."""
        if not replacements:
            return self
        remapped = dict(self.items())
        changed = False
        for class_index, (old_target, new_target) in replacements.items():
            if old_target == new_target:
                continue
            if class_index < 0 or class_index >= self.nbits:
                raise IndexError(f"class index out of range: {class_index}")
            bit = 1 << class_index
            old_mask = remapped.get(old_target, 0)
            if not old_mask & bit:
                raise AssertionError(
                    f"successor index has no edge {old_target} for class {class_index}"
                )
            old_mask &= ~bit
            if old_mask:
                remapped[old_target] = old_mask
            else:
                remapped.pop(old_target, None)
            remapped[new_target] = remapped.get(new_target, 0) | bit
            changed = True
        return type(self).from_mapping(remapped, self.nbits) if changed else self

    def expand_classes(self, starts, lengths, new_count):
        remapped = {
            target: _expand_class_mask(mask, starts, lengths)
            for target, mask in self.items()
        }
        return type(self).from_mapping(remapped, new_count)

    def collapse_classes(self, old_to_new, new_count):
        remapped = {
            target: _collapse_class_mask(mask, old_to_new)
            for target, mask in self.items()
        }
        return type(self).from_mapping(remapped, new_count)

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


def _expand_class_mask(mask, starts, lengths):
    """Replicate each old class bit across all sub-classes created by splits."""
    expanded = 0
    for old_index in _bits(mask):
        count = lengths[old_index]
        expanded |= ((1 << count) - 1) << starts[old_index]
    return expanded


def _collapse_class_map(groups, old_count):
    """Build one old-class to new-class map for a batched partition collapse."""
    old_to_new = [0] * old_count
    for new_index, (first, past_last) in enumerate(groups):
        for old_index in range(first, past_last):
            old_to_new[old_index] = new_index
    return old_to_new


def _collapse_class_mask(mask, old_to_new):
    """Collapse set bits by visiting memberships, not every possible new class."""
    collapsed = 0
    while mask:
        bit = mask & -mask
        old_index = bit.bit_length() - 1
        collapsed |= 1 << old_to_new[old_index]
        mask ^= bit
    return collapsed


def _expand_codes(codes, lengths):
    """Expand action IDs with native slice repetition instead of a Python generator."""
    expanded = bytearray() if isinstance(codes, bytearray) else array(codes.typecode)
    for old_index, count in enumerate(lengths):
        if count:
            expanded.extend(codes[old_index:old_index + 1] * count)
    return expanded


def _collapse_codes(codes, groups):
    """Keep one action ID per merged group using compact native-array slices."""
    collapsed = bytearray() if isinstance(codes, bytearray) else array(codes.typecode)
    for first, _past_last in groups:
        collapsed.extend(codes[first:first + 1])
    return collapsed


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

    def __init__(self, names, links, initial, endpoint_names, *, fec_min_saving=0.20):
        fec_min_saving = float(fec_min_saving)
        if not 0.0 <= fec_min_saving <= 1.0:
            raise ValueError("fec_min_saving must be between 0.0 and 1.0")
        self.fec_min_saving = fec_min_saving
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
        # A flat direct class -> successor vector makes functional-graph
        # operations O(1) per (device, class), using uint16/uint32 entries.
        # It is kept alongside target-labelled masks used by reachability.
        self.class_successors = self._build_class_successors()
        # Successor masks are a graph-oriented index shared by reachability
        # and update closure.  Keep them across batches for grouped traversal.
        self.successor_masks = self._edge_masks()
        self.loop_cache = None
        self.reach_cache = None
        self.last_safe_masks = [0] * len(self.names)
        self.last_update_audit = self._empty_audit()
        self._pending_update_audit = None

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

        # A small memory win is not sufficient to justify the extra work needed
        # to decode and maintain per-action masks.  Require a configurable
        # minimum relative saving; the policy sweep benchmarks this trade-off.
        fec_bytes = PackedFEC.estimated_storage_bytes(groups, len(actions))
        saving = (
            (fallback_bytes - fec_bytes) / fallback_bytes
            if fallback_bytes else 0.0
        )
        if fec_bytes >= fallback_bytes or saving < self.fec_min_saving:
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

    def _build_class_successors(self):
        """Build one compact flat direct-successor vector for all devices.

        Each device has exactly one forwarding successor per packet class.
        Keeping this functional view avoids scanning every target-labelled mask
        to answer a class-specific successor query.  The vector uses 16-bit
        targets whenever the sink identifier fits, otherwise 32-bit targets.
        """
        typecode = "H" if self.sink <= 0xFFFF else "I"
        class_count = self.classes_count
        successors = array(
            typecode, [self.sink]
        ) * (len(self.names) * class_count)
        for device, fec in enumerate(self.fecs):
            base = device * class_count
            if fec is None:
                targets, _ports, codes = self.fallback[device]
                for class_index, action_id in enumerate(codes):
                    successors[base + class_index] = targets[action_id]
            else:
                for (target, _port), mask in fec.items():
                    for class_index in _bits(mask):
                        successors[base + class_index] = target
        return successors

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

    def _replace_device_classes(self, device, action_updates):
        """Update only selected class memberships/codes for one device.

        The representation type is kept stable during ordinary rule updates.
        This avoids expanding all K actions and re-running representation
        selection when only a small subset of classes has changed.
        """
        if not action_updates:
            return {}

        fec = self.fecs[device]
        if fec is not None:
            requested_mask = 0
            for class_index in action_updates:
                requested_mask |= 1 << class_index

            old_actions = {}
            for action, mask in fec.items():
                hits = mask & requested_mask
                while hits:
                    bit = hits & -hits
                    old_actions[bit.bit_length() - 1] = action
                    hits ^= bit

            effective = {
                index: action for index, action in action_updates.items()
                if old_actions.get(index) != action
            }
            if not effective:
                return {}

            changed_mask = 0
            for class_index in effective:
                changed_mask |= 1 << class_index
            remapped = {}
            for action, mask in fec.items():
                remaining = mask & ~changed_mask
                if remaining:
                    remapped[action] = remaining
            for class_index, action in effective.items():
                remapped[action] = remapped.get(action, 0) | (1 << class_index)

            self.fecs[device] = PackedFEC.from_mapping(
                remapped, self.classes_count
            )
            return {index: old_actions[index] for index in effective}

        targets, ports, codes = self.fallback[device]
        old_actions = {
            index: (targets[codes[index]], ports[codes[index]])
            for index in action_updates
        }
        effective = {
            index: action for index, action in action_updates.items()
            if old_actions[index] != action
        }
        if not effective:
            return {}

        action_table = [
            (targets[index], ports[index]) for index in range(len(targets))
        ]
        action_ids = {action: index for index, action in enumerate(action_table)}
        # The compact code vector is private to this device; update it in place
        # rather than copying O(K) bytes for a small number of changed classes.
        updated_codes = codes
        table_changed = False
        code_updates = {}
        for class_index, action in effective.items():
            action_id = action_ids.get(action)
            if action_id is None:
                action_id = len(action_table)
                action_ids[action] = action_id
                action_table.append(action)
                table_changed = True
            code_updates[class_index] = action_id

        if table_changed:
            targets = _uint_array(action[0] for action in action_table)
            ports = _uint_array(action[1] for action in action_table)
        promote_codes = (
            isinstance(updated_codes, bytearray) and len(action_table) > 256
        )
        if isinstance(updated_codes, array) and code_updates:
            maximum_code = max(code_updates.values())
            type_limit = (1 << (8 * updated_codes.itemsize)) - 1
            promote_codes = promote_codes or maximum_code > type_limit
        if promote_codes:
            promoted = list(updated_codes)
            for class_index, action_id in code_updates.items():
                promoted[class_index] = action_id
            updated_codes = _code_array(promoted, len(action_table))
        else:
            for class_index, action_id in code_updates.items():
                updated_codes[class_index] = action_id

        self.fallback[device] = (targets, ports, updated_codes)
        return {index: old_actions[index] for index in effective}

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

    def _split_many(self, boundaries):
        """Insert all new boundaries with one remapping pass over each structure."""
        inserted = sorted(set(boundaries).difference(self.boundaries))
        if not inserted:
            return

        old_boundaries = self.boundaries
        old_count = len(old_boundaries) - 1
        lengths = [1] * old_count
        for boundary in inserted:
            index = bisect_left(old_boundaries, boundary)
            if index == 0 or index >= len(old_boundaries):
                raise ValueError("cannot split outside the IPv4 partition")
            lengths[index - 1] += 1

        starts = []
        next_index = 0
        for count in lengths:
            starts.append(next_index)
            next_index += count
        new_count = next_index

        new_fecs, new_fallback = [], []
        for fec, fallback in zip(self.fecs, self.fallback):
            if fec is not None:
                remapped = {
                    action: _expand_class_mask(mask, starts, lengths)
                    for action, mask in fec.items()
                }
                new_fecs.append(PackedFEC.from_mapping(remapped, new_count))
                new_fallback.append(None)
            else:
                targets, ports, codes = fallback
                expanded = _expand_codes(codes, lengths)
                new_fecs.append(None)
                new_fallback.append((targets, ports, expanded))

        self.fecs, self.fallback = new_fecs, new_fallback
        old_count = len(lengths)
        expanded_successors = array(self.class_successors.typecode)
        for device in range(len(self.names)):
            base = device * old_count
            expanded_successors.extend(
                _expand_codes(
                    self.class_successors[base:base + old_count], lengths
                )
            )
        self.class_successors = expanded_successors
        self.successor_masks = [
            row.expand_classes(starts, lengths, new_count)
            for row in self.successor_masks
        ]
        if self.loop_cache is not None:
            self.loop_cache = [
                _expand_class_mask(mask, starts, lengths)
                for mask in self.loop_cache
            ]
        if self.reach_cache is not None:
            self.reach_cache = [
                {
                    destination: _expand_class_mask(mask, starts, lengths)
                    for destination, mask in row.items()
                }
                for row in self.reach_cache
            ]
        self.boundaries = sorted(old_boundaries + inserted)

    def _split_at(self, boundary):
        # Retained for single-boundary callers; update batches use _split_many.
        self._split_many((boundary,))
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
        """Reclassify affected sources using O(1) successor lookup per step.

        A forwarding graph in one packet class is functional.  The compact
        class_successors row stores exactly one next hop per device, so this
        walk does not scan/decode every target-labelled mask for each source.
        If a path exits the affected set, its suffix is unchanged and the old
        cached loop bit is a valid terminal result.
        """
        if not affected_mask:
            return
        bit = 1 << class_index
        affected = list(_bits(affected_mask))
        in_scope = bytearray(len(self.names))
        for source in affected:
            in_scope[source] = 1

        # 0=unseen, 1=on current path, 2=known acyclic, 3=known looping.
        state = bytearray(len(self.names))
        successors = self.class_successors
        class_count = self.classes_count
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
                node = successors[node * class_count + class_index]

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

    def _safe_closure(self, changed_masks, old_successors, new_successors):
        """Compute old/new reverse reachability only for changed classes.

        Every device has one successor per class.  Building reverse adjacency
        from the class-indexed vectors costs O(|D| * changed_classes), rather
        than decoding every target mask in every device row on every update.
        Both old and new edges are retained so additions and removals are safe.
        """
        active_classes = 0
        for mask in changed_masks:
            active_classes |= mask
        if not active_classes:
            return list(changed_masks)

        reverse = [[] for _ in self.names]
        active_indices = list(_bits(active_classes))
        class_count = self.classes_count
        for source in range(len(self.names)):
            base = source * class_count
            for class_index in active_indices:
                bit = 1 << class_index
                old_target = old_successors[base + class_index]
                new_target = new_successors[base + class_index]
                if old_target != self.sink:
                    reverse[old_target].append((source, bit))
                if new_target != self.sink and new_target != old_target:
                    reverse[new_target].append((source, bit))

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

    def finalize_update_audit(self):
        """Materialize diagnostic counters after the timed update/verdict path."""
        if self._pending_update_audit is not None:
            self.last_update_audit = self._update_audit(*self._pending_update_audit)
            self._pending_update_audit = None
        return self.last_update_audit

    def discard_update_audit(self):
        """Discard diagnostic inputs when an audit-free benchmark is requested."""
        self._pending_update_audit = None
        self.last_update_audit = self._empty_audit()
        self.last_safe_masks = [0] * len(self.names)

    def _update_audit(self, changed_masks, safe_masks):
        changed_classes = 0
        changed_devices = set()
        for device, mask in enumerate(changed_masks):
            if mask:
                changed_devices.add(device)
                changed_classes |= mask
        changed_interval_count = _bit_count(changed_classes)
        safe_pairs = sum(_bit_count(mask) for mask in safe_masks)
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

    def _delete_boundaries(self, boundaries):
        """Remove all obsolete boundaries after one equality check/remap pass."""
        removed_set = set(boundaries)
        old_boundaries = self.boundaries
        removed = sorted(
            boundary for boundary in removed_set
            if boundary in old_boundaries
            and 0 < bisect_left(old_boundaries, boundary) < len(old_boundaries) - 1
        )
        if not removed:
            return

        new_boundaries = [b for b in old_boundaries if b not in set(removed)]
        groups = []
        for start, end in zip(new_boundaries, new_boundaries[1:]):
            first = bisect_left(old_boundaries, start)
            past_last = bisect_left(old_boundaries, end)
            groups.append((first, past_last))
        old_count = len(old_boundaries) - 1
        old_to_new = _collapse_class_map(groups, old_count)
        new_count = len(groups)

        new_fecs, new_fallback = [], []
        for device, fec in enumerate(self.fecs):
            if fec is None:
                targets, ports, codes = self.fallback[device]
                for first, past_last in groups:
                    if past_last - first <= 1:
                        continue
                    expected = codes[first]
                    if any(codes[index] != expected
                           for index in range(first + 1, past_last)):
                        raise AssertionError(
                            f"cannot merge boundaries {removed}: actions differ at "
                            f"{self.names[device]}"
                        )
                collapsed = _collapse_codes(codes, groups)
                new_fecs.append(None)
                new_fallback.append((targets, ports, collapsed))
            else:
                fec_items = list(fec.items())
                for first, past_last in groups:
                    if past_last - first <= 1:
                        continue
                    group_mask = ((1 << (past_last - first)) - 1) << first
                    if not any(
                        (mask & group_mask) == group_mask
                        for _action, mask in fec_items
                    ):
                        raise AssertionError(
                            f"cannot merge boundaries {removed}: actions differ at "
                            f"{self.names[device]}"
                        )
                remapped = {}
                for action, mask in fec_items:
                    collapsed = _collapse_class_mask(mask, old_to_new)
                    if collapsed:
                        remapped[action] = collapsed
                new_fecs.append(PackedFEC.from_mapping(remapped, new_count))
                new_fallback.append(None)

        self.fecs, self.fallback = new_fecs, new_fallback
        old_count = len(old_to_new)
        collapsed_successors = array(self.class_successors.typecode)
        for device in range(len(self.names)):
            base = device * old_count
            collapsed_successors.extend(
                _collapse_codes(
                    self.class_successors[base:base + old_count], groups
                )
            )
        self.class_successors = collapsed_successors
        self.successor_masks = [
            row.collapse_classes(old_to_new, new_count)
            for row in self.successor_masks
        ]
        if self.loop_cache is not None:
            self.loop_cache = [
                _collapse_class_mask(mask, old_to_new)
                for mask in self.loop_cache
            ]
        if self.reach_cache is not None:
            self.reach_cache = [
                {
                    destination: _collapse_class_mask(mask, old_to_new)
                    for destination, mask in row.items()
                }
                for row in self.reach_cache
            ]
        self.boundaries = new_boundaries
        return old_to_new

    def _delete_boundary(self, boundary):
        # Retained for single-boundary callers; update batches use _delete_boundaries.
        self._delete_boundaries((boundary,))
    def apply_batch(self, updates, *, collect_audit=True):
        if not updates:
            self.last_safe_masks = [0] * len(self.names)
            self.last_update_audit = self._empty_audit()
            self._pending_update_audit = None
            return
        seen_rule_ids = set()
        affected = {}
        new_boundaries = set()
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
                new_boundaries.update(bounds)
                self.endpoint_users.update(bounds)
                affected.setdefault(device, []).append(bounds)
                self.rules[rule_id] = replacement

        if not affected:
            self.last_safe_masks = [0] * len(self.names)
            self.last_update_audit = self._empty_audit()
            self._pending_update_audit = None
            return

        # Remap all newly introduced boundaries once before taking the snapshot.
        self._split_many(
            boundary for boundary in new_boundaries
            if self.endpoint_users[boundary] > 0
        )
        old_successors = array(self.class_successors.typecode, self.class_successors)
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
            # Resolve only edited intervals. FEC masks/fallback codes and the
            # successor projection are updated by moving the corresponding bits.
            action_updates = {
                class_index: self._action(device, self.boundaries[class_index])
                for class_index in indices
            }
            old_actions = self._replace_device_classes(device, action_updates)
            if not old_actions:
                continue
            target_updates = {
                class_index: (old_action[0], action_updates[class_index][0])
                for class_index, old_action in old_actions.items()
                if old_action[0] != action_updates[class_index][0]
            }
            if target_updates:
                self.successor_masks[device] = (
                    self.successor_masks[device].replace_class_targets(target_updates)
                )
                base = device * self.classes_count
                for class_index, (old_target, new_target) in target_updates.items():
                    if self.class_successors[base + class_index] != old_target:
                        raise AssertionError(
                            f"class successor mismatch at {self.names[device]}, "
                            f"class {class_index}"
                        )
                    self.class_successors[base + class_index] = new_target

        changed_masks = [0] * len(self.names)
        # The direct class successor vectors make change detection O(K) for
        # each edited device, without decoding target-to-class masks.
        for device in updates_by_device:
            base = device * self.classes_count
            changed = 0
            for class_index in range(self.classes_count):
                if old_successors[base + class_index] != self.class_successors[
                    base + class_index
                ]:
                    changed |= 1 << class_index
            changed_masks[device] = changed

        safe_masks = self._safe_closure(
            changed_masks, old_successors, self.class_successors
        )
        self._update_caches(safe_masks)

        # Collapse every now-unused boundary in one remapping pass. Audit bits
        # are OR-collapsed so a resulting class remains marked if any old child
        # class was changed or safe before the partition coalescing.
        obsolete = sorted(
            boundary for boundary in retired_boundaries
            if self.endpoint_users[boundary] == 0
            and boundary in self.boundaries
            and 0 < bisect_left(self.boundaries, boundary) < len(self.boundaries) - 1
        )
        if obsolete:
            for boundary in obsolete:
                self.endpoint_users.pop(boundary, None)
            old_to_new = self._delete_boundaries(obsolete)
            changed_masks = [
                _collapse_class_mask(mask, old_to_new) for mask in changed_masks
            ]
            safe_masks = [
                _collapse_class_mask(mask, old_to_new) for mask in safe_masks
            ]
        self.last_update_audit = self._empty_audit()
        if collect_audit:
            self.last_safe_masks = safe_masks
            self._pending_update_audit = (changed_masks, safe_masks)
        else:
            self.last_safe_masks = [0] * len(self.names)
            self._pending_update_audit = None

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
            _bit_count(mask) for fec in fec_devices for mask in fec.values()
        )
        payload_bytes = sum(fec.mask_payload_bytes for fec in fec_devices)
        fec_structure_bytes = sum(fec.storage_bytes for fec in fec_devices)
        fallback_bytes = sum(
            sys.getsizeof(fallback) + sys.getsizeof(targets)
            + sys.getsizeof(ports) + sys.getsizeof(codes)
            for fallback in self.fallback if fallback is not None
            for targets, ports, codes in (fallback,)
        )
        packed_successor_bytes = sum(
            row.storage_bytes for row in self.successor_masks
        )
        class_successor_bytes = sys.getsizeof(self.class_successors)
        successor_index_bytes = packed_successor_bytes + class_successor_bytes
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
            "fec_class_successor_bytes": class_successor_bytes,
            "fec_structure_bytes": (
                fec_structure_bytes + fallback_bytes + successor_index_bytes
            ),
            "fec_min_saving": self.fec_min_saving,
        }
