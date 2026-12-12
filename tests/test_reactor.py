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
        self._ready = scan is not None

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

    @property
    def ready(self) -> bool:
        return self._ready

    def send_action(self, action, *, front: bool = False) -> bool:
        if action.input == 73 and not self.dlc_found:
            return False
        if front:
            self.sent.insert(0, action)
            return True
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
    settle: float = 0.0,
    clock: FakeClock | None = None,
) -> FurbyReactor:
    config = FurbyConfig(
        enabled=True,
        team="Mario Fireballs",
        personality=personality,
        reaction_cooldown_seconds=cooldown,
        dlc_settle_seconds=settle,
        notify_connection=False,
    )
    return FurbyReactor(config, bridge=bridge, clock=clock or FakeClock())


def personality_actions(sent: list) -> list:
    return [action for action in sent if action.input == 73]


def connect(reactor: FurbyReactor, bridge: FakeBridge, scan: DlcScanResult) -> None:
    """Initial scan, sent while Furby is still busy with its DLC files."""

    bridge.dlc_scan = scan
    bridge._ready = True
    reactor._on_bridge_ready(scan)


def settle(reactor: FurbyReactor, bridge: FakeBridge, scan: DlcScanResult) -> None:
    """Post-settle rescan sent once the BLE thread waited out the window."""

    bridge.dlc_scan = scan
    reactor._on_bridge_ready(scan, settled=True)


def test_personality_is_sent_once_dlc_has_settled() -> None:
    bridge = FakeBridge(found_scan(slot=4))
    reactor = make_reactor(bridge, personality="ninja")
    reactor.on_match_start(MARIO, LUIGI)
    settle(reactor, bridge, found_scan(slot=4))
    assert personality_actions(bridge.sent) == [PERSONALITY_ACTIONS[Personality.NINJA]]


def test_auto_personality_rotates_each_game() -> None:
    bridge = FakeBridge(found_scan())
    reactor = make_reactor(bridge, personality="auto")
    reactor.on_match_start(MARIO, LUIGI)
    settle(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == [PERSONALITY_ACTIONS[Personality.BASE]]

    bridge.sent.clear()
    reactor.on_match_start(MARIO, LUIGI)
    settle(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == [PERSONALITY_ACTIONS[Personality.DJ]]


def test_personality_waits_out_the_settle_window() -> None:
    clock = FakeClock()
    bridge = FakeBridge(None)
    reactor = make_reactor(bridge, personality="princess", settle=10.0, clock=clock)
    reactor.on_match_start(MARIO, LUIGI)
    assert bridge.sent == []

    # First slot query happens while Furby is still busy with its files.
    connect(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == []

    # A reaction may still fire during the settle window...
    reactor.on_event(GameEvent.STRIKEOUT, MARIO)
    assert bridge.sent and all(action.input != 73 for action in bridge.sent)

    # ...but the personality change waits for the settled scan.
    clock.advance(10.0)
    settle(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == [PERSONALITY_ACTIONS[Personality.PRINCESS]]
    # Personality is queued ahead of pending reactions.
    assert bridge.sent[0].input == 73


def test_settled_scan_uses_fresh_dlc_state() -> None:
    clock = FakeClock()
    bridge = FakeBridge(None)
    reactor = make_reactor(bridge, personality="cat", settle=20.0, clock=clock)
    reactor.on_match_start(MARIO, LUIGI)

    # The first check runs before Furby has finished reading its files.
    connect(reactor, bridge, empty_scan())
    assert personality_actions(bridge.sent) == []

    reactor.on_event(GameEvent.RUN_SCORED, MARIO)
    assert bridge.sent

    # Second scan, after the settle window, now sees SWAPOFWA.DLC.
    clock.advance(20.0)
    settle(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == [PERSONALITY_ACTIONS[Personality.CAT]]


def test_personality_is_retried_after_link_drops_before_send() -> None:
    clock = FakeClock()
    bridge = FakeBridge(None)
    reactor = make_reactor(bridge, personality="pirate", settle=10.0, clock=clock)
    reactor.on_match_start(MARIO, LUIGI)
    connect(reactor, bridge, found_scan())
    clock.advance(10.0)
    settle(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == [PERSONALITY_ACTIONS[Personality.PIRATE]]

    # The link drops and reconnects before the queued packet went out.
    bridge._connected = False
    bridge._ready = False
    reactor.on_bridge_disconnected()
    clock.advance(2.0)
    bridge._connected = True
    connect(reactor, bridge, found_scan())
    clock.advance(10.0)
    settle(reactor, bridge, found_scan())
    assert personality_actions(bridge.sent) == [
        PERSONALITY_ACTIONS[Personality.PIRATE],
        PERSONALITY_ACTIONS[Personality.PIRATE],
    ]


def test_no_personality_action_without_dlc() -> None:
    bridge = FakeBridge(empty_scan())
    reactor = make_reactor(bridge, personality="base")
    reactor.on_match_start(MARIO, LUIGI)
    settle(reactor, bridge, empty_scan())
    assert personality_actions(bridge.sent) == []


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


def test_play_by_play_events_are_reacted_to() -> None:
    bridge = FakeBridge(None)
    clock = FakeClock()
    reactor = make_reactor(bridge, clock=clock, cooldown=0.0)
    reactor.on_match_start(MARIO, LUIGI)
    bridge.sent.clear()

    events = (
        GameEvent.BALL,
        GameEvent.STRIKE,
        GameEvent.BATTER_HIT,
        GameEvent.BALL_HIT,
        GameEvent.BALL_THROWN,
        GameEvent.BALL_LOOSE,
        GameEvent.BALL_HELD,
        GameEvent.FOUL_BALL,
        GameEvent.FAIR_BALL,
        GameEvent.SCORE_UPDATE,
        GameEvent.INNING_CHANGE,
        GameEvent.REPLAY,
        GameEvent.PLAY_PAUSED,
        GameEvent.NEW_BATTER,
        GameEvent.PITCHER_CHANGE,
    )
    for event in events:
        clock.advance(0.6)
        before = len(bridge.sent)
        reactor.on_event(event, MARIO)
        assert len(bridge.sent) == before + 1, event


def test_play_by_play_cooldowns_suppress_repeats() -> None:
    bridge = FakeBridge(None)
    clock = FakeClock()
    reactor = make_reactor(bridge, clock=clock, cooldown=0.0)
    reactor.on_match_start(MARIO, LUIGI)
    bridge.sent.clear()

    reactor.on_event(GameEvent.BALL, MARIO)
    reactor.on_event(GameEvent.BALL, MARIO)
    assert len(bridge.sent) == 1
    clock.advance(0.5)
    reactor.on_event(GameEvent.BALL, MARIO)
    assert len(bridge.sent) == 2


def test_every_event_has_a_reaction() -> None:
    from furby.actions import REACTION_TABLE

    assert set(REACTION_TABLE) == set(GameEvent)
    for event in GameEvent:
        for favours in (True, False):
            assert REACTION_TABLE[event][favours], (event, favours)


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


def test_home_run_is_never_skipped() -> None:
    bridge = FakeBridge(None)
    clock = FakeClock()
    reactor = make_reactor(bridge, clock=clock, cooldown=30.0)
    reactor.on_match_start(MARIO, LUIGI)
    bridge.sent.clear()

    reactor.on_event(GameEvent.HOME_RUN, MARIO)
    clock.advance(1.0)
    reactor.on_event(GameEvent.HOME_RUN, MARIO)
    assert len(bridge.sent) == 2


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
