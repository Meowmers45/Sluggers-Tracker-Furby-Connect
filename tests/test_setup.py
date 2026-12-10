from __future__ import annotations

import sys
from pathlib import Path

from furby.config import FurbyConfig, load_config, save_config
from furby.setup import maybe_run_setup

TEAMS = ["Mario Fireballs", "Luigi Knights"]


class Inputs:
    def __init__(self, answers: list[str]) -> None:
        self._answers = iter(answers)

    def __call__(self, _prompt: str) -> str:
        try:
            return next(self._answers)
        except StopIteration as exc:
            raise EOFError from exc


def test_interactive_setup_saves_answers(tmp_path: Path) -> None:
    path = tmp_path / "furby_config.json"
    lines: list[str] = []
    config = maybe_run_setup(
        path,
        TEAMS,
        force=True,
        input_fn=Inputs(["y", "1", "", "2"]),
        output_fn=lines.append,
    )
    assert config.enabled is True
    assert config.team == "Mario Fireballs"
    assert config.address is None
    assert config.personality == "base"
    stored = load_config(path)
    assert stored == config
    assert any("Saved Furby settings" in line for line in lines)


def test_team_can_be_chosen_by_name(tmp_path: Path) -> None:
    path = tmp_path / "furby_config.json"
    config = maybe_run_setup(
        path,
        TEAMS,
        force=True,
        input_fn=Inputs(["yes", "luigi", "", "auto"]),
        output_fn=lambda _line: None,
    )
    assert config.team == "Luigi Knights"
    assert config.personality == "auto"


def test_declining_enable_saves_disabled_config(tmp_path: Path) -> None:
    path = tmp_path / "furby_config.json"
    config = maybe_run_setup(
        path,
        TEAMS,
        force=True,
        input_fn=Inputs(["n"]),
        output_fn=lambda _line: None,
    )
    assert config.enabled is False
    assert load_config(path).enabled is False


def test_cancelled_setup_returns_disabled(tmp_path: Path) -> None:
    path = tmp_path / "furby_config.json"
    config = maybe_run_setup(
        path,
        TEAMS,
        force=True,
        input_fn=Inputs([]),
        output_fn=lambda _line: None,
    )
    assert config.enabled is False


def test_missing_config_is_silent_when_not_interactive(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    config = maybe_run_setup(tmp_path / "missing.json", TEAMS)
    assert config.enabled is False
    assert not (tmp_path / "missing.json").exists()


def test_existing_config_is_returned_without_prompting(tmp_path: Path) -> None:
    path = tmp_path / "furby_config.json"
    saved = FurbyConfig(enabled=True, team="Luigi Knights", personality="cat")
    save_config(saved, path)
    config = maybe_run_setup(path, TEAMS, input_fn=lambda _prompt: (_ for _ in ()).throw(AssertionError("prompted")))
    assert config == saved
