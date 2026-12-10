"""Threaded bridge between the synchronous stat tracker and asyncio BLE."""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Protocol

from furby.actions import Action
from furby.ble import FurbyBleClient, FurbyUnavailableError
from furby.config import FurbyConfig
from furby.protocol import DlcScanResult

log = logging.getLogger("furby.bridge")


class _Client(Protocol):
    address: str | None

    @property
    def connected(self) -> bool: ...

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...

    async def trigger_action(self, action: Action) -> None: ...

    async def scan_dlc_slots(self) -> DlcScanResult: ...


class FurbyBridge:
    """Own a BLE connection on a daemon thread.

    The stat tracker loop must never wait for Bluetooth.  This class keeps the
    connection, DLC scan and action queue on their own asyncio loop.
    """

    def __init__(
        self,
        config: FurbyConfig,
        *,
        on_ready: Callable[[DlcScanResult], None] | None = None,
        client_factory: Callable[..., _Client] = FurbyBleClient,
    ) -> None:
        self._config = config
        self._on_ready = on_ready
        self._client_factory = client_factory
        self._outbox: queue.Queue[Action] = queue.Queue(maxsize=128)
        self._lock = threading.Lock()
        self._connected = False
        self._dlc_scan: DlcScanResult | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    @property
    def dlc_scan(self) -> DlcScanResult | None:
        with self._lock:
            return self._dlc_scan

    @property
    def dlc_found(self) -> bool:
        with self._lock:
            return bool(self._dlc_scan and self._dlc_scan.found)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="furby-ble",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
            if thread.is_alive():
                log.debug("Furby BLE thread is still winding down")
        self._thread = None

    def send_action(self, action: Action) -> bool:
        """Queue an action without blocking the game loop."""

        with self._lock:
            connected = self._connected
            dlc_found = bool(self._dlc_scan and self._dlc_scan.found)
        if not connected:
            return False
        if action.input == 73 and not dlc_found:
            log.debug("Refusing personality action without SWAPOFWA.DLC")
            return False

        try:
            self._outbox.put_nowait(action)
        except queue.Full:
            # Drop the oldest reaction rather than delaying the game.
            try:
                self._outbox.get_nowait()
            except queue.Empty:
                pass
            try:
                self._outbox.put_nowait(action)
            except queue.Full:
                return False
        return True

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except FurbyUnavailableError as exc:
            log.error("%s", exc)
        except Exception:
            log.exception("Furby BLE thread stopped unexpectedly")

    async def _main(self) -> None:
        first_attempt = True
        while not self._stop.is_set():
            client = self._make_client()
            try:
                await client.connect()
            except FurbyUnavailableError:
                raise
            except Exception as exc:
                if first_attempt:
                    log.warning("Furby connection failed: %s", exc)
                    log.warning(
                        "Furby reactions will start automatically when a Furby is "
                        "available. Check the address in furby_config.json or wake the Furby."
                    )
                else:
                    log.debug("Furby connection retry failed: %s", exc)
                first_attempt = False
                await self._sleep_or_stop(self._config.reconnect_delay_seconds)
                continue

            first_attempt = False
            with self._lock:
                self._connected = True
                self._dlc_scan = None
            log.info("Furby Connected (%s)", client.address or "unknown address")

            try:
                scan = await client.scan_dlc_slots()
                with self._lock:
                    self._dlc_scan = scan
                if self._on_ready is not None:
                    try:
                        self._on_ready(scan)
                    except Exception:
                        log.exception("Furby readiness callback failed")
                await self._pump_actions(client)
            except FurbyUnavailableError:
                raise
            except Exception as exc:
                log.warning("Furby connection lost: %s", exc)
            finally:
                with self._lock:
                    self._connected = False
                try:
                    await client.disconnect()
                except Exception:
                    log.debug("Error while disconnecting Furby", exc_info=True)
                self._drain_outbox()

            if not self._stop.is_set():
                await self._sleep_or_stop(self._config.reconnect_delay_seconds)

    def _make_client(self) -> _Client:
        return self._client_factory(
            address=self._config.address,
            scan_timeout=self._config.scan_timeout_seconds,
            dlc_filename=self._config.dlc_filename,
        )

    async def _pump_actions(self, client: _Client) -> None:
        while not self._stop.is_set() and client.connected:
            try:
                action = self._outbox.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.2)
                continue

            if action.input == 73 and not self.dlc_found:
                continue
            try:
                await client.trigger_action(action)
                # A small gap gives Furby time to start the current response.
                await asyncio.sleep(0.15)
            except Exception as exc:
                log.warning("Could not send Furby action %s: %s", action.code, exc)
                return

    async def _sleep_or_stop(self, seconds: float) -> None:
        deadline = time.monotonic() + max(0.0, seconds)
        while not self._stop.is_set() and time.monotonic() < deadline:
            await asyncio.sleep(min(0.1, max(0.0, deadline - time.monotonic())))

    def _drain_outbox(self) -> None:
        while True:
            try:
                self._outbox.get_nowait()
            except queue.Empty:
                return


__all__ = ["FurbyBridge"]
