"""Every menu but the pause menu has the atmosphere of the level you are about
to enter running underneath it.
"""

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))

from papasangre.input.keymap import Action                        # noqa: E402
from papasangre.save import GameProgress                          # noqa: E402
from papasangre.shell.ambience import FADE_SECONDS, MenuAmbience  # noqa: E402
from test_level import BUNDLE, FakeSound                          # noqa: E402
from test_shell import FakeClock, FakeRep, FakeSource, load_play  # noqa: E402

LEVELS = ['ps1_1', 'ps1_1b'] + [f'ps1_{i}' for i in range(2, 26)]


class Engine:
    """Hands out fake sounds and remembers every one of them."""

    def __init__(self):
        self.made = []

    def load(self, spec):
        self.made.append(FakeSound(spec.name))
        return self.made[-1]

    def playing(self):
        return sorted(s.name for s in self.made if s.playing)


def ambience():
    engine, now = Engine(), [0.0]
    return engine, now, MenuAmbience(engine, BUNDLE, clock=lambda: now[0])


def test_every_level_has_an_atmosphere_to_play():
    """Levels 1 and 1b spell theirs with a capital A and used to be silent."""
    for stem in LEVELS:
        engine, _now, amb = ambience()
        amb.play(stem)
        assert engine.playing(), stem
        assert all(s.looping and not s.spatialized for s in engine.made), stem
        assert all(n.upper().startswith('ATMOS') for n in engine.playing())
        amb.stop()
        assert not engine.playing(), stem


def test_it_fades_in_from_silence():
    engine, now, amb = ambience()
    amb.play('ps1_1')
    sound, = engine.made
    assert sound.gain == 0.0
    now[0] = FADE_SECONDS / 2
    amb.update()
    assert abs(sound.gain - 0.5) < 1e-9
    now[0] = 60.0
    amb.update()
    assert sound.gain == 1.0


def test_a_shared_atmosphere_carries_on_between_levels():
    engine, _now, amb = ambience()
    amb.play('ps1_3')
    amb.play('ps1_3')
    amb.play('ps1_4')
    assert engine.playing() == ['atmos_stonepulselow_01', 'atmos_stoneres_01']
    pulse, = [s for s in engine.made if s.name == 'atmos_stonepulselow_01']
    assert pulse.plays == 1, 'it must not start again'


def test_a_level_that_does_not_exist_is_silence_not_a_crash():
    engine, _now, amb = ambience()
    amb.play('ps1_1')
    amb.play('nonsense')
    assert not engine.playing()


class FakeGame:
    level_name = 'ps1_25'

    @staticmethod
    def has_level(stem):
        return stem in LEVELS


def _shell(unlocked=None, played=None):
    """Open the main menu, the level list, and leave; what played in each?"""
    play = load_play()
    progress = GameProgress(os.path.join(tempfile.mkdtemp(), 'p.json'))
    if unlocked:
        progress.player_did_unlock_level(unlocked)
    if played:
        progress.save_last_playlist(played)
    engine, _now, amb = ambience()
    heard = {}
    real = play.run_menu

    def spy(menu, *a, **k):
        heard[menu.title] = engine.playing()
        assert k.get('ambience') is amb, menu.title
        return real(menu, *a, **k)

    play.run_menu = spy
    down = [Action.MENU_DOWN.value]
    script = ((down if unlocked else []) + [Action.CONFIRM.value,
              Action.CANCEL.value, Action.CANCEL.value])
    if not unlocked:
        script = down + script
    out = play.shell(FakeGame(), FakeSource(script), FakeRep(), FakeClock(),
                     engine, None, progress, BUNDLE, ambience=amb)
    assert out is None
    assert not engine.playing(), 'silent once the menus are left'
    return heard


def test_the_main_menu_and_level_list_play_what_continue_would_start():
    for unlocked, want in ((None, ['Atmos_darkrumble_01']),
                           ('ps1_16', ['atmos_metaldeepdark_01'])):
        heard = _shell(unlocked)
        assert len(heard) == 2, heard
        assert all(v == want for v in heard.values()), heard


def _save(*played, finished=False):
    """A save that has beaten the game, then played these levels."""
    progress = GameProgress(os.path.join(tempfile.mkdtemp(), 'p.json'))
    for stem in LEVELS:
        progress.player_did_unlock_level(stem)
        progress.player_did_complete_level(stem)
    for stem in played:
        progress.save_last_playlist(stem)
    if finished:
        progress.player_did_complete_level(played[-1])
    return progress


def test_continue_is_where_you_left_off_not_the_furthest_you_have_got():
    go = load_play().continue_level
    # quit part way, even through a level completed long ago: that level
    assert go(FakeGame(), _save('ps1_3')) == 'ps1_3'
    assert go(FakeGame(), _save('ps1_25', 'ps1_3')) == 'ps1_3'
    # finished it: the one after
    assert go(FakeGame(), _save('ps1_3', finished=True)) == 'ps1_4'
    assert go(FakeGame(), _save('ps1_1', finished=True)) == 'ps1_1b'
    # finished, then started again and left: that level again
    progress = _save('ps1_3', finished=True)
    progress.save_last_playlist('ps1_3')
    assert go(FakeGame(), GameProgress(progress.path)) == 'ps1_3'
    # nothing comes after the last one
    assert go(FakeGame(), _save('ps1_25', finished=True)) == 'ps1_25'


def test_a_save_from_before_this_goes_by_whether_it_was_ever_completed():
    go = load_play().continue_level
    progress = _save('ps1_10')
    del progress.values['lastLevelFinished']
    assert go(FakeGame(), progress) == 'ps1_11'
    del progress.values['ps1_10_completed']
    assert go(FakeGame(), progress) == 'ps1_10'
    progress.values['lastPLaylist'] = 'gone'
    assert go(FakeGame(), progress) == 'ps1_25', 'the furthest, as a last resort'


def test_the_next_level_is_the_one_the_level_itself_leads_to():
    from papasangre.assets.tiled import load_level               # noqa: PLC0415
    order = list(load_play().TITLES)
    assert order == LEVELS
    for stem, after in zip(order, order[1:]):
        path = os.path.join(BUNDLE, 'Exports', 'Papa Sangre', f'{stem}.json')
        leads = {t.parameters.get('name')
                 for o in load_level(path, stem).objects for t in o.triggers
                 if t.notification_name == 'PGE_MESSAGE_LoadLevelWithName'}
        assert leads - {stem} == {after}, stem


def test_the_main_menu_sounds_like_the_level_it_offers():
    heard = _shell('ps1_16', played='ps1_8')
    assert all(v == ['atmos_reedbed_01'] for v in heard.values()), heard


if __name__ == '__main__':
    fns = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f'  PASS  {fn.__name__}')
        except Exception as e:                                   # noqa: BLE001
            failed += 1
            print(f'  FAIL  {fn.__name__}: {e!r}')
    print(f'\n{len(fns) - failed}/{len(fns)} passed')
    raise SystemExit(1 if failed else 0)
