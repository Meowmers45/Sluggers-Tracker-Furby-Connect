from __future__ import annotations

import importlib
import sys
import types


def _install_fake_dolphin() -> None:
    if "dolphin_memory_engine" in sys.modules:
        return
    fake = types.ModuleType("dolphin_memory_engine")
    fake.read_bytes = lambda address, size: b"\x00" * size
    fake.write_bytes = lambda address, value: None
    fake.is_hooked = lambda: False
    fake.hook = lambda: None
    sys.modules["dolphin_memory_engine"] = fake


def load_tracker():
    _install_fake_dolphin()
    return importlib.import_module("stat_tracker")


def test_tracker_imports_with_furby_helpers() -> None:
    tracker = load_tracker()
    assert callable(tracker._furby_event)
    assert callable(tracker._furby_match_start)
    assert callable(tracker._furby_match_end)
    assert tracker.furby_reactor is None


def test_default_cli_has_furby_options() -> None:
    tracker = load_tracker()
    args = tracker._parse_args([])
    assert args.furby_config.endswith("furby_config.json")
    assert args.no_furby is False
    assert args.furby_setup is False


def test_no_furby_override_disables_config() -> None:
    tracker = load_tracker()
    args = tracker._parse_args(["--no-furby", "--furby-config", "/tmp/does-not-exist-furby.json"])
    config = tracker._configure_furby(args)
    assert config.enabled is False


def test_team_cli_override_enables_furby() -> None:
    tracker = load_tracker()
    args = tracker._parse_args(
        [
            "--furby-team",
            "Mario Fireballs",
            "--furby-config",
            "/tmp/does-not-exist-furby.json",
            "--furby-personality",
            "ninja",
        ]
    )
    config = tracker._configure_furby(args)
    assert config.enabled is True
    assert config.team == "Mario Fireballs"
    assert config.personality == "ninja"


def test_known_teams_are_loaded_from_branding() -> None:
    tracker = load_tracker()
    labels = tracker._known_team_labels()
    assert "Mario Fireballs" in labels
    assert "Fireballs" in labels
