"""Minimal asynchronous Furby Connect BLE client.

This is a focused subset of PyFluff's FurbyConnect class (MIT, Copyright (c)
Martin Woodward).  It connects, keeps the link alive, sends action packets and
queries the DLC slots.  The heavyweight PyFluff CLI/API server is intentionally
not vendored; the stat tracker only needs these operations.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from furby.actions import Action
from furby.protocol import (
    DEFAULT_DLC_FILENAME,
    FURBY_NAME_FILTER,
    IDLE_INTERVAL_SECONDS,
    DlcScanResult,
    DlcSlotInfo,
    FurbyCharacteristic,
    build_action_command,
    build_slot_allocation_command,
    build_slot_info_command,
    dlc_name_matches,
    parse_slot_allocation,
    parse_slot_info,
    with_active_flag,
)

log = logging.getLogger("furby.ble")


class FurbyError(RuntimeError):
    """Base class for Furby connection errors."""


class FurbyUnavailableError(FurbyError):
    """Raised when the Bluetooth library is not installed."""


class FurbyConnectionError(FurbyError):
    """Raised when a Furby cannot be found or connected to."""


class FurbyTimeoutError(FurbyError):
    """Raised when a Furby does not answer a request in time."""


def _load_bleak() -> tuple[Callable[..., Any], Callable[..., Any]]:
    """Import bleak lazily so the tracker still runs without it installed."""

    try:
        from bleak import BleakClient, BleakScanner
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise FurbyUnavailableError(
            "Furby support needs the 'bleak' package. Run: pip install -r requirements.txt"
        ) from exc
    return BleakClient, BleakScanner


class FurbyBleClient:
    """One BLE connection to a Furby Connect."""

    def __init__(
        self,
        address: str | None = None,
        scan_timeout: float = 8.0,
        dlc_filename: str = DEFAULT_DLC_FILENAME,
    ) -> None:
        self._address = (address or "").strip() or None
        self._scan_timeout = max(1.0, float(scan_timeout))
        self._dlc_filename = dlc_filename
        self._client: Any | None = None
        self._gp_packets: asyncio.Queue[bytes] = asyncio.Queue()
        self._keepalive_task: asyncio.Task[None] | None = None
        self._connected = False

    @property
    def address(self) -> str | None:
        return self._address

    @property
    def connected(self) -> bool:
        if not self._connected or self._client is None:
            return False
        try:
            return bool(self._client.is_connected)
        except Exception:
            return False

    async def connect(self) -> None:
        """Find (if needed) and connect to a Furby, then subscribe to notifications."""

        if self.connected:
            return

        BleakClient, BleakScanner = _load_bleak()
        address = self._address

        if address is None:
            log.info("Scanning for a Furby Connect for %.0f seconds...", self._scan_timeout)
            try:
                devices = await BleakScanner.discover(timeout=self._scan_timeout)
            except Exception as exc:
                raise FurbyConnectionError(f"Bluetooth scan failed: {exc}") from exc

            furbies = [
                device
                for device in devices
                if getattr(device, "name", None)
                and FURBY_NAME_FILTER in device.name.lower()
            ]
            if not furbies:
                raise FurbyConnectionError(
                    "No Furby Connect found. Make sure it is awake, in range, and not "
                    "connected to another device."
                )
            if len(furbies) > 1:
                names = ", ".join(
                    f"{getattr(device, 'name', '?')} ({getattr(device, 'address', '?')})"
                    for device in furbies
                )
                log.info("Multiple Furbies found; using the first one: %s", names)
            address = furbies[0].address
            self._address = address
            log.info("Selected Furby %s (%s)", furbies[0].name, address)

        try:
            client = BleakClient(address, timeout=10.0)
            await client.connect()
        except Exception as exc:
            raise FurbyConnectionError(
                f"Could not connect to Furby {address}: {exc}"
            ) from exc

        self._client = client
        self._connected = True
        try:
            await client.start_notify(
                FurbyCharacteristic.GENERALPLUS_LISTEN, self._on_gp_notification
            )
        except Exception as exc:
            await self.disconnect()
            raise FurbyConnectionError(
                f"Connected to Furby {address}, but could not subscribe to its "
                f"GeneralPlus channel: {exc}"
            ) from exc

        self._keepalive_task = asyncio.create_task(self._keepalive_loop())
        log.info("Furby connected at %s", address)

    async def disconnect(self) -> None:
        self._connected = False
        if self._keepalive_task is not None:
            self._keepalive_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._keepalive_task
            self._keepalive_task = None
        client = self._client
        self._client = None
        if client is not None:
            with suppress(Exception):
                if client.is_connected:
                    await client.disconnect()

    def _on_gp_notification(self, _sender: Any, data: bytearray | bytes) -> None:
        self._gp_packets.put_nowait(bytes(data))

    async def _keepalive_loop(self) -> None:
        try:
            while self.connected:
                await asyncio.sleep(IDLE_INTERVAL_SECONDS)
                if self.connected:
                    with suppress(Exception):
                        await self._write_gp(b"\x00")
        except asyncio.CancelledError:
            raise

    async def _write_gp(self, data: bytes) -> None:
        client = self._client
        if client is None or not self.connected:
            raise FurbyConnectionError("Furby is not connected")
        await client.write_gatt_char(
            FurbyCharacteristic.GENERALPLUS_WRITE, data, response=False
        )

    async def trigger_action(self, action: Action) -> None:
        """Send one action packet."""

        await self._write_gp(build_action_command(action))
        log.debug("Furby action %s %s", action.code, action.label)

    async def _wait_for_packet(
        self,
        predicate: Callable[[bytes], bool],
        timeout: float,
    ) -> bytes:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise FurbyTimeoutError("Timed out waiting for a Furby response")
            try:
                packet = await asyncio.wait_for(self._gp_packets.get(), remaining)
            except TimeoutError as exc:
                raise FurbyTimeoutError(
                    "Timed out waiting for a Furby response"
                ) from exc
            if predicate(packet):
                return packet

    async def scan_dlc_slots(self) -> DlcScanResult:
        """Query every filled DLC slot and look for the configured filename."""

        if not self.connected:
            raise FurbyConnectionError("Furby is not connected")

        await self._write_gp(build_slot_allocation_command())
        try:
            allocation_packet = await self._wait_for_packet(
                lambda packet: bool(packet) and packet[0] == 0x72,
                timeout=5.0,
            )
            allocation = parse_slot_allocation(allocation_packet)
        except Exception as exc:
            return DlcScanResult(
                target=self._dlc_filename,
                slots=(),
                error=f"DLC slot allocation query failed: {exc}",
            )

        log.info("DLC slots filled: %s", sorted(allocation.filled) or "none")
        slots: list[DlcSlotInfo] = []
        errors: list[str] = []

        for slot in sorted(allocation.filled):
            await self._write_gp(build_slot_info_command(slot))
            try:
                packet = await self._wait_for_packet(
                    lambda candidate, slot=slot: (
                        len(candidate) >= 2
                        and candidate[0] == 0x73
                        and candidate[1] == slot
                    ),
                    timeout=3.0,
                )
                info = with_active_flag(parse_slot_info(packet), allocation.active)
                slots.append(info)
                log.info(
                    "DLC slot %s: %s (%s bytes, %s)",
                    slot,
                    info.name or "<unnamed>",
                    info.size,
                    "active" if info.active else "inactive",
                )
            except Exception as exc:
                errors.append(f"slot {slot}: {exc}")
                log.warning("Could not read DLC slot %s: %s", slot, exc)

        matched = next(
            (
                slot
                for slot in slots
                if dlc_name_matches(slot.name, self._dlc_filename)
            ),
            None,
        )
        result = DlcScanResult(
            target=self._dlc_filename,
            slots=tuple(slots),
            matched_slot=matched,
            error="; ".join(errors) if errors else None,
        )
        if result.found:
            log.info(
                "%s is in DLC slot %s%s",
                self._dlc_filename,
                matched.slot,
                "" if matched.active else " (not active)",
            )
        else:
            log.info("%s was not found in any DLC slot", self._dlc_filename)
        return result


__all__ = [
    "FurbyBleClient",
    "FurbyConnectionError",
    "FurbyError",
    "FurbyTimeoutError",
    "FurbyUnavailableError",
]
