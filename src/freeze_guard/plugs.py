"""Switch Kasa plugs on/off over the local network with python-kasa."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from kasa import Credentials, Discover

from freeze_guard.config import Plug

log = logging.getLogger(__name__)


@dataclass
class PlugResult:
    plug: Plug
    ok: bool
    changed: bool = False
    error: str = ""


async def _set_one(plug: Plug, on: bool, credentials: Credentials | None) -> PlugResult:
    dev = None
    try:
        dev = await Discover.discover_single(plug.host, credentials=credentials)
        if dev is None:
            return PlugResult(plug, ok=False, error="no device answered at that address")
        await dev.update()

        # On a 2-outlet plug, switch each outlet individually so one that was
        # turned off by hand still gets turned back on.
        if plug.outlets:
            targets = [dev.children[i] for i in plug.outlets]
        elif dev.children:
            targets = list(dev.children)
        else:
            targets = [dev]

        changed = False
        for t in targets:
            if t.is_on != on:
                await (t.turn_on() if on else t.turn_off())
                changed = True
        return PlugResult(plug, ok=True, changed=changed)
    except Exception as e:  # auth failures, timeouts, bad outlet index...
        return PlugResult(plug, ok=False, error=f"{type(e).__name__}: {e}")
    finally:
        if dev is not None:
            try:
                await dev.disconnect()
            except Exception:
                pass


async def _set_all(plugs, on, credentials) -> list[PlugResult]:
    return await asyncio.gather(*(_set_one(p, on, credentials) for p in plugs))


def set_plugs(plugs: tuple[Plug, ...], on: bool, username: str, password: str) -> list[PlugResult]:
    credentials = Credentials(username, password) if username and password else None
    return asyncio.run(_set_all(plugs, on, credentials))
