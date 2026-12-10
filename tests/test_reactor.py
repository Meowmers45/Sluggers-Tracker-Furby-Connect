from __future__ import annotations

from dataclasses import dataclass

from furby.actions import (
    CHEER,
    CHEER_ALT,
    GROAN,
    HUG,
    PERSONALITY_ACTIONS,
    SAD,
    VICTORY,
    GameEvent,
    Personality,
)
from furby.config import FurbyConfig
from furby.protocol import DlcScanResult, DlcSlotInfo
from furby.reactor import FurbyReactor


@dataclass
class FakeTeam:
    name: str
    short_name: str


MARIO = FakeTeam("Mario Fireballs", "Fireballs")
LUIGI = FakeTeam("Luigi Knights", "Knights")


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeBridge:
    def __init__(self, scan: DlcScanResult | None = None) -> None:
        self._scan = scan
        self._connected = True
        self.sent = []
        self.started = False

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def dlc_scan(self) -> DlcScanResult | None:
        return self._scan

    @dlc_scan.setter
    def dlc_scan(self, value: DlcScanResult | None) -> None:
        self._scan = value

    @property
    def dlc_found(self) -> bool:
        return bool(self._scan and self._scan.found)

    def send_action(self, action) -> bool:
        if action.input == 73 and not self.dlc_found:
            return False
        self.sent.append(action)
        return True

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.started = False


def found_scan(slot: int = 4, active: bool = True) -> DlcScanResult:
    info = DlcSlotInfo(slot=slot, name="SWAPOFWA", size=12345, checksum=1, active=active)
    return DlcScanResult(
        target="SWAPOFWA.DLC",
        slots=(info,),
        matched_slot=info,
    )


def empty_scan() -> DlcScanResult:
    return DlcScanResult(target="SWAPOFWA.DLC", slots=())


def make_reactor(
    bridge: FakeBridge,
    *,
    personality: str = "auto",
    cooldown: float = 0.0,
    clock: FakeClock | None = None,
) -> FurbyReactor:
    config = FurbyConfig(
        enabled=True,
        team="Mario Fireballs",
        personality=personality,
        reaction_cooldown_seconds=cooldown,
        notify_connection=False,
    )
    return FurbyReactor(config, bridge=bridge, clock=clock or FakeClock())


def test_personality_is_sent_when_dlc_is_already_present() -> None:
    bridge = FakeBridge(found_scan(slot=4))
    reactor = make_reactor(bridge, personality="ninja")
    reactor.on_match_start(MARIO, LUIGI)
    assert bridge.sent == [PERSONALITY_ACTIONS[Personality.NINJA]]


def test_auto_personality_rotates_each_game() -> None:
    bridge = FakeBridge(found_scan())
    reactor = make_reactor(bridge, personality="auto")
    reactor.on_match_start(MARIO, LUIGI)
    assert bridge.sent[0] == PERSONALITY_ACTIONS[Personality.BASE]

    bridge.sent.clear()
    reactor.on_match_start(MARIO, LUIGI)
    assert bridge.sent[0] == PERSONALITY_ACTIONS[Personality.DJ]


def test_pending_personality_is_applied_when_bridge_becomes_ready() -> None:
    bridge = FakeBridge(None)
    reactor = make_reactor(bridge, personality="princess")
    reactor.on_match_start(MARIO, LUIGI)
    assert bridge.sent == []

    scan = found_scan()
    bridge.dlc_scan = scan
    reactor._on_bridge_ready(scan)
    assert bridge.sent == [PERSONALITY_ACTIONS[Personality.PRINCESS]]


def test_no_personality_action_without_dlc() -> None:
    bridge = FakeBridge(empty_scan())
    reactor = make_reactor(bridge, personality="base")
    reactor.on_match_start(MARIO, LUIGI)
    assert bridge.sent == []
    assert all(action.input != 73 for action in bridge.sent)


def test_reactions_favour_root_team_and_opponent() -> None:
    bridge = FakeBridge(None)
    clock = FakeClock()
    reactor = make_reactor(bridge, clock=clock)
    reactor.on_match_start(MARIO, LUIGI)

    reactor.on_event(GameEvent.RUN_SCORED, MARIO)
    assert bridge.sent[-1] in (CHEER, CHEER_ALT, HUG)

    clock.advance(3.0)
    reactor.on_event(GameEvent.RUN_SCORED, LUIGI)
    assert bridge.sent[-1] == GROAN


def test_reaction_cooldown_suppresses_rapid_events() -> None:
    bridge = FakeBridge(None)
    clock = FakeClock()
    reactor = make_reactor(bridge, clock=clock, cooldown=0.5)
    reactor.on_match_start(MARIO, LUIGI)

    reactor.on_event(GameEvent.STRIKEOUT, MARIO)
    count = len(bridge.sent)
    clock.advance(1.0)
    reactor.on_event(GameEvent.STRIKEOUT, MARIO)
    assert len(bridge.sent) == count

    clock.advance(4.0)
    reactor.on_event(GameEvent.STRIKEOUT, MARIO)
    assert len(bridge.sent) == count + 1


def test_match_end_win_and_loss_reactions() -> None:
    bridge = FakeBridge(None)
    reactor = make_reactor(bridge)
    reactor.on_match_start(MARIO, LUIGI)
    reactor.on_match_end(MARIO)
    assert bridge.sent[-1] == VICTORY

    bridge.sent.clear()
    reactor.on_match_start(MARIO, LUIGI)
    reactor.on_match_end(LUIGI)
    assert bridge.sent[-1] == SAD


def test_unresolved_root_team_disables_reactions() -> None:
    bridge = FakeBridge(None)
    config = FurbyConfig(
        enabled=True,
        team="Nonexistent Team",
        notify_connection=False,
        reaction_cooldown_seconds=0.0,
    )
    reactor = FurbyReactor(config, bridge=bridge, clock=FakeClock())
    reactor.on_match_start(MARIO, LUIGI)
    reactor.on_event(GameEvent.RUN_SCORED, MARIO)
    assert bridge.sent == []


def test_disabled_config_does_not_start_or_react() -> None:
    bridge = FakeBridge(None)
    reactor = FurbyReactor(FurbyConfig(enabled=False), bridge=bridge)
    reactor.start()
    assert bridge.started is False
    reactor.on_match_start(MARIO, LUIGI)
    reactor.on_event(GameEvent.RUN_SCORED, MARIO)
    assert bridge.sent == []
