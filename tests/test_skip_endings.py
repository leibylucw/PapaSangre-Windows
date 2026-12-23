"""Enter cuts short a level's intro, win and fail narration, and nothing else.

The level data marks nothing but the intros ``skippable``, so these run every
shipped level's real endings and check that skipping one leaves the level in
exactly the state that hearing it out does.
"""

import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))

from papasangre.entities.collectible import Collectible          # noqa: E402
from papasangre.world.level import LEVEL_ENDINGS                 # noqa: E402
from test_level import EXPORTS, build                            # noqa: E402

LONG = 60.0
OUTCOMES = ['dilemmaOutcome_' + '_'.join(bits) for bits in
            ('0', '1', '00', '01', '10', '11', '000', '001', '010', '011',
             '100', '101', '110', '111')]


def _endings(lv):
    return [a.name for a in lv.agents
            if any(t.trigger_type == 'OnSoundEnd'
                   and t.notification_name in LEVEL_ENDINGS
                   for t in a.triggers)]


def _build(stem):
    """The level, with a long sound behind every name its agents mention."""
    _b, _m, _bank, probe = build(stem)
    names = set(OUTCOMES)
    for a in probe.agents:
        names.update(n for n in a.sound_list.split('&') if n)
        names.update(n for n in (getattr(a, 'collect_sound', ''),
                                 getattr(a, 'loop_sound', '')) if n)
    return build(stem, names=sorted(names),
                 durations={n: LONG for n in names})


def _start_ending(bus, lv, name):
    """Shut the level down the way the map does, and start its last line."""
    agent = lv.agent(name)
    if isinstance(agent, Collectible):
        agent.active = True
        agent.collides_with_player()         # its OnCollide shuts the level
    else:
        bus.post('PGE_MESSAGE_ShutDownLevel', {'senderName': 'hog1'})
        bus.post('PGE_MESSAGE_ActivateAgentWithName', {'name': name})
    bus.now = 1.0
    lv.update(1.0)
    assert lv.shutting_down and not lv.finished, name
    return agent


def test_every_win_and_fail_can_be_skipped_and_ends_as_if_heard():
    checked = 0
    for fp in sorted(glob.glob(os.path.join(EXPORTS, 'ps1_*.json'))):
        stem = os.path.splitext(os.path.basename(fp))[0]
        for name in _endings(_build(stem)[3]):
            results = []
            for skipping in (True, False):
                bus, _mi, _bank, lv = _build(stem)
                lv.start(0.0)
                agent = _start_ending(bus, lv, name)
                sound = agent.sound
                assert sound is not None and sound.playing, (stem, name)
                if skipping:
                    assert lv.skip_narration(), (stem, name)
                    assert not sound.playing, (stem, name)
                    assert not lv.skip_narration(), 'and only once'
                    bus.now = 1.1
                else:
                    bus.now = 2.0 + LONG
                lv.update(bus.now)
                assert lv.finished, (stem, name, skipping)
                results.append((lv.next_level, lv.game_complete))
            assert results[0] == results[1], (stem, name)
            checked += 1
    assert checked >= 45, checked


def test_every_level_has_one_skippable_intro_and_nothing_else_mid_level():
    """Before the level shuts down, only the intro answers to skip."""
    levels = 0
    for fp in sorted(glob.glob(os.path.join(EXPORTS, 'ps1_*.json'))):
        stem = os.path.splitext(os.path.basename(fp))[0]
        bus, mi, _bank, lv = _build(stem)
        skippable = [a.name for a in lv.agents
                     if getattr(a, 'skippable', False) or lv.is_opening_line(a)]
        assert len(skippable) == 1, (stem, skippable)
        assert '_Intro' in skippable[0], (stem, skippable)
        lv.start(0.0)
        assert not (mi.player_can_walk or mi.player_can_rotate), stem
        assert lv.skip_narration(), stem
        bus.now = 0.1
        lv.update(0.1)
        assert mi.player_can_walk or mi.player_can_rotate, stem
        assert not lv.finished, stem
        assert not lv.skip_narration(), (stem, 'nothing in play is skippable')
        levels += 1
    assert levels == 26, levels


def test_the_summoner_in_level_1b_is_not_skippable():
    bus, _mi, _bank, lv = _build('ps1_1b')
    lv.start(0.0)
    assert lv.skip_narration()
    for t in (0.1, 15.2):
        bus.now = t
        lv.update(t)
    summoner = lv.agent('FINAL_SWYE_summoner_B')
    assert summoner.sound is not None and summoner.sound.playing
    assert not lv.skip_narration()


def test_the_intro_is_still_skippable():
    _bus, _mi, bank, lv = build()
    lv.start(0.0)
    assert lv.skip_narration()
    assert not bank.sounds['FINAL_ITD_Intro'].playing
    assert not lv.finished


def test_announcing_a_level_does_not_hold_up_the_skip_key():
    """The intro is already playing by then, and no key is read until it returns.

    A 1.2 s sleep here made Enter seem to take a second to skip an intro.
    """
    from types import SimpleNamespace                            # noqa: PLC0415
    from unittest import mock                                    # noqa: PLC0415
    sys.path.insert(0, os.path.join(ROOT, 'apps'))
    import play                                                  # noqa: PLC0415
    from papasangre.core.game import Game                        # noqa: PLC0415

    for fp in sorted(glob.glob(os.path.join(EXPORTS, 'ps1_*.json'))):
        stem = os.path.splitext(os.path.basename(fp))[0]
        game = Game(None, play.bundle_dir(), progress=object())
        game.level_name, game.level = stem, build(stem)[3]
        said = []
        rep = SimpleNamespace(say=said.append, show=lambda *_a: None)
        with mock.patch.object(play.time, 'sleep') as sleep:
            play.announce_level(game, rep, None)
        assert not sleep.called, (stem, sleep.call_args_list)
        assert len(said) == 1, (stem, said)


def test_a_note_picked_up_mid_level_is_not_skippable():
    bus, _mi, _bank, lv = _build('ps1_2')
    lv.start(0.0)
    assert lv.skip_narration()               # the intro
    bus.now = 1.0
    lv.update(1.0)
    note = next(a for a in lv.agents if isinstance(a, Collectible)
                and a.name not in _endings(lv) and a.collect_sound)
    note.active = True
    note.collides_with_player()
    assert note.sound.playing
    assert not lv.skip_narration()
    assert note.sound.playing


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
