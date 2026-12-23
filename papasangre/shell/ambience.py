"""The atmosphere under the menus - the port's ``playMenuAtmos``.

``-[PGEngine preloadMenuAtmos]`` (0x100036c34) takes every sound in a level's
playlist whose upper-cased name starts with ``ATMOS``; ``startMenuAtmos``
(0x100036e38) starts them silent and fades them to full over half a second.
They stop when a level loads.

The original always used the last level **loaded**.  Which level to play is the
caller's business here, because the port plays the one you are about to enter -
**REQUESTED**, see DIVERGENCES.md 4c.
"""

from __future__ import annotations

import os
import time

from ..assets.tiled import load_level
from ..audio.bank import SoundBank

ATMOS_PREFIX = 'ATMOS'            # compared upper-cased, 0x100036d9c
FADE_SECONDS = 0.5                # fmov s8, #0.5 at 0x100036ee0


class MenuAmbience:
    """A level's looping atmospheres, played without loading the level."""

    def __init__(self, engine, bundle_dir: str,
                 clock=time.perf_counter) -> None:
        self.engine = engine
        self.bundle_dir = bundle_dir
        self.clock = clock
        self.level: str | None = None
        self._sounds: dict[str, tuple] = {}      # name -> (sound, full gain)
        self._fading: dict[str, float] = {}      # name -> when it started

    def play(self, stem: str) -> None:
        """Play ``stem``'s atmosphere.  Whatever already runs carries on."""
        if stem == self.level:
            return
        self.level = stem
        try:
            wanted = self._atmospheres(stem)
        except Exception:                                        # noqa: BLE001
            wanted = {}           # a menu must open with or without it
        for name in list(self._sounds):
            if name not in wanted:
                self._sounds.pop(name)[0].stop()
                self._fading.pop(name, None)
        bank = None
        for name, gain in wanted.items():
            if name in self._sounds:
                continue          # neighbouring levels share atmospheres
            if bank is None:
                bank = SoundBank(self.engine, self.bundle_dir)
                bank.load_playlist(stem)
            try:
                sound = bank.sound(name)
                if sound is None:
                    continue
                sound.spatialized = False
                sound.looping = True
                sound.gain = 0.0
                sound.play()
            except Exception:                                    # noqa: BLE001
                continue
            self._sounds[name] = (sound, gain)
            self._fading[name] = self.clock()

    def update(self) -> None:
        """Move the fade along.  Called once a frame by whatever menu is up."""
        now = self.clock()
        for name, since in list(self._fading.items()):
            sound, gain = self._sounds[name]
            done = min(1.0, (now - since) / FADE_SECONDS)
            sound.gain = gain * done
            if done >= 1.0:
                del self._fading[name]

    def stop(self) -> None:
        for sound, _gain in self._sounds.values():
            sound.stop()
        self._sounds.clear()
        self._fading.clear()
        self.level = None

    def _atmospheres(self, stem: str) -> dict[str, float]:
        """The looping atmospheres the level's map places, and their gains."""
        path = os.path.join(self.bundle_dir, 'Exports', 'Papa Sangre',
                            f'{stem}.json')
        out: dict[str, float] = {}
        for obj in load_level(path, stem).objects:
            props = obj.settable
            if (obj.type != 'Sound'
                    or not obj.name.upper().startswith(ATMOS_PREFIX)
                    or str(props.get('looping', '')).upper() != 'YES'):
                continue
            for name in str(props.get('soundList', '')).split('&'):
                if name:
                    out[name] = float(props.get('gain') or 1.0)
        return out
