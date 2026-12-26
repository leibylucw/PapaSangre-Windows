# Papa Sangre on iOS

The same engine as the Windows and Mac builds, in a native app. For iPhone and
iPad, iOS 15 or later.

**This has not been run on a device yet.** Xcode builds it, and the Python side
is tested, by `tests/test_ios.py`, against a stand-in for the app. How it
behaves on a phone, VoiceOver included, is still to be found out:
`docs/IOS_PORT.md` has a list of what to check, and how the port was made.

## Building

On a Mac, with Xcode:

    brew install cmake xcodegen uv
    uv run python tools/build_ios.py --project

That ends with `ios/PapaSangre.xcodeproj`. Open it, choose your team under
*Signing & Capabilities*, and run it on your phone. If Xcode says the bundle
identifier is taken, change it to one of your own.

Without `--project` it carries on to `Run/Papa Sangre.ipa`, unsigned.

**Without a Mac**, push this branch to a repository of yours on GitHub. The
*iOS* workflow builds the same `.ipa` and leaves it under *Artifacts* on the
run's page. It takes most of an hour.

## Installing the .ipa

A phone will not install an unsigned app as it is: a sideloading tool such as
Sideloadly or AltStore signs it with your Apple ID, from Windows too. With
Sideloadly:

1. Connect the phone by USB, and choose *Trust* if it asks.
2. Open the `.ipa` in Sideloadly, enter your Apple ID and start.
3. On the phone, trust your Apple ID in *Settings*, *General*, *VPN & Device
   Management*.
4. On iOS 16 or later, turn on *Settings*, *Privacy & Security*, *Developer
   Mode*. It may only appear once the app is installed, and restarts the phone.

With a free Apple ID that lasts seven days before it has to be renewed.

## Controls

| | |
|---|---|
| Bottom left, bottom right | your feet. A foot lands when you lift your thumb |
| Drag left or right above them | turn. The whole width of the screen is a quarter turn |
| Tap twice above them, or *Skip* | skip narration |
| Tap three times above them, or *Pause* | pause menu |
| *Timer*, *Time* | start or stop the timer, and say it |

With VoiceOver on, leave it on. The play area passes your touches straight
through, and the buttons and menus work like those of any app. A two-finger
double tap pauses, and in the pause menu resumes; a two-finger scrub goes back.

Controllers work as they do on the other platforms, and can be connected at any
time.

Your save, your settings and `crash.log` are in the Files app, under *On My
iPhone*, *Papa Sangre*.

## How it fits together

    ios/
        project.yml     the Xcode project, for XcodeGen
        Sources/        the app
            PSPython        runs apps/play.py on its own thread, and is the
                            _papasangre_ios module it talks to the app through
            PSGameViewController    the play area and the menus
            PSEvents        touches, waiting for the game to ask for them
            PSSpeech        VoiceOver, or the system voice without it
            PSGamepad       controllers
            PSAppDelegate   the audio session, interruptions, coming and going
        app/            gathered by the build: engine, game data, HRTF
        Frameworks/     fetched and built by the build: Python, OpenAL Soft

On the Python side, `papasangre/input/ios_source.py` turns the app's events into
the actions the keyboard gives everywhere else. pygame, PyAV and numpy are not
used.
