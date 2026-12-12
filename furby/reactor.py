"""Turn Sluggers game events into Furby reactions."""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from collections.abc import Callable

from furby.actions import (
    CONNECTED,
    PERSONALITIES,
    PERSONALITY_ACTIONS,
    PRIORITY_EVENTS,
    SAD,
    SURPRISED,
    VICTORY,
    GameEvent,
    Personality,
    event_cooldown,
    reaction_actions,
)
from furby.bridge import FurbyBridge
from furby.config import FurbyConfig, resolve_personality
from furby.protocol import DlcScanResult
from furby.teams import resolve_root_team, team_labels

log = logging.getLogger("furby.reactor")

# How long after sending a personality change a reconnection is still treated
# as possibly having lost the queued packet.
RECONNECT_REARM_SECONDS = 60.0

# Added to the disconnected timestamp so a disconnect that shares a clock tick
# with the personality send still counts as having happened afterwards.
DISCONNECT_SEQUENCE = 1e-6


class FurbyReactor:
    """Decide which Furby reaction belongs to each game event.

    All public methods are safe to call from the stat-tracker thread.  The
    readiness callback runs on the BLE thread and only takes the reactor lock
    for short, non-blocking bookkeeping.
    """

    def __init__(
        self,
        config: FurbyConfig,
        *,
        bridge: FurbyBridge | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self._clock = clock
        self._lock = threading.RLock()
        self._bridge = bridge or FurbyBridge(
            config,
            on_ready=self._on_bridge_ready,
            on_disconnected=self.on_bridge_disconnected,
        )
        self._active_match = False
        self._match_number = 0
        self._root_team: object | None = None
        self._personality = Personality.BASE
        self._personality_applied = False
        self._personality_sent_at = float("-inf")
        self._disconnected_at = float("-inf")
        self._last_event_at: dict[GameEvent, float] = {}
        self._last_any_at = 0.0
        self._personality_min_at = 0.0
        self._reaction_counts: Counter[tuple[GameEvent, bool]] = Counter()
        self._missing_dlc_logged: set[int] = set()

    @property
    def bridge(self) -> FurbyBridge:
        return self._bridge

    def start(self) -> None:
        if not self.config.enabled:
            log.info("Furby reactions are disabled in the configuration.")
            return
        log.info(
            "Starting Furby integration (rooting for %s, personality: %s).",
            self.config.team or "<not set>",
            self.config.personality,
        )
        self._bridge.start()

    def close(self) -> None:
        with self._lock:
            self._active_match = False
        # Do not hold up process exit if Bluetooth is mid-scan; the thread is a
        # daemon and will be torn down by the interpreter if it outlives this.
        self._bridge.stop(timeout=1.0)

    def on_match_start(self, team1: object, team2: object) -> None:
        """Resolve the rooting team and arm personality changes for a new game."""

        if not self.config.enabled:
            return

        with self._lock:
            self._active_match = True
            self._match_number += 1
            self._root_team = resolve_root_team(self.config.team, team1, team2)
            self._personality = self._choose_personality()
            self._personality_applied = False
            self._last_event_at.clear()
            self._last_any_at = 0.0
            self._reaction_counts.clear()

            root = self._root_team
            if root is None:
                available = ", ".join(
                    label for team in (team1, team2) for label in team_labels(team)
                )
                log.error(
                    "Could not match the configured Furby team %r to this game (%s). "
                    "Furby reactions will stay off for this game.",
                    self.config.team,
                    available,
                )
            else:
                log.info(
                    "Furby is rooting for %s (%s); personality: %s.",
                    getattr(root, "name", root),
                    getattr(root, "short_name", "?"),
                    self._personality.label,
                )

        self._apply_personality()

    def on_match_end(self, winner: object | None) -> None:
        """Send one final reaction for a win, loss or tie."""

        if not self.config.enabled:
            return

        with self._lock:
            if not self._active_match:
                return
            self._active_match = False
            root = self._root_team
            if root is None:
                return
            if winner is None:
                action = SURPRISED
                result = "tie"
            elif winner is root:
                action = VICTORY
                result = "win"
            else:
                action = SAD
                result = "loss"

            if self._bridge.connected and self._bridge.send_action(action):
                log.info(
                    "Furby final reaction (%s): %s %s",
                    result,
                    action.label,
                    action.code,
                )

    def on_event(self, event: GameEvent, team: object | None) -> None:
        """Queue a reaction for a game event, subject to cooldowns."""

        if not self.config.enabled or team is None:
            return

        with self._lock:
            if not self._active_match or self._root_team is None:
                return
            favored = team is self._root_team
            now = self._clock()
            if (
                event not in PRIORITY_EVENTS
                and now - self._last_any_at < self.config.reaction_cooldown_seconds
            ):
                return
            last = self._last_event_at.get(event, float("-inf"))
            if now - last < event_cooldown(event):
                return
            if not self._bridge.connected:
                log.debug("Furby is not connected; skipping reaction for %s", event.label)
                return

            actions = reaction_actions(event, favored)
            if not actions:
                return
            reaction_key = (event, favored)
            action = actions[self._reaction_counts[reaction_key] % len(actions)]
            if not self._bridge.send_action(action):
                return

            self._reaction_counts[reaction_key] += 1
            self._last_event_at[event] = now
            self._last_any_at = now
            side = "for" if favored else "against"
            log.info(
                "Furby reaction: %s %s -> %s %s",
                event.label,
                side,
                action.label,
                action.code,
            )

    def on_bridge_disconnected(self) -> None:
        """Remember when the link dropped (called by the BLE thread)."""

        with self._lock:
            self._disconnected_at = self._clock() + DISCONNECT_SEQUENCE

    def _sync_personality_after_reconnect(self) -> None:
        """Re-arm the personality change if the link dropped right after it was sent.

        The queue is dropped when a connection ends, so a personality action
        that was queued but not yet transmitted would be lost silently.
        """

        if (
            self._personality_applied
            and self._bridge.ready
            and self._disconnected_at > self._personality_sent_at
            and self._clock() - self._personality_sent_at < RECONNECT_REARM_SECONDS
        ):
            log.info(
                "Furby link reconnected before it could change personality; "
                "will retry once it has settled."
            )
            self._personality_applied = False

    def _personality_pending(self) -> bool:
        """True while this game still needs its personality change."""

        return self._active_match and not self._personality_applied

    def _choose_personality(self) -> Personality:
        """Use the configured personality, or rotate on automatic."""

        try:
            selected = resolve_personality(self.config.personality)
        except ValueError:
            selected = None
        if selected is not None:
            return selected
        return PERSONALITIES[(self._match_number - 1) % len(PERSONALITIES)]

    def _on_bridge_ready(self, scan: DlcScanResult, *, settled: bool = False) -> None:
        """Called by the BLE thread after a connection and DLC scan.

        The BLE thread first reports the scan taken right after connecting,
        while Furby is usually still working through its DLC files, and then
        scans again once the settle window has passed (settled=True).
        Only the settled report allows the personality action to go out.
        """

        if self.config.notify_connection:
            self._bridge.send_action(CONNECTED)

        with self._lock:
            self._sync_personality_after_reconnect()
            if settled:
                self._personality_min_at = 0.0
            elif self._personality_pending():
                # Only arm the window while one is still pending; the
                # post-settle rescan must not push it forward again.
                self._personality_min_at = (
                    self._clock() + self.config.dlc_settle_seconds
                )

            match_number = self._match_number
            if scan.found:
                slot = scan.matched_slot
                log.info(
                    "SWAPOFWA.DLC detected in Furby slot %s%s.",
                    getattr(slot, "slot", "?"),
                    "" if getattr(slot, "active", False) else " (not active)",
                )
            elif self._active_match and match_number not in self._missing_dlc_logged:
                self._missing_dlc_logged.add(match_number)
                log.warning(
                    "SWAPOFWA.DLC is not installed in any Furby DLC slot. "
                    "Personality changes are unavailable until it is installed."
                )

        self._apply_personality()

    def _apply_personality(self) -> None:
        """Send the personality action once per game, if the DLC is present."""

        with self._lock:
            if not self._active_match or self._personality_applied:
                return
            scan = self._bridge.dlc_scan
            if scan is None:
                # The BLE thread has not finished its first DLC scan yet.  The
                # readiness callback will call this method again when it has.
                return
            if not scan.found:
                if self._match_number not in self._missing_dlc_logged:
                    self._missing_dlc_logged.add(self._match_number)
                    log.warning(
                        "SWAPOFWA.DLC is not installed in any Furby DLC slot. "
                        "Personality changes are unavailable until it is installed."
                    )
                return
            if not self._bridge.connected:
                return
            now = self._clock()
            if now < self._personality_min_at:
                # The BLE thread waits out the same window and then calls
                # this method again, using the latest DLC scan.
                return

            slot = scan.matched_slot
            if slot is not None and not slot.active:
                log.warning(
                    "SWAPOFWA.DLC is in slot %s but is not active; activate it in "
                    "the Furby app if the personality change does not take effect.",
                    slot.slot,
                )

            action = PERSONALITY_ACTIONS[self._personality]
            # Change personality before reacting, so the reaction is played in
            # the new personality's voice.
            if self._bridge.send_action(action, front=True):
                self._personality_applied = True
                self._personality_sent_at = self._clock()
                log.info(
                    "Changing Furby personality to %s with %s.",
                    self._personality.label,
                    action.code,
                )


__all__ = ["FurbyReactor"]
