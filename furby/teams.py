"""Team-label matching for the Furby rooting-team setting."""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from typing import Any, TypeVar

T = TypeVar("T")


def normalize_team_label(value: str) -> str:
    """Case- and punctuation-insensitive form used for matching."""

    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.lower()).split())


def team_labels(team: Any) -> list[str]:
    """Return the full and short names of a tracker Team object."""

    labels: list[str] = []
    for attribute in ("name", "short_name"):
        try:
            value = getattr(team, attribute)
        except Exception:
            continue
        if isinstance(value, str) and value.strip():
            labels.append(value)
    return labels


def _match_score(target: str, candidate: str) -> int:
    """Score how well a user label matches a candidate team label."""

    if not target or not candidate:
        return 0
    if target == candidate:
        return 100

    target_tokens = set(target.split())
    candidate_tokens = set(candidate.split())
    if target_tokens and target_tokens.issubset(candidate_tokens):
        return 90

    ratio = difflib.SequenceMatcher(None, target, candidate).ratio()
    return int(round(ratio * 100))


def best_label_match(
    label: str,
    candidates: Sequence[tuple[T, str]],
    *,
    threshold: int = 78,
) -> T | None:
    """Return the single best candidate, or None if nothing is clear enough."""

    target = normalize_team_label(label)
    if not target:
        return None

    scored: list[tuple[int, T]] = []
    for value, candidate_label in candidates:
        candidate = normalize_team_label(candidate_label)
        score = _match_score(target, candidate)
        if score >= threshold:
            scored.append((score, value))

    if not scored:
        return None

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_value = scored[0]
    if len(scored) > 1 and scored[1][0] == best_score and scored[1][1] is not best_value:
        # Two different teams match equally well; do not guess.
        return None
    return best_value


def resolve_root_team(label: str | None, team1: Any, team2: Any) -> Any | None:
    """Find the tracker team that matches the configured rooting team."""

    if not label:
        return None
    candidates: list[tuple[Any, str]] = []
    for team in (team1, team2):
        for team_label in team_labels(team):
            candidates.append((team, team_label))
    return best_label_match(label, candidates)


def team_choice_labels(known_teams: Sequence[str]) -> list[str]:
    """Deduplicate team names for the setup prompt."""

    seen: set[str] = set()
    result: list[str] = []
    for name in known_teams:
        cleaned = name.strip()
        key = normalize_team_label(cleaned)
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def match_team_choice(label: str, known_teams: Sequence[str]) -> str | None:
    """Resolve a typed team name to one of the known full names."""

    choices = [(name, name) for name in team_choice_labels(known_teams)]
    return best_label_match(label, choices)

__all__ = [
    "best_label_match",
    "match_team_choice",
    "normalize_team_label",
    "resolve_root_team",
    "team_choice_labels",
    "team_labels",
]
