"""Keyboard input via SDL, mapped through the rebindable :class:`KeyMap`.

A window is needed only to receive key events; nothing is ever drawn in it.
Key **timing** is what the whole game runs on, so the loop polls at a high rate
and timestamps events from ``time.perf_counter`` on arrival - the same
granularity the original got from ``[NSDate date]`` inside its touch handler.
"""

from __future__ import annotations

import time

import pygame

from .gamepad import Gamepad
from .keymap import Action, KeyMap, chord
from .padmap import PadMap

MODIFIER_KEYS = (pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_LALT, pygame.K_RALT,
                 pygame.K_LSHIFT, pygame.K_RSHIFT)


class PygameInput:
    """Opens a window, translates SDL keys into actions."""

    def __init__(self, keymap: KeyMap | None = None,
                 title: str = 'Papa Sangre',
                 padmap: PadMap | None = None) -> None:
        self.keymap = keymap or KeyMap.load()
        self.padmap = padmap or PadMap.load()
        pygame.display.init()
        pygame.font.init()
        self.screen = pygame.display.set_mode((640, 200))
        pygame.display.set_caption(title)
        pygame.key.set_repeat(0)             # no auto-repeat: steps are discrete
        self.quit_requested = False
        self.held: set[str] = set()
        #: What each key that is down was taken to mean, so letting go of it
        #: undoes the same thing even if the modifiers were released first.
        self._down: dict[int, list[str]] = {}
        #: Actions answered here instead of being returned by ``poll``, so they
        #: work the same in play and in every menu: action -> callable.
        self.hotkeys: dict = {}
        #: A controller, if one is plugged in.  It feeds the same action
        #: stream as the keyboard, so nothing downstream knows the difference.
        self.pad = Gamepad(self.padmap)

    # ------------------------------------------------------------------
    @staticmethod
    def key_name(key: int) -> str:
        return pygame.key.name(key).lower()

    @staticmethod
    def modifiers(mod: int) -> set[str]:
        return {name for name, mask in (('ctrl', pygame.KMOD_CTRL),
                                        ('alt', pygame.KMOD_ALT),
                                        ('shift', pygame.KMOD_SHIFT))
                if mod & mask}

    def _actions_for(self, event) -> list[str]:
        """What a key press means: the combination if it is bound to anything,
        otherwise the key alone, so holding shift never stops you walking."""
        name = self.key_name(event.key)
        held = self.modifiers(event.mod)
        return ((held and self.keymap.actions_for(chord(name, held)))
                or self.keymap.actions_for(name))

    # ------------------------------------------------------------------
    def capture_key(self, timeout: float = 10.0) -> str | None:
        """Wait for one raw key and return its name.

        Raw: the key is *not* run through the bindings, because the whole
        point is to find out which key was pressed before it means anything.
        Escape cancels, which is why escape itself cannot be rebound here -
        it has to stay the way out of a screen that is swallowing every key.
        Ctrl, alt and shift wait to see what is pressed with them, and count as
        keys of their own only when let go with nothing else pressed.
        Returns None if cancelled or nothing was pressed in ``timeout``.
        """
        pygame.event.clear()
        alone = None
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.quit_requested = True
                    return None
                if event.type == pygame.KEYDOWN:
                    name = self.key_name(event.key)
                    if name == 'escape':
                        return None
                    if event.key not in MODIFIER_KEYS:
                        return chord(name, self.modifiers(event.mod))
                    alone = event.key
                elif event.type == pygame.KEYUP and event.key == alone:
                    return self.key_name(event.key)
            pygame.time.wait(10)
        return None

    def capture_button(self, timeout: float = 10.0) -> str | None:
        """Wait for one controller button and return its bindable name.

        Escape on the keyboard cancels: a controller has no key that is
        guaranteed not to be the one you are trying to bind.
        """
        pygame.event.clear()
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.quit_requested = True
                    return None
                if event.type == pygame.KEYDOWN:
                    if self.key_name(event.key) == 'escape':
                        return None
                    continue
                if event.type == pygame.JOYHATMOTION:
                    name = self.pad.hat_name(event.value)
                    if name:
                        self.pad._hat = tuple(event.value)
                        return name
                    continue
                name = self.pad.button_name(event)
                if name and event.type in (pygame.CONTROLLERBUTTONDOWN,
                                           pygame.JOYBUTTONDOWN):
                    return name
            # A trigger sends no event, so it has to be looked at rather than
            # waited for.  Without this the rebinding screen simply ignored
            # anyone pulling L2 or R2, which is how the feet could not be put
            # on the triggers.
            pulled = self.pad.pressed_trigger()
            if pulled:
                self.pad._trigger_down[pulled] = True
                return pulled
            pygame.time.wait(10)
        return None

    def poll(self) -> list[tuple[str, str, float]]:
        """Return ``(action, 'down'|'up', timestamp)`` for everything pending."""
        out: list[tuple[str, str, float]] = []
        for event in pygame.event.get():
            now = time.perf_counter()
            if event.type == pygame.QUIT:
                self.quit_requested = True
            elif event.type in (pygame.KEYDOWN, pygame.KEYUP):
                if event.type == pygame.KEYDOWN:
                    phase = 'down'
                    actions = self._down[event.key] = self._actions_for(event)
                else:
                    phase = 'up'
                    actions = self._down.pop(event.key, ())
                for action in actions:
                    if action in self.hotkeys:
                        if phase == 'down':
                            self.hotkeys[action]()
                        continue
                    if phase == 'down':
                        self.held.add(action)
                    else:
                        self.held.discard(action)
                    out.append((action, phase, now))
            else:
                out.extend(self.pad.handle(event))
        # The triggers are axes, so they arrive as no event at all and have to
        # be read once a frame - see Gamepad.poll_triggers.
        out.extend(self.pad.poll_triggers())
        return out

    def is_held(self, action) -> bool:
        key = action.value if isinstance(action, Action) else str(action)
        return key in self.held or self.pad.is_held(key)

    def turn_rate(self) -> float:
        """Right stick deflection, -1..1.  Zero when no pad is connected."""
        return self.pad.turn_rate()

    def swipe(self) -> float:
        """Radians turned by dragging.  Only a touchscreen has any."""
        return 0.0

    def close(self) -> None:
        self.pad.close()
        pygame.quit()
