"""The iOS build's half of the game that is Python, which is nearly all of it.

The app gives Python one module, ``_papasangre_ios``.  These tests stand in for
it, so everything on this side of it runs on any machine.  What they cannot
show is that the app itself - ``ios/Sources`` - does its part.

Run with:  python -m pytest tests -q     (or: python tests/test_ios.py)
"""

import json
import math
import os
import re
import subprocess
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class FakeNative(types.ModuleType):
    """The app, as far as Python can tell."""

    def __init__(self, documents=''):
        super().__init__('_papasangre_ios')
        self.queue, self.said, self.calls = [], [], []
        self.menu = None                 # (serial, title, rows, index)
        self.documents = documents

    def events(self):
        out, self.queue = self.queue, []
        return out

    def say(self, text, interrupt):
        self.said.append(text)

    def stop_speaking(self):
        self.said.append(None)

    def show_menu(self, serial, title, rows, index):
        self.calls.append('show')
        self.menu = (serial, title, rows, index)

    def update_menu(self, serial, rows, index):
        self.calls.append('update')
        assert serial == self.menu[0]
        self.menu = (serial, self.menu[1], rows, index)

    def hide_menu(self):
        self.calls.append('hide')
        self.menu = None

    def decode(self, path, mono):
        assert os.path.exists(path), path
        channels = 1 if mono else 2
        return bytes(2 * channels * 13230), channels, 44100

    def mono_audio(self):
        return False

    def bundle_path(self):
        return os.path.join(self.documents, 'Papa Sangre.app')

    def documents_path(self):
        return self.documents

    # what a finger does
    def touch(self, kind, label):
        labels = [row[0] for row in self.menu[2]]
        row = next(i for i, text in enumerate(labels) if text.startswith(label))
        self.queue.append((kind, str(self.menu[0]), float(row), 0.0))


def source(padmap=None):
    from papasangre.input.ios_source import IosInput              # noqa: PLC0415
    from papasangre.input.padmap import PadMap                    # noqa: PLC0415
    native = FakeNative()
    sys.modules['_papasangre_ios'] = native
    try:
        return IosInput(padmap=padmap or PadMap()), native
    finally:
        del sys.modules['_papasangre_ios']


def menu(*labels):
    from papasangre.shell.menu import Menu, MenuItem              # noqa: PLC0415
    return Menu('Test', [MenuItem(text, text.lower()) for text in labels])


# ----------------------------------------------------------------- touches
def test_feet_are_timed_from_the_touch_not_from_when_it_was_noticed():
    import time                                                   # noqa: PLC0415
    src, native = source()
    native.queue = [('foot', 'L', 1.0, 0.25), ('foot', 'R', 1.0, 0.05)]
    now = time.perf_counter()
    (left, _, when_left), (right, _, when_right) = src.poll()
    assert (left, right) == ('foot_left', 'foot_right')
    assert abs(when_right - when_left - 0.2) < 1e-6
    assert abs(now - when_left - 0.25) < 0.05


def test_a_drag_across_the_screen_is_a_quarter_turn_as_in_the_original():
    """swipeDetected: -(dx / (width / 90)) * pi / 180, whatever the frames."""
    src, native = source()
    native.queue = [('swipe', '', 0.25, 0.0)] * 4
    src.poll()
    assert abs(src.swipe() + math.pi / 2) < 1e-9, 'right is negative'
    assert src.swipe() == 0.0, 'and it is only turned once'


def test_the_timer_buttons_are_answered_without_reaching_the_game():
    src, native = source()
    pressed = []
    src.hotkeys = {'timer_toggle': lambda: pressed.append(1)}
    native.queue = [('action', 'timer_toggle', 1.0, 0.0),
                    ('action', 'skip', 1.0, 0.0)]
    assert [a for a, _, _ in src.poll()] == ['skip']
    assert pressed == [1]


def test_two_reasons_to_pause_open_one_pause_menu():
    """A call sends one from the interruption and one from losing the screen.
    The second belongs to whatever polls next, which is the pause menu, and
    that ignores it."""
    src, native = source()
    native.queue = [('action', 'pause', 1.0, 0.0)] * 2
    assert [a for a, _, _ in src.poll()] == ['pause']


def test_losing_and_regaining_the_sound_is_handled_whatever_is_waiting():
    src, native = source()
    heard = []
    src.on_suspend = lambda: heard.append('off')
    src.on_wake = lambda: heard.append('on')
    native.queue = [('audio', '', 0.0, 0.0), ('audio', '', 1.0, 0.0)]
    assert src.capture_button(0.02) is None
    assert heard == ['off', 'on']


# ------------------------------------------------------------------- menus
def test_touching_a_row_chooses_that_row():
    src, native = source()
    m = menu('One', 'Two', 'Three')
    src.show_menu(m)
    native.touch('row', 'Three')
    assert [a for a, _, _ in src.poll()] == ['confirm']
    assert m.current.label == 'Three'


def test_a_touch_meant_for_the_last_menu_is_not_taken_by_this_one():
    src, native = source()
    src.show_menu(menu('One', 'Two'))
    native.touch('row', 'Two')
    src.close_menu()
    second = menu('Three', 'Four')
    src.show_menu(second)
    assert src.poll() == []
    assert second.index == 0


def test_one_menu_leading_to_another_never_shows_the_game_in_between():
    src, native = source()
    src.show_menu(menu('One'))
    src.close_menu()
    src.show_menu(menu('Two'))
    src.poll()
    assert native.calls == ['show', 'show']
    src.close_menu()
    src.poll()
    src.poll()
    assert native.calls == ['show', 'show', 'hide']


def test_a_row_that_changes_is_redrawn_and_only_then():
    src, native = source()
    m = menu('One', 'Two')
    src.show_menu(m)
    src.poll()
    assert native.calls == ['show']
    m.items[1].label = 'Two, louder'
    src.poll()
    src.poll()
    assert native.calls == ['show', 'update']
    assert native.menu[2][1][0] == 'Two, louder'


# -------------------------------------------------------------- controllers
def test_a_controller_can_come_and_go():
    src, native = source()
    assert not src.pad.connected
    native.queue = [('pad', 'DualSense', 1.0, 0.0), ('stick', 'rightx', 1.0, 0.0),
                    ('button', 'dpleft', 1.0, 0.0)]
    actions = {a for a, phase, _ in src.poll() if phase == 'down'}
    assert actions == {'foot_left', 'menu_left'}
    assert src.pad.connected and src.turn_rate() == 1.0
    assert 'DualSense' in src.pad.describe()
    native.queue = [('pad', '', 0.0, 0.0)]
    src.poll()
    assert not src.pad.connected
    assert src.turn_rate() == 0.0, 'it must not go on turning you'
    assert not src.is_held('foot_left')


def test_binding_a_button_and_touching_the_screen_to_leave_it():
    src, native = source()
    events = [('button', 'x', 0.0, 0.0), ('button', 'y', 1.0, 0.0)]
    real = native.events
    native.events = lambda: [events.pop(0)] if events else real()
    assert src.capture_button(1.0) == 'y', 'a press, not a letting go'
    events.append(('row', '1', 0.0, 0.0))
    assert src.capture_button(1.0) is None


def test_the_clock_waits_and_measures():
    import time                                                   # noqa: PLC0415
    from papasangre.input.ios_source import Clock                 # noqa: PLC0415
    # Held to the time that really passed, not to a figure: a busy machine can
    # wake a short sleep many times later than it was asked to.
    began = time.perf_counter()
    clock = Clock()
    total = sum(clock.tick(100) for _ in range(20))
    passed = (time.perf_counter() - began) * 1000
    assert clock.get_time() >= 9
    assert total >= 190, total
    assert abs(total - passed) < 5, (total, passed)


# --------------------------------------------------------- the app's source
def test_the_app_provides_every_function_python_asks_for():
    """And sends no kind of event Python does not know."""
    read = lambda *p: open(os.path.join(ROOT, *p), encoding='utf-8').read()  # noqa: E731
    app = ''.join(read('ios', 'Sources', f)
                  for f in sorted(os.listdir(os.path.join(ROOT, 'ios', 'Sources'))))
    provided = set(re.findall(r'\{"(\w+)", ps_\w+, METH_', app))
    used = set()
    for folder, _dirs, files in os.walk(os.path.join(ROOT, 'papasangre')):
        for name in files:
            if name.endswith('.py'):
                used |= set(re.findall(r'(?:_papasangre_ios|_native)\.(\w+)\(',
                                       read(folder, name)))
    assert used and used == provided, used ^ provided

    # A menu row's kind is chosen at run time: "more", "less" and "row".
    kinds = set(re.findall(r'PSPost(?:At)?\(@"(\w+)"', app))
    assert kinds == {'foot', 'swipe', 'action', 'button', 'stick', 'pad', 'audio'}
    from papasangre.input.ios_source import ROW_ACTIONS           # noqa: PLC0415
    for kind in ROW_ACTIONS:
        assert f'@"{kind}"' in app, kind

    from papasangre.input.keymap import Action                    # noqa: PLC0415
    from papasangre.input.padmap import BUTTON_LABELS             # noqa: PLC0415
    actions = {a.value for a in Action}
    sent = set(re.findall(r'PSPost\(@"action", @"(\w+)"', app)
               + re.findall(r' action:@"(\w+)"', app))
    assert sent >= {'skip', 'pause', 'timer_toggle', 'timer_read'}
    assert sent <= actions, sent - actions
    buttons = set(re.findall(r'report:.* as:@"(\w+)"', app))
    assert len(buttons) == 16 and buttons <= set(BUTTON_LABELS)


# ------------------------------------------------------------ a whole session
def test_the_game_runs_as_it_does_on_a_phone():
    """The real main(), engine and OpenAL, told they are on iOS and denied the
    packages that are not there, played from the menu into level one."""
    with tempfile.TemporaryDirectory() as documents:
        out = subprocess.run(
            [sys.executable, '-X', 'utf8', os.path.abspath(__file__),
             '--session', documents],
            capture_output=True, text=True, encoding='utf-8', timeout=120,
            env={**os.environ, 'ALSOFT_DRIVERS': 'null'})
        assert 'SESSION COMPLETE' in out.stdout, out.stdout[-3000:] + out.stderr[-3000:]
        saved = os.listdir(os.path.join(documents, 'config'))
        assert {'progress.json', 'settings.json', 'audio.json'} <= set(saved)
        with open(os.path.join(documents, 'config', 'progress.json'),
                  encoding='utf-8') as fh:
            assert json.load(fh)['lastLevelUnlocked'] == 'ps1_1'


def session(documents, root=ROOT):
    """Play, as the test above.  ``root`` may be a staged ``ios/app``."""
    import ctypes                                          # noqa: F401, PLC0415
    import platform                                               # noqa: PLC0415
    platform.machine()
    sys.path[:0] = [root, os.path.join(root, 'apps')]
    from papasangre.util import paths                             # noqa: PLC0415
    library = paths.openal_dll()
    if not os.path.exists(library):              # staged: it has no vendor/
        library = os.path.join(ROOT, 'vendor', 'openal', 'soft_oal.dll')
    for name in [n for n in sys.modules if n.startswith('papasangre')]:
        del sys.modules[name]

    sys.argv = ['']
    sys.platform = 'ios'
    for missing in ('pygame', 'numpy', 'av', 'soundfile', 'AppKit'):
        sys.modules[missing] = None
    native = sys.modules['_papasangre_ios'] = FakeNative(documents)
    from papasangre.util import host, paths                       # noqa: PLC0415
    assert host.IOS and not host.MAC and not host.WINDOWS
    assert paths.openal_dll() == os.path.join(
        native.bundle_path(), 'Frameworks', 'soft_oal.framework', 'soft_oal')
    paths.openal_dll = lambda: library
    import play                                                   # noqa: PLC0415
    assert os.path.realpath(play.__file__).startswith(os.path.realpath(root))

    games, engines, calls = [], [], []

    class Game(play.Game):
        def __init__(self, engine, *args, **kwargs):
            games.append(self)
            engines.append(engine)
            real = engine._device_call
            engine._device_call = lambda name: (calls.append(name), real(name))
            super().__init__(engine, *args, **kwargs)
    play.Game = Game

    def rows():
        return [row[0] for row in native.menu[2]]

    def player():
        """Waits for main() to get somewhere, touching things in between."""
        def until(what):
            while not what():
                yield
        def on(title):
            return lambda: native.menu is not None and native.menu[1] == title

        yield from until(on('Main menu'))
        assert rows() == ['Start the game', 'Choose level', 'Options', 'Credits']
        native.touch('row', 'Options')
        yield from until(on('Options'))
        assert not any(r.startswith('Keys') for r in rows()), rows()
        before = rows()[0]
        native.touch('more', 'Sound volume')
        yield from until(lambda: rows()[0] != before)
        assert native.said[-1] == rows()[0], 'VoiceOver has to hear the new value'
        native.touch('row', 'Back')
        yield from until(on('Main menu'))
        serial = native.menu[0]
        native.queue.append(('action', 'cancel', 1.0, 0.0))
        yield from until(lambda: native.menu[0] != serial)
        assert native.menu[1] == 'Main menu', 'there is nothing to go back to'

        native.touch('row', 'Start the game')
        yield from until(lambda: native.menu is None and games[0].level)
        game = games[0]
        mi = game.interpreter
        yield from until(lambda: mi.player_can_walk)
        start = game.level.player.position
        for step in range(6):
            native.queue.append(('foot', 'LR'[step % 2], 1.0, 0.0))
            for _ in range(20):
                yield
        assert game.level.player.position != start, 'six steps and no nearer'

        # Level one is a corridor that never lets you turn.
        native.queue.append(('swipe', '', 0.5, 0.0))
        bearing = game.level.player.bearing_degrees
        yield
        yield
        assert game.level.player.bearing_degrees == bearing
        mi.player_can_rotate = True
        native.queue.append(('swipe', '', 0.5, 0.0))
        yield
        yield
        turned = (game.level.player.bearing_degrees - bearing) % 360
        assert abs(turned - 315) < 0.01, turned

        # A phone call: both pauses, the sound off, then on again.
        native.queue += [('action', 'pause', 1.0, 0.0), ('audio', '', 0.0, 0.0),
                         ('action', 'pause', 1.0, 0.0)]
        yield from until(on('Paused'))
        assert rows() == ['Resume', 'Options', 'Restart this level', 'Main menu']
        native.queue.append(('audio', '', 1.0, 0.0))
        yield from until(lambda: len(calls) == 2)
        assert calls == ['alcDevicePauseSOFT', 'alcDeviceResumeSOFT']
        native.touch('row', 'Resume')
        yield from until(lambda: native.menu is None)
        for _ in range(30):
            yield
        assert native.menu is None, 'one call, one pause menu'
        assert 'hide' in native.calls

    playing = player()
    real_events = native.events

    def events():
        try:
            next(playing)
        except StopIteration:
            print('SESSION COMPLETE')
            engines[0].close()
            sys.stdout.flush()
            os._exit(0)
        return real_events()
    native.events = events
    play.console.run(play.main)
    print('the game ended by itself')


if __name__ == '__main__':
    if '--session' in sys.argv:
        session(*sys.argv[sys.argv.index('--session') + 1:])
        raise SystemExit(1)
    fns = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f'  PASS  {fn.__name__}')
        except Exception as e:                                   # noqa: BLE001
            failed += 1
            print(f'  FAIL  {fn.__name__}: {e}')
    print(f'\n{len(fns) - failed}/{len(fns)} passed')
    raise SystemExit(1 if failed else 0)
