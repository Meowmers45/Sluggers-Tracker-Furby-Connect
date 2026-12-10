from __future__ import annotations

from dataclasses import dataclass

from furby.teams import (
    best_label_match,
    match_team_choice,
    normalize_team_label,
    resolve_root_team,
    team_choice_labels,
)


@dataclass
class FakeTeam:
    name: str
    short_name: str


def test_normalize_team_label() -> None:
    assert normalize_team_label("  Mario   Fireballs! ") == "mario fireballs"


def test_resolves_full_and_short_team_names() -> None:
    mario = FakeTeam("Mario Fireballs", "Fireballs")
    bowser = FakeTeam("Bowser Monsters", "Monsters")
    assert resolve_root_team("Mario Fireballs", mario, bowser) is mario
    assert resolve_root_team("fireballs", mario, bowser) is mario
    assert resolve_root_team("BOWSER", mario, bowser) is bowser


def test_short_name_does_not_fuzzy_match_a_longer_character_name() -> None:
    birdo = FakeTeam("Birdo Bows", "Bows")
    bowser = FakeTeam("Bowser Monsters", "Monsters")
    assert resolve_root_team("Bows", birdo, bowser) is birdo


def test_typo_is_tolerated_but_gibberish_is_not() -> None:
    mario = FakeTeam("Mario Fireballs", "Fireballs")
    luigi = FakeTeam("Luigi Knights", "Knights")
    assert resolve_root_team("Mario Firebal", mario, luigi) is mario
    assert resolve_root_team("something else", mario, luigi) is None


def test_empty_label_returns_none() -> None:
    mario = FakeTeam("Mario Fireballs", "Fireballs")
    luigi = FakeTeam("Luigi Knights", "Knights")
    assert resolve_root_team(None, mario, luigi) is None
    assert resolve_root_team("   ", mario, luigi) is None


def test_ambiguous_match_returns_none() -> None:
    first = FakeTeam("Fireballs", "Fireballs")
    second = FakeTeam("Fireballs", "Fireballs")
    assert best_label_match("Fireballs", [(first, "Fireballs"), (second, "Fireballs")]) is None


def test_setup_team_choices_deduplicate_and_match() -> None:
    choices = team_choice_labels(["Mario Fireballs", "mario fireballs", "Luigi Knights"])
    assert choices == ["Mario Fireballs", "Luigi Knights"]
    assert match_team_choice("fireballs", choices) == "Mario Fireballs"
    assert match_team_choice("2", choices) is None
