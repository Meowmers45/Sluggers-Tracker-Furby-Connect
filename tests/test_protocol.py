from __future__ import annotations

import pytest

from furby.actions import Action, Personality
from furby.protocol import (
    DlcSlotInfo,
    FurbyProtocolError,
    build_action_command,
    build_slot_allocation_command,
    build_slot_info_command,
    dlc_name_matches,
    normalize_dlc_name,
    parse_slot_allocation,
    parse_slot_info,
    with_active_flag,
)


def test_build_action_command_uses_0x13_packet() -> None:
    packet = build_action_command(Action(32, 0, 0, 1, "cheer"))
    assert packet == bytes([0x13, 0x00, 32, 0, 0, 1])


def test_build_slot_queries() -> None:
    assert build_slot_allocation_command() == b"\x72"
    assert build_slot_info_command(13) == bytes([0x73, 13])
    with pytest.raises(ValueError):
        build_slot_info_command(14)


def test_parse_slot_allocation_reads_filled_and_active_masks() -> None:
    # Furble reads filled bits from bytes 3-4 and active bits from bytes 7-8.
    packet = bytes([0x72, 0x0D, 0x00, 0x00, 0b000101, 0x00, 0x00, 0x00, 0b000100])
    allocation = parse_slot_allocation(packet)
    assert allocation.filled == frozenset({0, 2})
    assert allocation.active == frozenset({2})


def test_parse_slot_allocation_rejects_bad_packets() -> None:
    with pytest.raises(FurbyProtocolError):
        parse_slot_allocation(b"\x72")
    with pytest.raises(FurbyProtocolError):
        parse_slot_allocation(b"\x73" * 9)


def test_parse_slot_info_from_furble_sample() -> None:
    # 73 0d 5455303032393439 04c95a 2754ea15
    packet = bytes.fromhex("730d545530303239343904c95a2754ea15")
    info = parse_slot_info(packet)
    assert info.slot == 13
    assert info.name == "TU002949"
    assert info.size == 0x04C95A
    assert info.checksum == 0x2754EA15
    assert info.active is False


def test_parse_slot_info_allows_short_checksum() -> None:
    packet = bytes.fromhex("7301535741504f465741000001")
    info = parse_slot_info(packet)
    assert info.slot == 1
    assert info.name == "SWAPOFWA"
    assert info.checksum == 0


def test_dlc_name_matching_handles_suffix_and_case() -> None:
    assert normalize_dlc_name(" SWAPOFWA.DLC ") == "SWAPOFWA"
    assert normalize_dlc_name("swapofwa___") == "SWAPOFWA"
    assert dlc_name_matches("SWAPOFWA", "SWAPOFWA.DLC")
    assert dlc_name_matches("swapofwa", "SWAPOFWA.DLC")
    assert not dlc_name_matches("SOMETHING", "SWAPOFWA.DLC")
    assert not dlc_name_matches("", "SWAPOFWA.DLC")


def test_with_active_flag_returns_copy() -> None:
    info = DlcSlotInfo(slot=3, name="SWAPOFWA", size=10, checksum=1)
    updated = with_active_flag(info, frozenset({3}))
    assert updated.active is True
    assert info.active is False


def test_personality_actions_are_input_73() -> None:
    from furby.actions import PERSONALITY_ACTIONS

    for personality in Personality:
        action = PERSONALITY_ACTIONS[personality]
        assert action.as_tuple() == (73, 0, 0, int(personality))
