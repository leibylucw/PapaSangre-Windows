"""A stopwatch for the player.  Not in the original; it was asked for.

It measures real time, so it carries on through menus, pauses and level
changes until it is stopped.
"""

from __future__ import annotations

import time

from ..input.keymap import Action


class Timer:
    """Starts, stops, and says how long it has been.

    Starting it again after stopping begins a new count from zero; until then
    the stopped time stays there to be read.
    """

    def __init__(self, clock=time.perf_counter) -> None:
        self._clock = clock
        self._started: float | None = None
        self._stopped: float | None = None

    @property
    def running(self) -> bool:
        return self._started is not None and self._stopped is None

    @property
    def elapsed(self) -> float:
        if self._started is None:
            return 0.0
        end = self._clock() if self._stopped is None else self._stopped
        return end - self._started

    def toggle(self) -> str:
        """Start or stop, and return what to say about it."""
        if self.running:
            self._stopped = self._clock()
            return f'Timer stopped, {self.spoken()}'
        self._started, self._stopped = self._clock(), None
        return 'Timer started'

    def read(self) -> str:
        return 'Timer not started' if self._started is None else self.spoken()

    def spoken(self) -> str:
        """'1 23' for 1 minute 23 seconds, '1 2 3' once there are hours."""
        minutes, seconds = divmod(int(self.elapsed), 60)
        hours, minutes = divmod(minutes, 60)
        return (f'{hours} ' if hours else '') + f'{minutes} {seconds}'

    def hotkeys(self, say) -> dict:
        """Its two actions, for :attr:`PygameInput.hotkeys`."""
        return {Action.TIMER_TOGGLE.value: lambda: say(self.toggle()),
                Action.TIMER_READ.value: lambda: say(self.read())}
