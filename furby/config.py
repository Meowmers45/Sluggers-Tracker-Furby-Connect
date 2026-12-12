"""Configuration loading and validation for the Furby integration."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from furby.actions import Personality
from furby.protocol import DEFAULT_DLC_FILENAME

DEFAULT_CONFIG_FILENAME = "furby_config.json"

# Furby keeps working through its DLC slots for a while after a connection or
# DLC query; personality actions must wait for it to settle.
MAX_DLC_SETTLE_SECONDS = 20.0

PERSONALITY_CHOICES: tuple[str, ...] = (
    "auto",
    "base",
    "dj",
    "princess",
    "ninja",
    "pirate",
    "cat",
    "popstar",
)


class FurbyConfigError(ValueError):
    """Raised when furby_config.json contains an invalid value."""


@dataclass(frozen=True, slots=True)
class FurbyConfig:
    """User-editable settings for the Furby integration."""

    enabled: bool = False
    team: str | None = None
    address: str | None = None
    personality: str = "auto"
    dlc_filename: str = DEFAULT_DLC_FILENAME
    scan_timeout_seconds: float = 8.0
    reconnect_delay_seconds: float = 5.0
    reaction_cooldown_seconds: float = 0.6
    dlc_settle_seconds: float = 10.0
    notify_connection: bool = True


def _as_bool(value: Any, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "yes", "1", "on"}:
        return True
    if isinstance(value, str) and value.strip().lower() in {"false", "no", "0", "off"}:
        return False
    raise FurbyConfigError(f"'{field}' must be true or false")


def _as_optional_text(value: Any, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise FurbyConfigError(f"'{field}' must be text or null")
    cleaned = value.strip()
    return cleaned or None


def _as_positive_float(value: Any, field: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FurbyConfigError(f"'{field}' must be a number")
    number = float(value)
    if allow_zero and number < 0:
        raise FurbyConfigError(f"'{field}' cannot be negative")
    if not allow_zero and number <= 0:
        raise FurbyConfigError(f"'{field}' must be greater than zero")
    return number


def _as_settle_seconds(value: Any) -> float:
    seconds = _as_positive_float(value, "dlc_settle_seconds", allow_zero=True)
    if seconds > MAX_DLC_SETTLE_SECONDS:
        raise FurbyConfigError(
            f"'dlc_settle_seconds' must be between 0 and {MAX_DLC_SETTLE_SECONDS:g}"
        )
    return seconds


def normalize_personality(value: Any) -> str:
    """Return a canonical personality name from a config value."""

    if isinstance(value, int) and not isinstance(value, bool):
        if 0 <= value <= 6:
            return Personality(value).name.lower()
        raise FurbyConfigError("Personality number must be between 0 and 6")
    if not isinstance(value, str):
        raise FurbyConfigError("Personality must be text or a number from 0 to 6")

    key = " ".join(value.strip().lower().replace("_", " ").split())
    key = key.removesuffix(" personality")
    aliases = {
        "default": "base",
        "dj": "dj",
        "base": "base",
        "princess": "princess",
        "ninja": "ninja",
        "pirate": "pirate",
        "cat": "cat",
        "popstar": "popstar",
        "auto": "auto",
    }
    if key not in aliases:
        choices = ", ".join(PERSONALITY_CHOICES)
        raise FurbyConfigError(f"Unknown personality '{value}'. Choose one of: {choices}")
    return aliases[key]


def resolve_personality(value: str) -> Personality | None:
    """Return the selected Personality, or None for automatic rotation."""

    key = normalize_personality(value)
    if key == "auto":
        return None
    return Personality[key.upper()]


def personality_display(value: str) -> str:
    key = normalize_personality(value)
    if key == "auto":
        return "Auto (rotate each game)"
    return Personality[key.upper()].label


def config_from_mapping(data: dict[str, Any]) -> FurbyConfig:
    """Build a validated config from parsed JSON data."""

    if not isinstance(data, dict):
        raise FurbyConfigError("Furby config must be a JSON object")

    defaults = FurbyConfig()
    personality = normalize_personality(data.get("personality", defaults.personality))
    dlc_filename = data.get("dlc_filename", defaults.dlc_filename)
    if not isinstance(dlc_filename, str) or not dlc_filename.strip():
        raise FurbyConfigError("'dlc_filename' must be a non-empty string")

    return FurbyConfig(
        enabled=_as_bool(data.get("enabled", defaults.enabled), "enabled"),
        team=_as_optional_text(data.get("team", defaults.team), "team"),
        address=_as_optional_text(data.get("address", defaults.address), "address"),
        personality=personality,
        dlc_filename=dlc_filename.strip(),
        scan_timeout_seconds=_as_positive_float(
            data.get("scan_timeout_seconds", defaults.scan_timeout_seconds),
            "scan_timeout_seconds",
        ),
        reconnect_delay_seconds=_as_positive_float(
            data.get("reconnect_delay_seconds", defaults.reconnect_delay_seconds),
            "reconnect_delay_seconds",
        ),
        reaction_cooldown_seconds=_as_positive_float(
            data.get("reaction_cooldown_seconds", defaults.reaction_cooldown_seconds),
            "reaction_cooldown_seconds",
            allow_zero=True,
        ),
        dlc_settle_seconds=_as_settle_seconds(
            data.get("dlc_settle_seconds", defaults.dlc_settle_seconds)
        ),
        notify_connection=_as_bool(
            data.get("notify_connection", defaults.notify_connection),
            "notify_connection",
        ),
    )


def load_config(path: str | Path) -> FurbyConfig:
    """Load a config file, returning defaults when it does not exist."""

    config_path = Path(path)
    if not config_path.exists():
        return FurbyConfig()
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FurbyConfigError(f"Could not read {config_path}: {exc}") from exc
    return config_from_mapping(data)


def save_config(config: FurbyConfig, path: str | Path) -> Path:
    """Write a config atomically and return its path."""

    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(config), indent=2) + "\n"
    temporary = config_path.with_name(config_path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    os.replace(temporary, config_path)
    return config_path


def with_overrides(
    config: FurbyConfig,
    *,
    team: str | None = None,
    address: str | None = None,
    personality: str | None = None,
    enabled: bool | None = None,
) -> FurbyConfig:
    """Return a copy of a config with non-None command-line overrides."""

    changes: dict[str, Any] = {}
    if team is not None:
        changes["team"] = _as_optional_text(team, "team")
    if address is not None:
        changes["address"] = _as_optional_text(address, "address")
    if personality is not None:
        changes["personality"] = normalize_personality(personality)
    if enabled is not None:
        changes["enabled"] = enabled
    return replace(config, **changes)

__all__ = [
    "DEFAULT_CONFIG_FILENAME",
    "MAX_DLC_SETTLE_SECONDS",
    "PERSONALITY_CHOICES",
    "FurbyConfig",
    "FurbyConfigError",
    "config_from_mapping",
    "load_config",
    "normalize_personality",
    "personality_display",
    "resolve_personality",
    "save_config",
    "with_overrides",
]
