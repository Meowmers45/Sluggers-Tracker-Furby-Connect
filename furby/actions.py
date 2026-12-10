"""Furby reaction catalogue for Sluggers Stat Tracker.

Action IDs are taken from the Bluefluff action list:
https://github.com/Jeija/bluefluff/blob/master/doc/actionlist.md

Only documented, non-destructive action inputs are used here.  Input 33
(speaking names) is deliberately avoided because values above 128 can put a
Furby into a bad state, and input 73 is only used for DLC personalities after
the SWAPOFWA.DLC check succeeds.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum


@dataclass(frozen=True, slots=True)
class Action:
    """A four-part Furby action selector (input, index, subindex, specific)."""

    input: int
    index: int
    subindex: int
    specific: int
    label: str = ""

    @property
    def code(self) -> str:
        return f"({self.input},{self.index},{self.subindex},{self.specific})"

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.input, self.index, self.subindex, self.specific)


class Personality(IntEnum):
    """The seven personalities enabled by SWAPOFWA.DLC."""

    BASE = 0
    DJ = 1
    PRINCESS = 2
    NINJA = 3
    PIRATE = 4
    CAT = 5
    POPSTAR = 6

    @property
    def label(self) -> str:
        return self.name.title()


PERSONALITIES: tuple[Personality, ...] = tuple(Personality)

PERSONALITY_ACTIONS: dict[Personality, Action] = {
    personality: Action(
        input=73,
        index=0,
        subindex=0,
        specific=int(personality),
        label=f"{personality.label} personality",
    )
    for personality in PERSONALITIES
}


# --- Reaction actions -------------------------------------------------------
# The labels quote the Bluefluff action-list descriptions so it is easy to
# check a reaction against the source table.
CONNECTED = Action(34, 0, 0, 0, 'Connected!')
VICTORY = Action(34, 0, 0, 3, '"yes! The day is ours"')
CHEER = Action(32, 0, 0, 0, '"love it!"')
CHEER_ALT = Action(32, 0, 0, 1, '"so in to this!"')
BIG_CHEER = Action(2, 0, 0, 2, "laughter, squeal")
LAUGH = Action(2, 3, 0, 3, "gefaw laughter")
HUG = Action(5, 0, 0, 0, 'trumpet "oh kah furb!"')
GROAN = Action(32, 0, 1, 1, '"noo likey!"')
DISAPPOINTED = Action(32, 0, 1, 0, '"hmm, not so sure"')
WHINE = Action(3, 4, 1, 0, "whining")
SAD = Action(3, 4, 1, 2, 'whimper')
SURPRISED = Action(20, 0, 0, 0, '"huh! What was that?"')


class GameEvent(Enum):
    """Game events that can produce a Furby reaction."""

    RUN_SCORED = "run scored"
    HOME_RUN = "home run"
    HIT = "hit"
    WALK = "walk"
    STRIKEOUT = "strikeout"
    DOUBLE_PLAY = "double play"
    TRIPLE_PLAY = "triple play"
    ERROR = "error"
    STOLEN_BASE = "stolen base"
    CAUGHT_STEALING = "caught stealing"
    STAR_SWING = "star swing"
    STAR_PITCH = "star pitch"

    @property
    def label(self) -> str:
        return self.value


# For each event, the first list is used when the event favours the team the
# Furby is rooting for, and the second list is used when it favours the other
# team.  A list gives us some variety instead of replaying one sound forever.
REACTION_TABLE: dict[GameEvent, dict[bool, tuple[Action, ...]]] = {
    GameEvent.RUN_SCORED: {
        True: (CHEER, CHEER_ALT, HUG),
        False: (GROAN, SAD),
    },
    GameEvent.HOME_RUN: {
        True: (BIG_CHEER, LAUGH, HUG),
        False: (SURPRISED, SAD),
    },
    GameEvent.HIT: {
        True: (CHEER,),
        False: (GROAN,),
    },
    GameEvent.WALK: {
        True: (CHEER_ALT,),
        False: (DISAPPOINTED,),
    },
    GameEvent.STRIKEOUT: {
        True: (LAUGH, BIG_CHEER),
        False: (SAD, WHINE),
    },
    GameEvent.DOUBLE_PLAY: {
        True: (LAUGH,),
        False: (WHINE, SAD),
    },
    GameEvent.TRIPLE_PLAY: {
        True: (BIG_CHEER,),
        False: (SAD,),
    },
    GameEvent.ERROR: {
        True: (LAUGH,),
        False: (WHINE,),
    },
    GameEvent.STOLEN_BASE: {
        True: (CHEER,),
        False: (GROAN,),
    },
    GameEvent.CAUGHT_STEALING: {
        True: (LAUGH,),
        False: (SAD,),
    },
    GameEvent.STAR_SWING: {
        True: (CHEER,),
        False: (SURPRISED,),
    },
    GameEvent.STAR_PITCH: {
        True: (LAUGH,),
        False: (SURPRISED,),
    },
}


# Minimum seconds between two reactions of the same kind.  These keep a busy
# half-inning from flooding the BLE link with action packets.
EVENT_COOLDOWNS: dict[GameEvent, float] = {
    GameEvent.RUN_SCORED: 2.5,
    GameEvent.HOME_RUN: 1.0,
    GameEvent.HIT: 6.0,
    GameEvent.WALK: 6.0,
    GameEvent.STRIKEOUT: 4.0,
    GameEvent.DOUBLE_PLAY: 2.0,
    GameEvent.TRIPLE_PLAY: 2.0,
    GameEvent.ERROR: 8.0,
    GameEvent.STOLEN_BASE: 6.0,
    GameEvent.CAUGHT_STEALING: 6.0,
    GameEvent.STAR_SWING: 5.0,
    GameEvent.STAR_PITCH: 5.0,
}

# Home runs and end-of-game reactions should not be suppressed by the global
# cooldown, because they are the most important moments of a game.
PRIORITY_EVENTS: frozenset[GameEvent] = frozenset({GameEvent.HOME_RUN})
DEFAULT_EVENT_COOLDOWN = 4.0


def reaction_actions(event: GameEvent, favours_root_team: bool) -> tuple[Action, ...]:
    """Return the documented reactions for an event and perspective."""

    return REACTION_TABLE[event][bool(favours_root_team)]


def event_cooldown(event: GameEvent) -> float:
    return EVENT_COOLDOWNS.get(event, DEFAULT_EVENT_COOLDOWN)

__all__ = [
    "BIG_CHEER",
    "CHEER",
    "CHEER_ALT",
    "CONNECTED",
    "DISAPPOINTED",
    "EVENT_COOLDOWNS",
    "GROAN",
    "HUG",
    "LAUGH",
    "PERSONALITIES",
    "PERSONALITY_ACTIONS",
    "PRIORITY_EVENTS",
    "REACTION_TABLE",
    "SAD",
    "SURPRISED",
    "VICTORY",
    "WHINE",
    "Action",
    "GameEvent",
    "Personality",
    "event_cooldown",
    "reaction_actions",
]
