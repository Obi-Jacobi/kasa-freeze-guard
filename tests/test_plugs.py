"""Plug control with fake devices standing in for real Kasa hardware."""

import pytest

from freeze_guard import plugs
from freeze_guard.config import Plug


class FakeOutlet:
    def __init__(self, on=False):
        self.is_on = on

    async def turn_on(self):
        self.is_on = True

    async def turn_off(self):
        self.is_on = False


class FakeDevice(FakeOutlet):
    def __init__(self, children=()):
        super().__init__()
        self.children = list(children)
        self.disconnected = False

    async def update(self):
        pass

    async def disconnect(self):
        self.disconnected = True


@pytest.fixture
def fake_network(monkeypatch):
    devices = {}

    async def discover_single(host, credentials=None):
        if host not in devices:
            raise TimeoutError("no answer")
        return devices[host]

    monkeypatch.setattr(plugs.Discover, "discover_single", discover_single)
    return devices


def test_two_outlet_plug_turns_on_every_outlet(fake_network):
    # One outlet was already on, one was off — both should end up on.
    dev = FakeDevice(children=[FakeOutlet(on=True), FakeOutlet(on=False)])
    fake_network["10.0.0.5"] = dev
    [result] = plugs.set_plugs((Plug("front", "10.0.0.5"),), True, "", "")
    assert result.ok and result.changed
    assert all(c.is_on for c in dev.children)
    assert dev.disconnected


def test_only_listed_outlets(fake_network):
    dev = FakeDevice(children=[FakeOutlet(), FakeOutlet()])
    fake_network["10.0.0.5"] = dev
    plugs.set_plugs((Plug("front", "10.0.0.5", outlets=(1,)),), True, "", "")
    assert [c.is_on for c in dev.children] == [False, True]


def test_already_in_state_reports_unchanged(fake_network):
    fake_network["10.0.0.6"] = FakeDevice()
    [result] = plugs.set_plugs((Plug("back", "10.0.0.6"),), False, "", "")
    assert result.ok and not result.changed


def test_unreachable_plug_is_reported_not_raised(fake_network):
    fake_network["10.0.0.5"] = FakeDevice()
    results = plugs.set_plugs((Plug("front", "10.0.0.5"), Plug("gone", "10.0.0.99")), True, "", "")
    assert results[0].ok
    assert not results[1].ok and "TimeoutError" in results[1].error
