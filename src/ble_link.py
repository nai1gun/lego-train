"""Bluetooth link to the LEGO hub, usable from a normal (non-async) loop.

Why this file exists
--------------------
Bleak (the Bluetooth library) is async, and a Bleak connection only works
inside the asyncio event loop where it was created. So we start ONE event
loop in ONE background thread and keep it alive for the whole run.
Scan, connect, every motor command and the disconnect all run in that loop.
"""

import asyncio
import threading
import time

from bleak import BleakClient, BleakScanner

from bluetooth_controller import (
    IO_EVENT_ATTACHED,
    IO_EVENT_ATTACHED_VIRTUAL,
    LEGO_CHARACTERISTIC_UUID,
    LEGO_SERVICE_UUID,
    MSG_TYPE_HUB_ATTACHED_IO,
    build_motor_power_command,
)

SCAN_TIMEOUT_S = 8        # how long to look for the hub
PORT_WAIT_S = 3           # how long to wait for the hub to announce the motor
KEEPALIVE_S = 1.0         # re-send an unchanged power this often
MAX_POWER = 100


class BLELink:
    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, daemon=True, name="ble-loop"
        )
        self._client = None
        self._motor_port = None
        self._last_power = None
        self._last_send_time = 0.0
        self._last_warning_time = 0.0
        self.write_errors = 0

    # ---- helpers -------------------------------------------------------

    def _run(self, coroutine, timeout_s: float):
        """Run a coroutine in the Bluetooth loop and wait for its result."""
        future = asyncio.run_coroutine_threadsafe(coroutine, self._loop)
        return future.result(timeout=timeout_s)

    def _on_notification(self, _sender, data) -> None:
        # data: [length, hub_id, message_type, port_id, event, ...]
        if len(data) >= 5 and data[2] == MSG_TYPE_HUB_ATTACHED_IO:
            port_id, event = data[3], data[4]
            if event in (IO_EVENT_ATTACHED, IO_EVENT_ATTACHED_VIRTUAL) and port_id <= 1:
                self._motor_port = port_id

    # ---- connect -------------------------------------------------------

    def connect(self) -> bool:
        """Find the hub, connect, find the motor port. True when ready to drive."""
        if not self._thread.is_alive():
            self._thread.start()
        try:
            return self._run(self._connect(), SCAN_TIMEOUT_S + PORT_WAIT_S + 20)
        except Exception as error:
            print(f"[BLE] Connect failed: {error!r}")
            return False

    async def _connect(self) -> bool:
        print("[BLE] Scanning for the LEGO hub (is its light blinking?) ...")
        found = await BleakScanner.discover(timeout=SCAN_TIMEOUT_S, return_adv=True)
        hub = None
        for device, advertisement in found.values():
            if LEGO_SERVICE_UUID in advertisement.service_uuids:
                hub = device
                break
        if hub is None:
            print("[BLE] No LEGO hub found.")
            return False

        self._client = BleakClient(hub)
        await self._client.connect()
        await self._client.start_notify(LEGO_CHARACTERISTIC_UUID, self._on_notification)

        waited_s = 0.0
        while self._motor_port is None and waited_s < PORT_WAIT_S:
            await asyncio.sleep(0.1)
            waited_s += 0.1
        if self._motor_port is None:
            print("[BLE] Connected, but no motor found on port A or B.")
            return False
        print(f"[BLE] Ready. Motor on port {self._motor_port}.")
        return True

    @property
    def is_ready(self) -> bool:
        return (
            self._client is not None
            and self._client.is_connected
            and self._motor_port is not None
        )

    # ---- drive ---------------------------------------------------------

    def set_power(self, power: int) -> None:
        """Ask for a motor power (-100..100). Safe to call on every frame:
        it only talks to the hub when the value changes (plus a keepalive)."""
        power = max(-MAX_POWER, min(MAX_POWER, int(power)))
        now = time.monotonic()
        unchanged = power == self._last_power
        if unchanged and now - self._last_send_time < KEEPALIVE_S:
            return
        if not self.is_ready:
            if now - self._last_warning_time > 1.0:
                print("[BLE] NOT CONNECTED - the motor is not being controlled!")
                self._last_warning_time = now
            return
        self._last_power = power
        self._last_send_time = now
        if not unchanged:
            print(f"[BLE] power -> {power}%")
        asyncio.run_coroutine_threadsafe(self._write(power), self._loop)

    async def _write(self, power: int) -> None:
        try:
            command = build_motor_power_command(self._motor_port, power)
            await self._client.write_gatt_char(LEGO_CHARACTERISTIC_UUID, command)
        except Exception as error:
            self.write_errors += 1
            self._last_power = None          # force a re-send next frame
            print(f"[BLE] WRITE FAILED ({self.write_errors}): {error!r}")

    # ---- shutdown ------------------------------------------------------

    def close(self) -> None:
        """Stop the motor FIRST, then disconnect, then stop the loop."""
        if self._thread.is_alive():
            try:
                self._run(self._shutdown(), 5)
            except Exception as error:
                print(f"[BLE] Shutdown problem: {error!r}")
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=2)

    async def _shutdown(self) -> None:
        if self._client is not None and self._client.is_connected:
            if self._motor_port is not None:
                stop = build_motor_power_command(self._motor_port, 0)
                await self._client.write_gatt_char(LEGO_CHARACTERISTIC_UUID, stop)
            await self._client.disconnect()
            print("[BLE] Motor stopped, disconnected.")
