from __future__ import annotations

import threading
import time

from furby.actions import PERSONALITY_ACTIONS, Action, Personality
from furby.bridge import FurbyBridge
from furby.config import FurbyConfig
from furby.protocol import DlcScanResult, DlcSlotInfo


def found_scan() -> DlcScanResult:
    info = DlcSlotInfo(slot=2, name="SWAPOFWA", size=100, checksum=7, active=True)
    return DlcScanResult(target="SWAPOFWA.DLC", slots=(info,), matched_slot=info)


class FakeClient:
    def __init__(self, scan: DlcScanResult) -> None:
        self.address = "AA:BB:CC:DD:EE:FF"
        self._scan = scan
        self.is_connected = False
        self.actions: list[Action] = []

    @property
    def connected(self) -> bool:
        return self.is_connected

    async def connect(self) -> None:
        self.is_connected = True

    async def disconnect(self) -> None:
        self.is_connected = False

    async def scan_dlc_slots(self) -> DlcScanResult:
        return self._scan

    async def trigger_action(self, action: Action) -> None:
        self.actions.append(action)


def wait_for(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_bridge_connects_scans_and_sends_actions() -> None:
    client = FakeClient(found_scan())
    ready = threading.Event()
    bridge = FurbyBridge(
        FurbyConfig(enabled=True, notify_connection=False),
        on_ready=lambda scan: ready.set(),
        client_factory=lambda **kwargs: client,
    )
    bridge.start()
    try:
        assert ready.wait(2.0)
        assert wait_for(lambda: bridge.connected and bridge.dlc_found)
        action = Action(32, 0, 0, 1, "cheer")
        assert bridge.send_action(action) is True
        assert wait_for(lambda: client.actions == [action])
    finally:
        bridge.stop(timeout=3.0)
    assert bridge.connected is False


def test_bridge_refuses_personality_action_without_dlc() -> None:
    client = FakeClient(DlcScanResult(target="SWAPOFWA.DLC", slots=()))
    ready = threading.Event()
    bridge = FurbyBridge(
        FurbyConfig(enabled=True, notify_connection=False),
        on_ready=lambda scan: ready.set(),
        client_factory=lambda **kwargs: client,
    )
    bridge.start()
    try:
        assert ready.wait(2.0)
        assert wait_for(lambda: bridge.connected)
        assert bridge.send_action(PERSONALITY_ACTIONS[Personality.DJ]) is False
        normal = Action(32, 0, 0, 1, "cheer")
        assert bridge.send_action(normal) is True
        assert wait_for(lambda: client.actions == [normal])
    finally:
        bridge.stop(timeout=3.0)


def test_bridge_send_action_is_false_when_disconnected() -> None:
    bridge = FurbyBridge(
        FurbyConfig(enabled=True, notify_connection=False),
        client_factory=lambda **kwargs: FakeClient(found_scan()),
    )
    assert bridge.send_action(Action(32, 0, 0, 1, "cheer")) is False
