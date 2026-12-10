"""Furby Connect BLE protocol helpers.

The UUIDs and command IDs come from the PyFluff project (MIT, Copyright (c)
Martin Woodward) and the original Bluefluff reverse engineering by Jeija.
DLC slot parsing follows the Furble web client implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from furby.actions import Action


class FurbyService:
    """Furby Connect GATT service UUIDs."""

    GENERIC_ACCESS = "00001800-0000-1000-8000-00805f9b34fb"
    GENERIC_ATTRIBUTE = "00001801-0000-1000-8000-00805f9b34fb"
    DEVICE_INFORMATION = "0000180a-0000-1000-8000-00805f9b34fb"
    NORDIC_DFU = "000015301212efde1523785feabcd123"
    FLUFF = "dab91435b5a1e29cb041bcd562613bde"


class FurbyCharacteristic:
    """Furby Connect GATT characteristic UUIDs."""

    GENERALPLUS_WRITE = "dab91383b5a1e29cb041bcd562613bde"
    GENERALPLUS_LISTEN = "dab91382b5a1e29cb041bcd562613bde"
    NORDIC_WRITE = "dab90757b5a1e29cb041bcd562613bde"
    NORDIC_LISTEN = "dab90756b5a1e29cb041bcd562613bde"
    RSSI_LISTEN = "dab90755b5a1e29cb041bcd562613bde"
    FILE_WRITE = "dab90758b5a1e29cb041bcd562613bde"


# GeneralPlus command bytes
CMD_TRIGGER_SPECIFIC_ACTION = 0x13
CMD_GET_SLOT_ALLOCATION = 0x72
CMD_GET_SLOT_INFO = 0x73

# GeneralPlus response bytes
RESP_SLOTS_INFO = 0x72
RESP_GOT_SLOT_INFO = 0x73

# Furby stores up to 14 DLC slots (numbered 0-13).
MAX_DLC_SLOTS = 14

FURBY_NAME_FILTER = "furby"
DEFAULT_DLC_FILENAME = "SWAPOFWA.DLC"
IDLE_INTERVAL_SECONDS = 3.0


class FurbyProtocolError(ValueError):
    """Raised when a packet from a Furby cannot be parsed."""


@dataclass(frozen=True, slots=True)
class SlotAllocation:
    """Which DLC slots are filled and which one is active."""

    filled: frozenset[int]
    active: frozenset[int]


@dataclass(frozen=True, slots=True)
class DlcSlotInfo:
    """Metadata returned by a 0x73 slot-info query."""

    slot: int
    name: str
    size: int
    checksum: int
    active: bool = False


@dataclass(frozen=True, slots=True)
class DlcScanResult:
    """Result of querying every filled DLC slot on a Furby."""

    target: str
    slots: tuple[DlcSlotInfo, ...]
    matched_slot: DlcSlotInfo | None = None
    error: str | None = None

    @property
    def found(self) -> bool:
        return self.matched_slot is not None

    @property
    def found_name(self) -> str | None:
        return self.matched_slot.name if self.matched_slot is not None else None


def build_action_command(action: Action) -> bytes:
    """Build the 0x13 packet that triggers a specific Furby action."""

    for value in action.as_tuple():
        if not 0 <= value <= 0xFF:
            raise ValueError(f"Action value out of range: {action}")
    return bytes(
        [
            CMD_TRIGGER_SPECIFIC_ACTION,
            0x00,
            action.input,
            action.index,
            action.subindex,
            action.specific,
        ]
    )


def build_slot_allocation_command() -> bytes:
    return bytes([CMD_GET_SLOT_ALLOCATION])


def build_slot_info_command(slot: int) -> bytes:
    if not 0 <= slot < MAX_DLC_SLOTS:
        raise ValueError(f"DLC slot out of range: {slot}")
    return bytes([CMD_GET_SLOT_INFO, slot])


def parse_slot_allocation(packet: bytes) -> SlotAllocation:
    """Parse a 0x72 SlotsInfo packet.

    Furble reads the filled bitmask from bytes 3-4 and the active bitmask
    from bytes 7-8, so the parser does the same.
    """

    if len(packet) < 9:
        raise FurbyProtocolError(
            f"Slot allocation response is too short ({len(packet)} bytes)"
        )
    if packet[0] != RESP_SLOTS_INFO:
        raise FurbyProtocolError(
            f"Unexpected slot allocation response 0x{packet[0]:02x}"
        )

    filled_word = int.from_bytes(packet[3:5], "big")
    active_word = int.from_bytes(packet[7:9], "big")
    filled = frozenset(
        slot for slot in range(MAX_DLC_SLOTS) if filled_word & (1 << slot)
    )
    active = frozenset(
        slot for slot in range(MAX_DLC_SLOTS) if active_word & (1 << slot)
    )
    return SlotAllocation(filled=filled, active=active)


def parse_slot_info(packet: bytes) -> DlcSlotInfo:
    """Parse a 0x73 GotSlotInfoByIndex packet.

    Layout (as used by Furble):
        0      0x73
        1      slot number
        2-9    eight-byte DLC name (without the .DLC suffix)
        10-12  three-byte big-endian file size
        13-16  four-byte checksum
    """

    if len(packet) < 13:
        raise FurbyProtocolError(f"Slot info response is too short ({len(packet)} bytes)")
    if packet[0] != RESP_GOT_SLOT_INFO:
        raise FurbyProtocolError(f"Unexpected slot info response 0x{packet[0]:02x}")

    raw_name = packet[2:10].decode("ascii", errors="replace")
    # Names are NUL padded; underscores are sometimes used as padding too.
    name = raw_name.replace("\x00", "").strip(" _")
    size = int.from_bytes(packet[10:13], "big")
    checksum = int.from_bytes(packet[13:17], "big") if len(packet) >= 17 else 0
    return DlcSlotInfo(
        slot=packet[1],
        name=name,
        size=size,
        checksum=checksum,
    )


def normalize_dlc_name(name: str) -> str:
    """Reduce a DLC slot name to its comparison form.

    Furby reports only the first eight characters of an uploaded filename.
    The user-facing name is "SWAPOFWA.DLC", while a slot reports "SWAPOFWA",
    so the extension is removed before comparing.
    """

    normalized = name.strip().upper()
    if normalized.endswith(".DLC"):
        normalized = normalized[:-4]
    return normalized.strip(" _\x00")


def dlc_name_matches(slot_name: str, target_name: str = DEFAULT_DLC_FILENAME) -> bool:
    """Return True if a slot name identifies the requested DLC file."""

    slot_key = normalize_dlc_name(slot_name)
    target_key = normalize_dlc_name(target_name)
    return bool(slot_key and target_key and slot_key == target_key)


def with_active_flag(info: DlcSlotInfo, active_slots: frozenset[int]) -> DlcSlotInfo:
    return replace(info, active=info.slot in active_slots)

__all__ = [
    "DEFAULT_DLC_FILENAME",
    "IDLE_INTERVAL_SECONDS",
    "MAX_DLC_SLOTS",
    "DlcScanResult",
    "DlcSlotInfo",
    "FurbyCharacteristic",
    "FurbyProtocolError",
    "FurbyService",
    "SlotAllocation",
    "build_action_command",
    "build_slot_allocation_command",
    "build_slot_info_command",
    "dlc_name_matches",
    "normalize_dlc_name",
    "parse_slot_allocation",
    "parse_slot_info",
    "with_active_flag",
]
