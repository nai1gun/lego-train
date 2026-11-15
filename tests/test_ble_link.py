"""Tests BLELink with a fake hub - no Bluetooth hardware needed."""
import asyncio
import time


import ble_link
from ble_link import BLELink


class FakeAdvertisement:
    service_uuids = [ble_link.LEGO_SERVICE_UUID]


class FakeScanner:
    @staticmethod
    async def discover(timeout, return_adv):
        return {"AA:BB": ("fake-hub", FakeAdvertisement())}


class FakeClient:
    """Remembers its event loop and fails if used from a different one."""
    instances = []

    def __init__(self, device):
        self.is_connected = False
        self.writes = []
        self.loop = None
        FakeClient.instances.append(self)

    async def connect(self):
        self.loop = asyncio.get_running_loop()
        self.is_connected = True

    async def start_notify(self, uuid, callback):
        # hub announces: motor attached on port 0
        callback(None, bytes([15, 0, 0x04, 0, 0x01, 0x2E, 0, 0, 0, 0, 0, 0, 0, 0, 0]))

    async def write_gatt_char(self, uuid, data):
        assert asyncio.get_running_loop() is self.loop, "used from the wrong loop!"
        self.writes.append(bytes(data))

    async def disconnect(self):
        self.is_connected = False


def make_link(monkeypatch):
    FakeClient.instances.clear()
    monkeypatch.setattr(ble_link, "BleakScanner", FakeScanner)
    monkeypatch.setattr(ble_link, "BleakClient", FakeClient)
    link = BLELink()
    assert link.connect() is True
    return link, FakeClient.instances[0]


def powers(client):
    return [int.from_bytes(w[-1:], "big", signed=True) for w in client.writes]


def test_sends_only_changes_and_stops_before_disconnect(monkeypatch):
    link, client = make_link(monkeypatch)
    for _ in range(50):
        link.set_power(40)          # 50 frames of the same power
    link.set_power(0)
    link.set_power(40)
    time.sleep(0.2)
    assert link.write_errors == 0
    assert powers(client) == [40, 0, 40]
    link.close()
    assert powers(client)[-1] == 0  # the very last command is STOP
    assert client.is_connected is False


def test_keepalive_resends(monkeypatch):
    monkeypatch.setattr(ble_link, "KEEPALIVE_S", 0.05)
    link, client = make_link(monkeypatch)
    link.set_power(30)
    time.sleep(0.1)
    link.set_power(30)
    time.sleep(0.1)
    assert powers(client) == [30, 30]
    link.close()


def test_lost_connection_is_reported(monkeypatch, capsys):
    link, client = make_link(monkeypatch)
    client.is_connected = False         # the hub went away (battery, distance)
    link.set_power(40)
    assert "NOT CONNECTED" in capsys.readouterr().out
    assert powers(client) == []
    link.close()
