# The iOS port: what was done, and why

A record of how Papa Sangre got back onto the iPhone, for whoever works on it
next. To build it, install it or play it, read [`ios/README.md`](../ios/README.md).
For where it differs from the 2010 original, see section 4d of
[`DIVERGENCES.md`](../DIVERGENCES.md).

## Where it stands

As of 26 December 2026, on the `ios-port` branch, which starts from `luke`:

| | |
|---|---|
| Compiles with Xcode | yes, Xcode 16.4 on GitHub's `macos-15` |
| Produces an `.ipa` | yes, 78 MB, unsigned, for iOS 15 and later |
| Python side tested | yes, 14 tests against a stand-in for the app |
| **Run on an iPhone or in the simulator** | **not yet** |

So touch, VoiceOver, sound and controllers on a real phone are all unproven.
[What to check first](#what-to-check-first-on-a-phone) lists them.

## The approach

The game was not rewritten. The phone runs the same Python engine as Windows
and macOS, inside a small native app written in Objective-C. A change to a
monster, a level or the walking rules reaches all three platforms at once.

    main thread                          the game's thread
    -----------                          -----------------
    UIKit app (ios/Sources)              CPython 3.14
      touches, menus, VoiceOver   --->     apps/play.py, papasangre/
      controllers, audio session  <---     OpenAL Soft, the game's own HRTF
                       _papasangre_ios

What the desktop builds get from libraries, the phone gets from elsewhere:

| job | Windows and macOS | iOS |
|---|---|---|
| Python | packaged with the game | CPython 3.14, from BeeWare's Python-Apple-support |
| Input and frame clock | pygame | UIKit and GameController, through `ios_source.py` |
| AAC decoding | PyAV and numpy | Apple's decoder |
| 3D sound | OpenAL Soft | OpenAL Soft 1.25.2, built as a framework |
| Speech | NVDA, SAPI or VoiceOver | VoiceOver, or the system voice without it |
| Save, settings, `crash.log` | the port's usual folders | the app's Documents folder, visible in Files |

## The bridge

Python and the app meet in one built-in module, `_papasangre_ios`, defined in
`ios/Sources/PSPython.m`:

| function | |
|---|---|
| `events()` | everything that has happened since the last call |
| `say(text, interrupt)`, `stop_speaking()` | speech |
| `show_menu(serial, title, rows, index)` | put a menu on the screen |
| `update_menu(serial, rows, index)`, `hide_menu()` | change it, or take it away |
| `decode(path, mono)` | a sound file as 16-bit samples, channels and rate |
| `mono_audio()` | whether the phone is mixing both ears together |
| `bundle_path()`, `documents_path()` | where things are |

Each event is `(kind, name, value, age)`:

| kind | what happened |
|---|---|
| `foot` | a foot landed |
| `swipe` | a drag, as a fraction of the screen's width |
| `action` | a named action, such as `pause` or `skip` |
| `row`, `less`, `more` | a menu row was chosen or adjusted; the name is the menu's serial |
| `button`, `stick`, `pad` | a controller button, its right stick, or its coming and going |
| `audio` | iOS took the sound away (0) or gave it back (1) |

Three rules hold it together:

- **Events carry their age.** The time between footsteps is the game, so a step
  is timed from the touch, not from when Python got round to asking.
- **The game never waits for the screen.** Anything that touches UIKit is sent
  to the main thread and left to happen.
- **Menus are numbered.** A touch meant for the last menu cannot choose a row
  in the next one.

## Decisions worth knowing

**The controls are the original's.** They were recovered from its arm64 binary.
Dragging the full width of the screen is a quarter turn, a foot lands when the
thumb lifts, two taps skip and three pause. The addresses are in
`DIVERGENCES.md`, section 4d.

**VoiceOver stays on.** The original had you switch it off. Here the play area
is a single direct-touch element, so touches go straight to the game, and the
menus are ordinary lists that VoiceOver reads itself. On iOS 17 and later the
play area is also set to be silent on touch.

**Announcements wait for the screen to settle.** VoiceOver drops one that
arrives while it is moving to a new screen, so speech is held for up to 0.7
seconds after a change. That figure is a judgement, and may need tuning by ear.

**It pauses when you are taken away:** a call, leaving the app, headphones
unplugged, or a controller disconnecting. The OpenAL device is paused for calls
and in the background, and resumed when the app is active again.

**No Quit and no Keys.** iPhone apps are not quit from inside and there are no
keys to rebind, so neither menu row is shown.

**OpenAL Soft is a separate framework.** iOS will not load a bare dylib, and
the LGPL asks that the library stay replaceable.

## What changed in the shared code

Windows and macOS run these files too, so they are the ones to look at if
something changes there.

| file | change |
|---|---|
| `apps/play.py` | picks its input and clock by platform; `run_menu` split so a menu can be a native one; keys help and spoken introduction moved into functions |
| `papasangre/util/host.py` | `IOS`, `CAN_QUIT`, `HAS_KEYBOARD` |
| `papasangre/util/paths.py` | Documents folder, and where OpenAL is on iOS |
| `papasangre/util/sysaudio.py`, `console.py` | mono audio warning; no window to hold open |
| `papasangre/accessibility/speech.py` | `IosSpeech` |
| `papasangre/audio/loader.py` | on iOS, decodes through the app |
| `papasangre/audio/engine.py` | `suspend` and `wake`; an unused numpy import removed |
| `papasangre/input/pygame_source.py` | `swipe()`, always zero; `close()` now shuts down pygame |
| `papasangre/shell/menu.py` | leaves out the rows iOS has no use for |

New: `ios/`, `papasangre/input/ios_source.py`, `tools/build_ios.py`,
`tests/test_ios.py` and `.github/workflows/ios.yml`.

## How it is built

`tools/build_ios.py` does the following, on a Mac or on GitHub's:

1. Gathers the engine, level data and HRTF into `ios/app`.
2. Downloads CPython and OpenAL Soft's source, at fixed versions with checksums.
3. Builds OpenAL Soft for the phone and the simulator.
4. Generates the Xcode project from `ios/project.yml`, with XcodeGen.
5. Compiles without signing, and packs `Run/Papa Sangre.ipa`.

Only the first step works on Windows, with `--stage`. The *iOS* workflow runs
the whole thing on every push to `ios-port`, or when started by hand.

### The builds so far

| | result |
|---|---|
| First, attempt 1 | never started: GitHub had no Mac free, and gave up after 15 minutes |
| First, attempt 2 | compiled, then lost the app. `test_the_clock_waits_and_measures` failed, and the tests ran before the upload |
| Second | passed in 47 minutes, and the `.ipa` was kept |

The clock test had allowed 20 waits of 10 ms a fixed total, and the busy Mac
took 1005 ms. It now compares the clock with the time that really passed. The
workflow uploads the app before it runs the tests, so a failing test cannot
lose it again.

- "The job was not acquired by Runner" means GitHub had no Mac. Run it again.
- The workflow stops at 60 minutes, not far above the 47 that build took.

## What has been tested

- `tests/test_ios.py`: 14 of 14 pass, on Windows and on GitHub's Mac. One plays
  a scripted session through the real `play.main`, with the app faked.
- The whole suite, on Windows, after the port was written: 393 passed and 2
  failed. The same two failed before the port:
  `test_decoded_audio_matches_the_original_bit_for_bit` and
  `test_rendered_binaural_cues_are_physically_correct`, in `tests/test_audio.py`.
- The desktop game still loaded a level (`ps1_2`) and exited cleanly on Windows,
  without real sound or a window. It has not been rerun on macOS.
- The downloaded `.ipa` is intact, and has the game, Python and OpenAL Soft in it.

None of this exercises the native half, `ios/Sources`, beyond compiling it.

## What to check first on a phone

1. It opens and reaches the main menu.
2. VoiceOver reads the menus, and announcements are not cut off.
3. In play, touches reach the game at once with VoiceOver on, and without it.
4. Sound plays, keeps to the correct ears, and does not crackle.
5. Walking, turning, skipping and pausing all work.
6. Sound comes back after a call, after Siri, and after leaving the app.
7. Unplugging the headphones pauses.
8. A controller works, including when connected during play.
9. The save survives closing the app.

If Python crashes, the error is spoken and written to `crash.log`, in the Files
app under *On My iPhone*, *Papa Sangre*. If the app itself crashes, the report is
in Settings, *Privacy & Security*, *Analytics & Improvements*, *Analytics Data*.
