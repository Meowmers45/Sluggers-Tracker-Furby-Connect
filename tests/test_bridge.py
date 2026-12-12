from __future__ import annotations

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
        self.scans = 0

    @property
    def connected(self) -> bool:
        return self.is_connected

    async def connect(self) -> None:
        self.is_connected = True

    async def disconnect(self) -> None:
        self.is_connected = False

    async def scan_dlc_slots(self) -> DlcScanResult:
        self.scans += 1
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


def start_bridge(client: FakeClient, **config_changes) -> tuple[FurbyBridge, list[DlcScanResult]]:
    scans: list[DlcScanResult] = []
    settings = {"enabled": True, "notify_connection": False, "dlc_settle_seconds": 0}
    settings.update(config_changes)
    bridge = FurbyBridge(
        FurbyConfig(**settings),
        on_ready=scans.append,
        client_factory=lambda **kwargs: client,
    )
    bridge.start()
    return bridge, scans


def test_bridge_connects_scans_and_sends_actions() -> None:
    client = FakeClient(found_scan())
    bridge, scans = start_bridge(client)
    try:
        assert wait_for(lambda: bridge.connected and bridge.ready and bridge.dlc_found)
        action = Action(32, 0, 0, 1, "cheer")
        assert bridge.send_action(action) is True
        assert wait_for(lambda: client.actions == [action])
    finally:
        bridge.stop(timeout=3.0)
    assert bridge.connected is False
    assert bridge.ready is False
    assert wait_for(lambda: len(scans) >= 1, timeout=1.0)


def test_personality_waits_for_settle_and_uses_fresh_rescan() -> None:
    client = FakeClient(DlcScanResult(target="SWAPOFWA.DLC", slots=()))
    bridge, scans = start_bridge(client, dlc_settle_seconds=1.0)
    try:
        assert wait_for(lambda: bridge.connected)
        # First scan finished but Furby is still working through its files.
        assert wait_for(lambda: len(scans) == 1)
        personality = PERSONALITY_ACTIONS[Personality.DJ]
        assert bridge.send_action(personality) is False

        # The DLC appears while Furby settles; the post-settle rescan finds it.
        client._scan = found_scan()
        assert wait_for(lambda: len(scans) >= 2, timeout=3.0)
        assert bridge.dlc_found is True
        assert bridge.send_action(personality) is True
        assert wait_for(lambda: client.actions == [personality])
    finally:
        bridge.stop(timeout=3.0)


def test_settle_window_blocks_personality_until_rescan() -> None:
    client = FakeClient(found_scan())
    bridge, scans = start_bridge(client, dlc_settle_seconds=1.0)
    try:
        assert wait_for(lambda: bridge.connected and bridge.ready)
        assert wait_for(lambda: len(scans) == 1, timeout=0.5)
        assert scans[0].found is True
        assert wait_for(lambda: len(scans) >= 2, timeout=3.0)
        assert bridge.dlc_found is True
    finally:
        bridge.stop(timeout=3.0)


def test_priority_actions_jump_the_queue() -> None:
    client = FakeClient(found_scan())
    bridge, _ = start_bridge(client)
    try:
        assert wait_for(lambda: bridge.connected and bridge.ready)
        personality = PERSONALITY_ACTIONS[Personality.CAT]
        reaction = Action(32, 0, 0, 1, "cheer")
        assert bridge.send_action(personality, front=True) is True
        assert bridge.send_action(reaction) is True
        assert wait_for(lambda: len(client.actions) == 2)
        assert client.actions == [personality, reaction]
    finally:
        bridge.stop(timeout=3.0)


def test_bridge_refuses_personality_action_without_dlc() -> None:
    client = FakeClient(DlcScanResult(target="SWAPOFWA.DLC", slots=()))
    bridge, _ = start_bridge(client)
    try:
        assert wait_for(lambda: bridge.connected and bridge.ready)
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
