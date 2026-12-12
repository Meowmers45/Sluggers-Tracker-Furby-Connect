from __future__ import annotations

import json
from pathlib import Path

import pytest
from furby.actions import Personality
from furby.config import (
    FurbyConfig,
    FurbyConfigError,
    config_from_mapping,
    load_config,
    normalize_personality,
    resolve_personality,
    save_config,
    with_overrides,
)


def test_default_config_is_disabled_and_safe() -> None:
    config = FurbyConfig()
    assert config.enabled is False
    assert config.personality == "auto"
    assert config.dlc_filename == "SWAPOFWA.DLC"
    assert config.dlc_settle_seconds == 10.0


def test_config_from_mapping_parses_all_fields() -> None:
    config = config_from_mapping(
        {
            "enabled": True,
            "team": "Mario Fireballs",
            "address": "AA:BB:CC:DD:EE:FF",
            "personality": "DJ",
            "dlc_filename": "SWAPOFWA.DLC",
            "scan_timeout_seconds": 4,
            "reconnect_delay_seconds": 2.5,
            "reaction_cooldown_seconds": 0,
            "dlc_settle_seconds": 15,
            "notify_connection": False,
        }
    )
    assert config.enabled is True
    assert config.team == "Mario Fireballs"
    assert config.personality == "dj"
    assert config.scan_timeout_seconds == 4.0
    assert config.reaction_cooldown_seconds == 0.0
    assert config.dlc_settle_seconds == 15.0
    assert config.notify_connection is False


def test_personality_names_and_numbers() -> None:
    assert normalize_personality("Popstar Personality") == "popstar"
    assert normalize_personality(3) == "ninja"
    assert resolve_personality("auto") is None
    assert resolve_personality("pirate") is Personality.PIRATE
    with pytest.raises(FurbyConfigError):
        normalize_personality("wizard")
    with pytest.raises(FurbyConfigError):
        normalize_personality(7)


def test_invalid_values_are_rejected() -> None:
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"enabled": "maybe"})
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"scan_timeout_seconds": 0})
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"reaction_cooldown_seconds": -1})
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"team": 123})


def test_dlc_settle_is_capped_at_twenty_seconds() -> None:
    assert config_from_mapping({"dlc_settle_seconds": 20}).dlc_settle_seconds == 20.0
    assert config_from_mapping({"dlc_settle_seconds": 0}).dlc_settle_seconds == 0.0
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"dlc_settle_seconds": 20.5})
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"dlc_settle_seconds": -1})
    with pytest.raises(FurbyConfigError):
        config_from_mapping({"dlc_settle_seconds": "soon"})


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    config = FurbyConfig(enabled=True, team="Luigi Knights", personality="cat")
    path = tmp_path / "furby_config.json"
    save_config(config, path)
    loaded = load_config(path)
    assert loaded == config
    assert json.loads(path.read_text(encoding="utf-8"))["team"] == "Luigi Knights"


def test_missing_config_returns_defaults(tmp_path: Path) -> None:
    assert load_config(tmp_path / "missing.json") == FurbyConfig()


def test_malformed_json_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(FurbyConfigError):
        load_config(path)


def test_with_overrides_can_enable_and_replace_fields() -> None:
    config = with_overrides(
        FurbyConfig(),
        team="Peach Monarchs",
        personality="base",
        enabled=True,
    )
    assert config.enabled is True
    assert config.team == "Peach Monarchs"
    assert config.personality == "base"
