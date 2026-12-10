from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

import furby.ble as ble
from furby.actions import Action
from furby.ble import (
    FurbyBleClient,
    FurbyConnectionError,
    FurbyUnavailableError,
)
from furby.protocol import FurbyCharacteristic


@dataclass
class FakeDevice:
    name: str
    address: str


class FakeScanner:
    devices: list[FakeDevice] = []
    raise_error = False

    @classmethod
    async def discover(cls, timeout: float):
        if cls.raise_error:
            raise RuntimeError("scan failed")
        return cls.devices


class FakeClient:
    actions: list[bytes] = []
    instances: list[FakeClient] = []

    def __init__(self, address: str, timeout: float = 10.0) -> None:
        self.address = address
        self.timeout = timeout
        self.is_connected = False
        self.callback = None
        self.actions = []
        self.disconnected = False
        type(self).instances.append(self)

    async def connect(self) -> None:
        self.is_connected = True

    async def disconnect(self) -> None:
        self.is_connected = False
        self.disconnected = True

    async def start_notify(self, characteristic: str, callback) -> None:
        assert characteristic == FurbyCharacteristic.GENERALPLUS_LISTEN
        self.callback = callback

    async def write_gatt_char(self, characteristic: str, data, response: bool = False):
        payload = bytes(data)
        assert characteristic == FurbyCharacteristic.GENERALPLUS_WRITE
        assert response is False
        if payload[0] == 0x72:
            filled = 1 << 1
            active = 1 << 1
            packet = bytes(
                [0x72, 0x0D, 0x00, (filled >> 8) & 0xFF, filled & 0xFF, 0x00, 0x00, (active >> 8) & 0xFF, active & 0xFF]
            )
            await self._notify(packet)
        elif payload[0] == 0x73:
            slot = payload[1]
            name = b"SWAPOFWA"
            size = (12345).to_bytes(3, "big")
            checksum = (0xAABBCCDD).to_bytes(4, "big")
            await self._notify(bytes([0x73, slot]) + name + size + checksum)
        elif payload[0] == 0x13:
            self.actions.append(payload)

    async def _notify(self, packet: bytes) -> None:
        assert self.callback is not None
        self.callback(None, packet)


def fake_bleak():
    return FakeClient, FakeScanner


def run(coro):
    return asyncio.run(coro)


def test_scan_connect_and_dlc_detection(monkeypatch) -> None:
    FakeScanner.devices = [FakeDevice("Furby Connect", "AA:BB:CC:DD:EE:FF")]
    FakeScanner.raise_error = False
    FakeClient.instances.clear()
    monkeypatch.setattr(ble, "_load_bleak", fake_bleak)

    async def scenario():
        client = FurbyBleClient(scan_timeout=1.0)
        await client.connect()
        assert client.connected
        assert client.address == "AA:BB:CC:DD:EE:FF"
        result = await client.scan_dlc_slots()
        await client.trigger_action(Action(32, 0, 0, 1, "cheer"))
        await client.disconnect()
        return result

    result = run(scenario())
    assert result.found
    assert result.matched_slot is not None
    assert result.matched_slot.slot == 1
    assert result.matched_slot.active is True
    assert FakeClient.instances[0].actions == [bytes([0x13, 0x00, 32, 0, 0, 1])]
    assert FakeClient.instances[0].disconnected


def test_no_furby_found_is_a_connection_error(monkeypatch) -> None:
    FakeScanner.devices = []
    FakeScanner.raise_error = False
    monkeypatch.setattr(ble, "_load_bleak", fake_bleak)

    async def scenario():
        client = FurbyBleClient(scan_timeout=1.0)
        await client.connect()

    with pytest.raises(FurbyConnectionError):
        run(scenario())


def test_scan_failure_is_a_connection_error(monkeypatch) -> None:
    FakeScanner.devices = []
    FakeScanner.raise_error = True
    monkeypatch.setattr(ble, "_load_bleak", fake_bleak)

    async def scenario():
        client = FurbyBleClient(scan_timeout=1.0)
        await client.connect()

    with pytest.raises(FurbyConnectionError):
        run(scenario())


def test_missing_bleak_is_reported(monkeypatch) -> None:
    def missing() -> None:
        raise FurbyUnavailableError("install bleak")

    monkeypatch.setattr(ble, "_load_bleak", missing)

    async def scenario():
        client = FurbyBleClient(address="AA:BB:CC:DD:EE:FF")
        await client.connect()

    with pytest.raises(FurbyUnavailableError):
        run(scenario())


def test_dlc_scan_reports_missing_target(monkeypatch) -> None:
    FakeScanner.devices = [FakeDevice("Furby Connect", "AA:BB:CC:DD:EE:FF")]
    FakeScanner.raise_error = False
    monkeypatch.setattr(ble, "_load_bleak", fake_bleak)

    async def scenario():
        client = FurbyBleClient(address="AA:BB:CC:DD:EE:FF")

        await client.connect()
        # The fake always reports SWAPOFWA, so ask for a different target.
        client._dlc_filename = "OTHER.DLC"
        result = await client.scan_dlc_slots()
        await client.disconnect()
        return result

    result = run(scenario())
    assert result.found is False
    assert result.slots[0].name == "SWAPOFWA"
