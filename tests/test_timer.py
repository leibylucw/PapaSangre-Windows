"""The timer, and the key combinations it needed."""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame                                                     # noqa: E402

from papasangre.input.keymap import Action, KeyMap                # noqa: E402
from papasangre.input.padmap import PadMap                        # noqa: E402
from papasangre.input.pygame_source import PygameInput            # noqa: E402
from papasangre.shell.timer import Timer                          # noqa: E402

CTRL_SHIFT = pygame.KMOD_LCTRL | pygame.KMOD_LSHIFT


def timer():
    now = [100.0]
    return now, Timer(clock=lambda: now[0])


def source():
    return PygameInput(KeyMap(), padmap=PadMap())


def press(key, mod=0, kind=pygame.KEYDOWN):
    pygame.event.post(pygame.event.Event(kind, key=key, mod=mod))


def test_it_reads_as_minutes_then_seconds():
    now, t = timer()
    t.toggle()
    for seconds, said in ((0, '0 0'), (45.9, '0 45'), (65, '1 5'),
                          (83, '1 23'), (3723, '1 2 3')):
        now[0] = 100.0 + seconds
        assert t.read() == said


def test_stopping_holds_the_time_and_starting_again_begins_from_zero():
    now, t = timer()
    assert t.read() == 'Timer not started'
    assert t.toggle() == 'Timer started'
    now[0] += 83
    assert t.toggle() == 'Timer stopped, 1 23'
    now[0] += 500
    assert t.read() == '1 23'
    t.toggle()
    now[0] += 2
    assert t.read() == '0 2'


def test_the_keys_work_the_timer_and_reach_nothing_else():
    src, said = source(), []
    now, t = timer()
    src.hotkeys = t.hotkeys(said.append)
    pygame.event.clear()
    press(pygame.K_t, CTRL_SHIFT)
    press(pygame.K_t, 0, pygame.KEYUP)
    assert src.poll() == []
    now[0] += 83
    press(pygame.K_t)
    assert src.poll() == []
    press(pygame.K_t, CTRL_SHIFT)
    assert src.poll() == []
    assert said == ['Timer started', '1 23', 'Timer stopped, 1 23']


def test_a_modifier_does_not_stop_you_walking():
    src = source()
    pygame.event.clear()
    press(pygame.K_a, pygame.KMOD_LSHIFT)
    press(pygame.K_a, 0, pygame.KEYUP)
    assert [(a, p) for a, p, _ in src.poll()] == [
        (Action.FOOT_LEFT.value, 'down'), (Action.FOOT_LEFT.value, 'up')]
    assert not src.is_held(Action.FOOT_LEFT)


def capture(*events):
    """What the rebinding screen hears, which clears the queue first."""
    src = source()
    real, pygame.event.clear = pygame.event.clear, lambda: None
    try:
        real()
        for event in events:
            press(*event)
        return src.capture_key(0.5)
    finally:
        pygame.event.clear = real


def test_a_combination_can_be_bound_and_so_can_a_modifier_alone():
    assert capture((pygame.K_LCTRL, pygame.KMOD_LCTRL),
                   (pygame.K_LSHIFT, CTRL_SHIFT),
                   (pygame.K_t, CTRL_SHIFT)) == 'ctrl+shift+t'
    assert capture((pygame.K_z,)) == 'z'
    assert capture((pygame.K_RSHIFT, pygame.KMOD_RSHIFT),
                   (pygame.K_RSHIFT, 0, pygame.KEYUP)) == 'right shift'
    assert capture((pygame.K_ESCAPE,)) is None


def test_bindings_saved_before_the_timer_existed_still_get_its_keys(tmp_path):
    path = str(tmp_path / 'keys.json')
    old = KeyMap()
    old.bind('foot_left', ['z'])
    del old.bindings['timer_toggle'], old.bindings['timer_read']
    old.save(path)
    km = KeyMap.load(path)
    assert not km.was_reset
    assert km.keys_for('foot_left') == ['z']
    assert km.actions_for('ctrl+shift+t') == ['timer_toggle']
    assert km.actions_for('t') == ['timer_read']
