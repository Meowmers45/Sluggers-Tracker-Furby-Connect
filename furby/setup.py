"""Interactive first-run setup for the Furby integration."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from furby.config import (
    PERSONALITY_CHOICES,
    FurbyConfig,
    FurbyConfigError,
    load_config,
    normalize_personality,
    personality_display,
    save_config,
)
from furby.teams import match_team_choice, team_choice_labels


class _SetupCancelled(Exception):
    """Internal signal for Ctrl-C or end-of-input during setup."""


def maybe_run_setup(
    config_path: str | Path,
    known_teams: Sequence[str],
    *,
    force: bool = False,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> FurbyConfig:
    """Load config, or run the interactive setup on first use.

    A missing config only prompts when stdin is an interactive terminal.  This
    keeps automated runs and CI from blocking on input.
    """

    path = Path(config_path)
    existing: FurbyConfig | None = None
    if path.exists():
        try:
            existing = load_config(path)
        except FurbyConfigError as exc:
            output_fn(f"Furby config error: {exc}")
            if not force:
                output_fn("Run with --furby-setup to fix it. Furby reactions are off for now.")
                return FurbyConfig()
            existing = None

    if existing is not None and not force:
        return existing
    if not force and not sys.stdin.isatty():
        return existing or FurbyConfig()

    output_fn("")
    output_fn("=" * 64)
    output_fn(" Furby Connect integration")
    output_fn("=" * 64)

    try:
        return _run_setup(
            path,
            existing,
            known_teams=known_teams,
            input_fn=input_fn,
            output_fn=output_fn,
        )
    except (EOFError, KeyboardInterrupt, _SetupCancelled):
        output_fn("")
        output_fn("Furby setup cancelled; Furby reactions will stay off.")
        return replace(existing, enabled=False) if existing else FurbyConfig()


def _run_setup(
    path: Path,
    existing: FurbyConfig | None,
    *,
    known_teams: Sequence[str],
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> FurbyConfig:
    current = existing or FurbyConfig()
    if existing is not None:
        output_fn(f"Current settings: team={current.team!r}, personality={current.personality!r}")

    default_enabled = current.enabled or existing is None
    enable_prompt = (
        "Enable Furby Connect reactions? (Y/n): "
        if default_enabled
        else "Enable Furby Connect reactions? (y/N): "
    )
    if not _ask_yes_no(
        enable_prompt,
        default=default_enabled,
        input_fn=input_fn,
    ):
        disabled = replace(current, enabled=False)
        _save(disabled, path, output_fn)
        return disabled

    team = _choose_team(current.team, known_teams, input_fn=input_fn, output_fn=output_fn)
    if known_teams and team is None:
        raise _SetupCancelled()

    address = _ask_text(
        "Furby Bluetooth address (leave blank to scan): ",
        default=current.address or "",
        input_fn=input_fn,
    )
    if not address:
        address = None

    personality = _choose_personality(current.personality, input_fn=input_fn, output_fn=output_fn)

    config = replace(
        current,
        enabled=True,
        team=team,
        address=address,
        personality=personality,
    )
    _save(config, path, output_fn)
    output_fn("")
    output_fn(f"Furby will root for: {config.team}")
    output_fn(f"Personality: {personality_display(config.personality)}")
    output_fn(f"Bluetooth address: {config.address or 'scan automatically'}")
    return config


def _save(config: FurbyConfig, path: Path, output_fn: Callable[[str], None]) -> None:
    try:
        save_config(config, path)
        output_fn(f"Saved Furby settings to {path}.")
    except OSError as exc:
        output_fn(f"Could not save Furby settings to {path}: {exc}")


def _ask_text(
    prompt: str,
    *,
    default: str,
    input_fn: Callable[[str], str],
) -> str:
    suffix = f" [{default}]" if default else ""
    answer = input_fn(f"{prompt}{suffix}: ").strip()
    return answer or default


def _ask_yes_no(
    prompt: str,
    *,
    default: bool,
    input_fn: Callable[[str], str],
) -> bool:
    answer = input_fn(prompt).strip().lower()
    if not answer:
        return default
    return answer in {"y", "yes"}


def _choose_team(
    current: str | None,
    known_teams: Sequence[str],
    *,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> str | None:
    choices = team_choice_labels(known_teams)
    if not choices:
        answer = _ask_text(
            "Team name for your Furby to root for: ",
            default=current or "",
            input_fn=input_fn,
        )
        return answer or None

    default = current if current in choices else None
    if default is None and current:
        default = match_team_choice(current, choices)

    output_fn("")
    output_fn("Available teams:")
    for index, name in enumerate(choices, start=1):
        output_fn(f"  {index:2d}. {name}")
    output_fn("")

    for _ in range(3):
        prompt = "Choose your Furby's team (number or name)"
        if default:
            prompt += f" [{default}]"
        answer = input_fn(prompt + ": ").strip()
        if not answer and default:
            return default
        if answer.isdigit():
            index = int(answer)
            if 1 <= index <= len(choices):
                return choices[index - 1]
        else:
            matched = match_team_choice(answer, choices)
            if matched:
                return matched
        output_fn("I didn't recognize that team. Try the number from the list.")

    return default


def _choose_personality(
    current: str,
    *,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> str:
    output_fn("")
    output_fn("Personality (requires SWAPOFWA.DLC):")
    for index, name in enumerate(PERSONALITY_CHOICES, start=1):
        output_fn(f"  {index}. {personality_display(name)}")

    default = normalize_personality(current)
    for _ in range(3):
        answer = input_fn(f"Choose a personality [{default}]: ").strip()
        if not answer:
            return default
        if answer.isdigit():
            index = int(answer)
            if 1 <= index <= len(PERSONALITY_CHOICES):
                return PERSONALITY_CHOICES[index - 1]
        try:
            return normalize_personality(answer)
        except FurbyConfigError:
            output_fn("Unknown personality. Try a number from the list or a name.")
    return default


__all__ = ["maybe_run_setup"]
