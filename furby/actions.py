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

# Play-by-play reactions: every pitch, contact, ball state change and score.
# Bluefluff lists inputs 1-6 as generic reactions, 7 as farts/burps and 20 as
# reactions to loud noises.
BALL_ONE = Action(32, 0, 1, 0, '"hmm, not so sure"')
STRIKE_CALL = Action(32, 0, 1, 1, '"noo likey!"')
BATTER_HIT = Action(20, 0, 0, 0, '"huh! What was that?"')
BALL_HIT = Action(20, 0, 0, 1, '"eeeeh!" relieved giggle')
BALL_LOOSE = Action(20, 0, 0, 3, '"eh, um, okay"')
BALL_THROWN = Action(20, 0, 0, 2, 'stammering "kah hearing things?"')
BALL_HELD = Action(4, 2, 0, 0, 'snoring "doo? Oh, hi!"')
BALL_CAUGHT = Action(20, 0, 1, 1, "mumbling")
FOUL_BALL = Action(20, 0, 1, 0, '"uh uh uh ah" scream')
FAIR_BALL = Action(32, 0, 0, 1, '"so in to this!"')
PLAY_START = Action(32, 0, 2, 0, '"feel, cozy"')
PLAY_PAUSED = Action(32, 0, 2, 1, '"huh? Not tired!" yawn')
SCORE_UPDATE = Action(6, 3, 0, 0, '"oh," chuckle')
INNING_CHANGE = Action(6, 2, 0, 1, '"huh!? Oh way…" giggle, yawn')
NEW_BATTER = Action(32, 0, 3, 0, '"caaan dig it"')
PITCHER_CHANGE = Action(32, 0, 3, 1, '"may-may oo-nye?"')
PICKOFF = Action(6, 3, 0, 3, '"huh, woah woah woah"')
BUDDY_JUMP = Action(20, 0, 1, 3, '"gah, what dat what dat who de what why!"')
GROUND_OUT = Action(32, 0, 4, 1, '"gets all of the food, yes yes"')
BIG_SCORE = Action(7, 0, 0, 4, 'musical fart "triple threat"')
COMEBACK = Action(34, 0, 0, 1, "THX-ish noise")
REPLAY = Action(35, 0, 0, 0, '"oooh, pick a good one!"')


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
    STAR_HIT = "star hit"
    BATTER_HIT = "batter hit"
    BALL_HIT = "ball hit"
    BALL_THROWN = "ball thrown"
    BALL_LOOSE = "ball loose"
    BALL_HELD = "ball held"
    BALL_CAUGHT = "ball caught"
    FOUL_BALL = "foul ball"
    FAIR_BALL = "fair ball"
    GROUND_OUT = "ground out"
    BUDDY_JUMP = "buddy jump"
    PICKOFF = "pickoff"
    BEAN_BALL = "hit by pitch"
    SAC_FLY = "sacrifice fly"
    BALL = "ball"
    STRIKE = "strike"
    INNING_CHANGE = "inning change"
    SCORE_UPDATE = "score update"
    BIG_SCORE = "big score"
    COMEBACK = "comeback"
    NEW_BATTER = "new batter"
    PITCHER_CHANGE = "pitcher change"
    PLAY_PAUSED = "game paused"
    REPLAY = "replay"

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
    GameEvent.STAR_HIT: {
        True: (HUG, CHEER_ALT),
        False: (GROAN, DISAPPOINTED),
    },
    GameEvent.BATTER_HIT: {
        True: (BATTER_HIT,),
        False: (BATTER_HIT,),
    },
    GameEvent.BALL_HIT: {
        True: (BALL_HIT,),
        False: (BALL_HIT,),
    },
    GameEvent.BALL_THROWN: {
        True: (BALL_THROWN,),
        False: (BALL_THROWN,),
    },
    GameEvent.BALL_LOOSE: {
        True: (BALL_LOOSE,),
        False: (BALL_LOOSE,),
    },
    GameEvent.BALL_HELD: {
        True: (BALL_HELD,),
        False: (BALL_HELD,),
    },
    GameEvent.BALL_CAUGHT: {
        True: (GROAN,),
        False: (BALL_CAUGHT, LAUGH),
    },
    GameEvent.FOUL_BALL: {
        True: (FOUL_BALL,),
        False: (FOUL_BALL,),
    },
    GameEvent.FAIR_BALL: {
        True: (FAIR_BALL,),
        False: (FAIR_BALL,),
    },
    GameEvent.GROUND_OUT: {
        True: (GROUND_OUT,),
        False: (GROUND_OUT,),
    },
    GameEvent.BUDDY_JUMP: {
        True: (BUDDY_JUMP,),
        False: (BUDDY_JUMP,),
    },
    GameEvent.PICKOFF: {
        True: (PICKOFF,),
        False: (PICKOFF,),
    },
    GameEvent.BEAN_BALL: {
        True: (WHINE,),
        False: (SURPRISED,),
    },
    GameEvent.SAC_FLY: {
        True: (CHEER,),
        False: (GROAN,),
    },
    # Reserved for a lead-changing play; no game hook emits it yet.
    GameEvent.COMEBACK: {
        True: (COMEBACK,),
        False: (COMEBACK,),
    },
    GameEvent.BALL: {
        True: (BALL_ONE,),
        False: (BALL_ONE,),
    },
    GameEvent.STRIKE: {
        True: (STRIKE_CALL,),
        False: (STRIKE_CALL,),
    },
    GameEvent.INNING_CHANGE: {
        True: (INNING_CHANGE,),
        False: (INNING_CHANGE,),
    },
    GameEvent.SCORE_UPDATE: {
        True: (SCORE_UPDATE,),
        False: (SCORE_UPDATE,),
    },
    GameEvent.BIG_SCORE: {
        True: (BIG_SCORE,),
        False: (WHINE,),
    },
    GameEvent.NEW_BATTER: {
        True: (NEW_BATTER,),
        False: (NEW_BATTER,),
    },
    GameEvent.PITCHER_CHANGE: {
        True: (PITCHER_CHANGE,),
        False: (PITCHER_CHANGE,),
    },
    GameEvent.PLAY_PAUSED: {
        True: (PLAY_PAUSED,),
        False: (PLAY_PAUSED,),
    },
    GameEvent.REPLAY: {
        True: (REPLAY,),
        False: (REPLAY,),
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
    GameEvent.STAR_HIT: 2.0,
    # Play-by-play reactions are short and meant to follow the game closely,
    # so they only get a brief cooldown to protect the Bluetooth link.
    GameEvent.BATTER_HIT: 0.5,
    GameEvent.BALL_HIT: 0.5,
    GameEvent.BALL_THROWN: 0.5,
    GameEvent.BALL_LOOSE: 0.5,
    GameEvent.BALL_HELD: 0.5,
    GameEvent.BALL_CAUGHT: 0.5,
    GameEvent.FOUL_BALL: 0.5,
    GameEvent.FAIR_BALL: 0.5,
    GameEvent.GROUND_OUT: 0.5,
    GameEvent.BUDDY_JUMP: 0.5,
    GameEvent.PICKOFF: 0.5,
    GameEvent.BEAN_BALL: 0.5,
    GameEvent.SAC_FLY: 0.5,
    GameEvent.BALL: 0.5,
    GameEvent.STRIKE: 0.5,
    GameEvent.INNING_CHANGE: 0.5,
    GameEvent.SCORE_UPDATE: 0.5,
    GameEvent.BIG_SCORE: 2.0,
    GameEvent.COMEBACK: 2.0,
    GameEvent.NEW_BATTER: 0.5,
    GameEvent.PITCHER_CHANGE: 0.5,
    GameEvent.PLAY_PAUSED: 0.5,
    GameEvent.REPLAY: 0.5,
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
