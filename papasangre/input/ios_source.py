"""Touch, menus and controllers on iOS, as the same actions the keyboard gives.

The app (``ios/``) owns the screen and queues what happens on it; this turns
that queue into what :class:`PygameInput` would have returned, so the game loop
does not know which platform it is on.

Unlike the keyboard, the play controls here are **recovered**, not invented:

* A foot is a button and lands on **release** (``footButtonReleased:``).  The
  desktop builds moved it to key-down; under a thumb the original is right.
* Turning is ``-[PGEStepsAndSwipeViewController swipeDetected]``: a one-finger
  pan, each frame worth ``-(dx / (width / 90)) * pi / 180`` radians, so a drag
  across the whole screen is a quarter turn (90.0 at 0x100141c48, -pi and 180.0
  after it).  It is a distance, not a rate.
* A double tap skips narration and a triple tap pauses
  (``doubleTapDetected:``, ``tripleTapDetected:``).

Events arrive as ``(kind, name, value, age)``, age being how many seconds ago it
happened, because the timing between footsteps is the game.
"""

from __future__ import annotations

import math
import time
from collections import deque

from .gamepad import Gamepad
from .interpreter import LEFT, RIGHT
from .keymap import Action
from .padmap import PadMap

#: How far a drag across the full width of the screen turns you.
SWIPE_DEGREES = 90.0

FEET = {LEFT: Action.FOOT_LEFT.value, RIGHT: Action.FOOT_RIGHT.value}

#: What touching a menu row means to the menu loop.
ROW_ACTIONS = {'row': Action.CONFIRM.value,
               'less': Action.MENU_LEFT.value,
               'more': Action.MENU_RIGHT.value}


class Clock:
    """The two methods of ``pygame.time.Clock`` the game uses."""

    def __init__(self) -> None:
        self._last = time.perf_counter()
        self._elapsed = 0

    def tick(self, fps: float = 0) -> int:
        """Wait out the rest of the frame; returns its length in ms."""
        if fps:
            left = self._last + 1.0 / fps - time.perf_counter()
            if left > 0:
                time.sleep(left)
        now = time.perf_counter()
        # What was rounded off is carried over, or a held stick would turn
        # noticeably slower than it should.
        self._elapsed = int((now - self._last) * 1000)
        self._last += self._elapsed / 1000.0
        return self._elapsed

    def get_time(self) -> int:
        return self._elapsed


class IosPad(Gamepad):
    """A controller, read by the app instead of by SDL.

    It can come and go while the game runs.  The app already names buttons the
    way :mod:`padmap` does, and reports the triggers as buttons.
    """

    def __init__(self, padmap: PadMap | None = None) -> None:
        self.padmap = padmap or PadMap()
        self.controller = self.joystick = None
        self.name = ''
        self.held: set[str] = set()
        self._stick = 0.0

    @property
    def connected(self) -> bool:
        return bool(self.name)

    @property
    def recognised(self) -> bool:
        return True

    def native(self, kind: str, name: str, value: float,
               when: float) -> list[tuple[str, str, float]]:
        out: list[tuple[str, str, float]] = []
        if kind == 'button':
            self._emit([name], 'down' if value else 'up', when, out)
        elif kind == 'stick':
            self._stick = value
        elif kind == 'pad':
            self.name = name if value else ''
            self.held.clear()
            self._stick = 0.0
        return out

    def _raw_right_x(self) -> float:
        return self._stick


class IosInput:
    """The app's event queue, with the interface of :class:`PygameInput`."""

    def __init__(self, keymap=None, title: str = 'Papa Sangre',
                 padmap: PadMap | None = None) -> None:
        import _papasangre_ios                               # noqa: PLC0415
        self._native = _papasangre_ios
        self.pad = IosPad(padmap or PadMap.load())
        self.quit_requested = False          # iOS closes the app, not us
        #: Actions answered here instead of being returned by ``poll``.
        self.hotkeys: dict = {}
        #: Called when iOS takes the sound away, and when it gives it back.
        self.on_suspend = self.on_wake = lambda: None
        self._pending: deque = deque()
        self._dragged = 0.0
        self._menu = None
        self._shown = False                  # is a menu on the screen
        self._serial = 0                     # which one
        self._drawn = None                   # and what it says
        self._collect()

    # --------------------------------------------------------------- menus
    def show_menu(self, menu) -> None:
        self._menu = menu
        self._serial += 1
        self._shown = True
        self._drawn = self._rows()
        self._native.show_menu(self._serial, menu.title, *self._drawn)

    def close_menu(self) -> None:
        """The menu has been answered.

        It stays on the screen until play resumes, so one menu leading to
        another, or to a level that takes a moment to load, does not flash the
        play screen - and VoiceOver does not announce it - in between.
        """
        self._menu = None

    def _rows(self):
        return ([(item.label, item.adjust is not None, item.enabled)
                 for item in self._menu.items], self._menu.index)

    def _refresh(self) -> None:
        if self._menu is None:
            if self._shown:
                self._shown = False
                self._native.hide_menu()
        elif self._rows() != self._drawn:
            self._drawn = self._rows()
            self._native.update_menu(self._serial, *self._drawn)

    # -------------------------------------------------------------- events
    def _collect(self) -> None:
        """Move what the app has queued to ``_pending``.

        Suspending the sound and connecting a controller are dealt with here,
        so they work whatever is waiting for input.
        """
        now = time.perf_counter()
        for kind, name, value, age in self._native.events():
            if kind == 'audio':
                (self.on_wake if value else self.on_suspend)()
            elif kind in ('pad', 'stick'):
                self.pad.native(kind, name, value, now)
            else:
                self._pending.append((kind, name, value, now - age))

    def poll(self) -> list[tuple[str, str, float]]:
        """Return ``(action, 'down'|'up', timestamp)`` for everything pending.

        Anything that can open or close a menu ends the batch: what follows it
        was meant for whatever is on the screen next.
        """
        self._refresh()
        self._collect()
        out: list[tuple[str, str, float]] = []
        while self._pending:
            kind, name, value, when = self._pending.popleft()
            if kind == 'foot':
                out.append((FEET[name], 'down', when))
            elif kind == 'swipe':
                self._dragged += value
            elif kind == 'button':
                out.extend(self.pad.native(kind, name, value, when))
            elif kind == 'action':
                if name in self.hotkeys:
                    self.hotkeys[name]()
                    continue
                out.append((name, 'down', when))
                break
            elif self._menu is not None and name == str(self._serial):
                self._menu.index = int(value)
                out.append((ROW_ACTIONS[kind], 'down', when))
                break
        return out

    def capture_button(self, timeout: float = 10.0) -> str | None:
        """Wait for one controller button.  Touching the screen cancels."""
        self._pending.clear()
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            self._collect()
            while self._pending:
                kind, name, value, _when = self._pending.popleft()
                if kind != 'button':
                    return None
                if value:
                    return name
            time.sleep(0.01)
        return None

    # ------------------------------------------------------------- turning
    def swipe(self) -> float:
        """Radians dragged since last asked.  Right is negative."""
        dragged, self._dragged = self._dragged, 0.0
        return -math.radians(dragged * SWIPE_DEGREES)

    def turn_rate(self) -> float:
        return self.pad.turn_rate()

    def is_held(self, action) -> bool:
        return self.pad.is_held(action)

    def close(self) -> None:
        self._native.hide_menu()
