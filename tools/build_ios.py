"""Build the iOS app.

    python tools/build_ios.py              Run/Papa Sangre.ipa, unsigned
    python tools/build_ios.py --project    stop at ios/PapaSangre.xcodeproj
    python tools/build_ios.py --simulator  build for the simulator instead
    python tools/build_ios.py --stage      only gather ios/app, on any platform

Only a Mac can do more than ``--stage``: it needs Xcode, CMake and XcodeGen
(``brew install cmake xcodegen``).  Without a Mac, the *iOS* workflow on GitHub
runs this and keeps the .ipa.  See ``ios/README.md`` for installing it.

Two things are fetched, by exact version and checksum, into ``ios/Frameworks``:
BeeWare's build of CPython for iOS, and OpenAL Soft's source, which is the
release the other platforms ship, built here for the phone.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

IOS = os.path.join(ROOT, 'ios')
APP = os.path.join(IOS, 'app')
FRAMEWORKS = os.path.join(IOS, 'Frameworks')
WORK = os.path.join(ROOT, 'build', 'ios')
IPA = os.path.join(ROOT, 'Run', 'Papa Sangre.ipa')

MIN_IOS = '15.0'

PYTHON = ('https://github.com/beeware/Python-Apple-support/releases/download/'
          '3.14-b16/Python-3.14-iOS-support.b16.tar.gz',
          '6325ff19b7ec06d0d90b882903d24000ff6935f1e8936674a100c6115cca26f2')
OPENAL_VERSION = '1.25.2'
OPENAL = ('https://github.com/kcat/openal-soft/archive/refs/tags/'
          f'{OPENAL_VERSION}.tar.gz',
          'fb27e5839aa11f0e5b9d33756965291fad5d6909ab928ea1f796f4a1a6877894')

#: 50 MB of the standard library is its own tests and a desktop's tools.
UNUSED_STDLIB = ('test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip',
                 'pydoc_data', 'lib2to3', 'turtle.py')


def run(*args: str, **kwargs) -> None:
    print('    $', ' '.join(args))
    subprocess.run(args, check=True, **kwargs)


def stage() -> None:
    """Everything the app carries: the engine, the game data and the HRTF.

    Laid out like the repository, because ``paths.resource_root`` finds things
    from where the package is.
    """
    from tools.build_exes import (ALL_LEVELS, prepare_hrtf,     # noqa: PLC0415
                                  prepare_level_data)
    prepare_level_data(ALL_LEVELS)
    hrtf = prepare_hrtf()
    if os.path.isdir(APP):
        shutil.rmtree(APP)
    shutil.copytree(os.path.join(ROOT, 'papasangre'),
                    os.path.join(APP, 'papasangre'),
                    ignore=shutil.ignore_patterns('__pycache__'))
    os.makedirs(os.path.join(APP, 'apps'))
    shutil.copy2(os.path.join(ROOT, 'apps', 'play.py'),
                 os.path.join(APP, 'apps'))
    shutil.copytree(os.path.join(ROOT, 'build', 'leveldata'),
                    os.path.join(APP, 'gamedata'))
    os.makedirs(os.path.join(APP, 'hrtf'))
    shutil.copy2(hrtf, os.path.join(APP, 'hrtf'))
    print(f'    staged {APP}')


def fetch(url: str, sha256: str) -> str:
    """Download once, and refuse anything but the pinned file."""
    path = os.path.join(WORK, os.path.basename(url))
    if not os.path.exists(path):
        os.makedirs(WORK, exist_ok=True)
        print(f'    fetching {url}')
        urllib.request.urlretrieve(url, path + '.part')
        os.replace(path + '.part', path)
    with open(path, 'rb') as fh:
        got = hashlib.file_digest(fh, 'sha256').hexdigest()
    if got != sha256:
        os.remove(path)
        raise SystemExit(f'{url}\n  is not the file expected: sha256 {got}')
    return path


def python_framework() -> None:
    target = os.path.join(FRAMEWORKS, 'Python.xcframework')
    if os.path.isdir(target):
        return
    unpacked = os.path.join(WORK, 'python')
    shutil.rmtree(unpacked, ignore_errors=True)
    with tarfile.open(fetch(*PYTHON)) as tar:
        tar.extractall(unpacked, filter='tar')
    lib = os.path.join(unpacked, 'Python.xcframework', 'lib', 'python3.14')
    for name in UNUSED_STDLIB:
        path = os.path.join(lib, name)
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)
    os.makedirs(FRAMEWORKS, exist_ok=True)
    shutil.move(os.path.join(unpacked, 'Python.xcframework'), target)


def openal_framework() -> None:
    """OpenAL Soft for the phone and the simulator, as one xcframework.

    A framework rather than linked in, both because iOS will not load a bare
    dylib and because its licence, the LGPL, asks that it stay replaceable.
    """
    target = os.path.join(FRAMEWORKS, 'soft_oal.xcframework')
    if os.path.isdir(target):
        return
    source = os.path.join(WORK, f'openal-soft-{OPENAL_VERSION}')
    if not os.path.isdir(source):
        with tarfile.open(fetch(*OPENAL)) as tar:
            tar.extractall(WORK, filter='tar')
    args = ['xcodebuild', '-create-xcframework']
    for sdk, platform in (('iphoneos', 'iPhoneOS'),
                          ('iphonesimulator', 'iPhoneSimulator')):
        build = os.path.join(WORK, f'openal-{sdk}')
        run('cmake', '-S', source, '-B', build, '-G', 'Unix Makefiles',
            '-DCMAKE_BUILD_TYPE=Release',
            '-DCMAKE_SYSTEM_NAME=iOS',
            f'-DCMAKE_OSX_SYSROOT={sdk}',
            '-DCMAKE_OSX_ARCHITECTURES=arm64',
            f'-DCMAKE_OSX_DEPLOYMENT_TARGET={MIN_IOS}',
            '-DALSOFT_REQUIRE_COREAUDIO=ON',
            # Only ever the game's own HRTF: see AudioEngine.open.
            '-DALSOFT_EMBED_HRTF_DATA=OFF',
            '-DALSOFT_UTILS=OFF', '-DALSOFT_EXAMPLES=OFF',
            '-DALSOFT_TESTS=OFF', '-DALSOFT_INSTALL=OFF')
        run('cmake', '--build', build, '--parallel')
        framework = os.path.join(build, 'soft_oal.framework')
        shutil.rmtree(framework, ignore_errors=True)
        os.makedirs(framework)
        binary = os.path.join(framework, 'soft_oal')
        shutil.copyfile(os.path.join(build, 'libopenal.dylib'), binary)
        os.chmod(binary, 0o755)
        run('install_name_tool', '-id',
            '@rpath/soft_oal.framework/soft_oal', binary)
        with open(os.path.join(framework, 'Info.plist'), 'wb') as fh:
            plistlib.dump({'CFBundleExecutable': 'soft_oal',
                           'CFBundleIdentifier': 'org.openal-soft.soft-oal',
                           'CFBundleInfoDictionaryVersion': '6.0',
                           'CFBundleName': 'soft_oal',
                           'CFBundlePackageType': 'FMWK',
                           'CFBundleShortVersionString': OPENAL_VERSION,
                           'CFBundleVersion': OPENAL_VERSION,
                           'CFBundleSupportedPlatforms': [platform],
                           'MinimumOSVersion': MIN_IOS}, fh)
        args += ['-framework', framework]
    os.makedirs(FRAMEWORKS, exist_ok=True)
    run(*args, '-output', target)


def project() -> None:
    from tools.build_exes import version                        # noqa: PLC0415
    run('xcodegen', 'generate', cwd=IOS,
        env={**os.environ, 'PAPA_VERSION': version()})


def build(simulator: bool) -> str:
    """Compile without signing: whoever installs it signs it as themselves."""
    sdk = 'iphonesimulator' if simulator else 'iphoneos'
    derived = os.path.join(WORK, 'derived')
    run('xcodebuild', '-project', os.path.join(IOS, 'PapaSangre.xcodeproj'),
        '-scheme', 'PapaSangre', '-configuration', 'Release', '-sdk', sdk,
        '-destination', 'generic/platform=iOS'
        + (' Simulator' if simulator else ''),
        '-derivedDataPath', derived,
        # The simulator insists on a signature, but any will do.
        *(['CODE_SIGN_IDENTITY=-'] if simulator
          else ['CODE_SIGNING_ALLOWED=NO']),
        'build')
    return os.path.join(derived, 'Build', 'Products', f'Release-{sdk}',
                        'PapaSangre.app')


def pack(app: str) -> None:
    """An .ipa is a zip of a folder called Payload."""
    payload = os.path.join(WORK, 'ipa', 'Payload')
    shutil.rmtree(os.path.dirname(payload), ignore_errors=True)
    os.makedirs(payload)
    run('ditto', app, os.path.join(payload, os.path.basename(app)))
    if os.path.exists(IPA):
        os.remove(IPA)
    run('zip', '-qry', IPA, 'Payload', cwd=os.path.dirname(payload))
    print(f'    {IPA}  ({os.path.getsize(IPA) / 1e6:.0f} MB)')


def main() -> int:
    parser = argparse.ArgumentParser(description='Build the iOS app.')
    how = parser.add_mutually_exclusive_group()
    how.add_argument('--stage', action='store_true')
    how.add_argument('--project', action='store_true')
    how.add_argument('--simulator', action='store_true')
    args = parser.parse_args()

    if not args.stage:
        if sys.platform != 'darwin':
            raise SystemExit('Building for iOS takes a Mac. Without one, use '
                             'the iOS workflow on GitHub: see ios/README.md.')
        for tool in ('xcodebuild', 'cmake', 'xcodegen'):
            if not shutil.which(tool):
                raise SystemExit(f'{tool} is not installed: see ios/README.md.')
    stage()
    if args.stage:
        return 0
    python_framework()
    openal_framework()
    project()
    if args.project:
        print(f'    open {os.path.join(IOS, "PapaSangre.xcodeproj")}')
        return 0
    app = build(args.simulator)
    if args.simulator:
        print(f'    {app}')
    else:
        pack(app)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
