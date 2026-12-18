"""Build Horizon Play for iPhone and iPad (docs/player.md, "iPhone and iPad"): the template "Horizon-Play-iOS.ipa".

    python3 tools/player/ios/build_ipa.py --out Horizon-Play-iOS.ipa --openbios openbios.bin [--jobs N]

Runs on a Mac with Xcode (CMake 3.16+). The IPA is NOT signed: the player signs it on their own device with
AltStore or SideStore (or Sideloadly), which is how an app gets onto an iPhone with no App Store. The core is the same
SwanStation as everywhere (tools/player/build.py pins it) with the cached interpreter instead of the recompiler: iOS
lets no program run code it wrote. The core sits in Frameworks/ as a dylib, loaded the way the macOS app loads its own.
tools/patcher/ipa.py puts the player's disc inside this template. Standard library only.
"""
import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYER = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PLAYER))
sys.path.insert(0, PLAYER)
import build as player_build  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'tools', 'patcher', 'app'))
import make_icons  # noqa: E402

DEPLOY = '14.0'
IOS_FLAGS = ['-DCMAKE_SYSTEM_NAME=iOS', '-DCMAKE_OSX_SYSROOT=iphoneos', '-DCMAKE_OSX_ARCHITECTURES=arm64',
             f'-DCMAKE_OSX_DEPLOYMENT_TARGET={DEPLOY}', '-DCMAKE_XCODE_ATTRIBUTE_CODE_SIGNING_ALLOWED=NO']
IOS_PATCH = os.path.join(PLAYER, 'swanstation-ios.patch')


def ios_cmake(src, build, jobs, *extra):
    run = player_build.run
    run(['cmake', '-S', src, '-B', build, '-DCMAKE_BUILD_TYPE=Release', *IOS_FLAGS, *extra])
    run(['cmake', '--build', build, '--config', 'Release', '--parallel', str(jobs)])


def find_dir(root, name):
    for d, dirs, _ in os.walk(root):
        if name in dirs:
            return os.path.join(d, name)
    raise SystemExit(f'not built: {name} under {root}')


def checkout_core(work):
    """The core's tree: the pinned commit, the wide picture's patch (as every build) and the iOS one (no recompiler)."""
    where = player_build.checkout(*player_build.SWANSTATION, os.path.join(work, 'swanstation-ios'))
    run = player_build.run
    run(['git', 'config', 'core.autocrlf', 'false'], cwd=where)
    run(['git', 'reset', '-q', '--hard', player_build.SWANSTATION[1]], cwd=where)
    run(['git', 'clean', '-fdq'], cwd=where)
    run(['git', 'apply', player_build.WIDE_PATCH], cwd=where)
    run(['git', 'apply', IOS_PATCH], cwd=where)
    return where


def scene_free_sdk(program):
    """iOS kills at launch a program linked with the 27 SDK or later that has no UIScene life cycle, and SDL 2 has none:
    say it was linked with the 26 SDK. An older SDK's mark is left as it is."""
    sdk = subprocess.run(['xcrun', '--sdk', 'iphoneos', '--show-sdk-version'], capture_output=True, text=True,
                         check=True).stdout.strip()
    if int(sdk.split('.')[0]) >= 27:
        player_build.run(['xcrun', 'vtool', '-set-build-version', 'ios', DEPLOY, '26.0', '-replace',
                          '-output', program, program])


def add_icon(app, work):
    """The home screen icon (the one of every platform, make_icons.py), compiled into the app by Xcode's actool."""
    icons = os.path.join(work, 'icons')
    shutil.rmtree(icons, ignore_errors=True)
    iconset = os.path.join(icons, 'Assets.xcassets', 'AppIcon.appiconset')
    os.makedirs(iconset)
    with open(os.path.join(iconset, 'icon.png'), 'wb') as f:
        f.write(make_icons.png(1024, square=True))
    with open(os.path.join(iconset, 'Contents.json'), 'w') as f:
        json.dump({'images': [{'filename': 'icon.png', 'idiom': 'universal', 'platform': 'ios', 'size': '1024x1024'}],
                   'info': {'author': 'xcode', 'version': 1}}, f)
    partial = os.path.join(icons, 'icon.plist')
    player_build.run(['xcrun', 'actool', os.path.join(icons, 'Assets.xcassets'), '--compile', app, '--platform', 'iphoneos',
                      '--minimum-deployment-target', DEPLOY, '--target-device', 'iphone', '--target-device', 'ipad',
                      '--app-icon', 'AppIcon', '--output-partial-info-plist', partial])
    info = os.path.join(app, 'Info.plist')
    with open(info, 'rb') as f:
        plist = plistlib.load(f)
    with open(partial, 'rb') as f:
        plist.update(plistlib.load(f))
    with open(info, 'wb') as f:
        plistlib.dump(plist, f)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=os.path.join(REPO, 'build', 'player', 'Horizon-Play-iOS.ipa'))
    ap.add_argument('--work', default=os.path.join(REPO, 'build', 'player', 'ios'))
    ap.add_argument('--openbios', required=True, help='an OpenBIOS image (build.py --openbios-only builds it on Linux)')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 4)
    ap.add_argument('--version')
    ap.add_argument('--repository')
    ap.add_argument('--online-url', default=player_build.ONLINE_URL,
                    help=f'online battles server URL (default: {player_build.ONLINE_URL}; "none" to disable)')
    a = ap.parse_args()
    if sys.platform != 'darwin':
        raise SystemExit('the iOS app is built on a Mac with Xcode')
    work, out = os.path.abspath(a.work), os.path.abspath(a.out)
    os.makedirs(work, exist_ok=True)
    ver = a.version or subprocess.run([sys.executable, os.path.join(REPO, 'tools', 'version.py'), 'version'],
                                      capture_output=True, text=True).stdout.strip() or '0.0.0'
    repo = a.repository or os.environ.get('GITHUB_REPOSITORY') or player_build.origin_repository() or ''
    if repo == 'none':
        repo = ''

    host = os.path.join(work, 'host')
    import re
    bundle = re.match(r'\d+(?:\.\d+){0,2}', ver.lstrip('v'))   # iOS wants digits and dots only (no -dev.1+hash)
    online_url = '' if a.online_url == 'none' else a.online_url
    ios_cmake(PLAYER, host, a.jobs, f'-DHORIZON_VERSION={ver.lstrip("v")}', f'-DHORIZON_REPOSITORY={repo}',
              f'-DHORIZON_BUNDLE_VERSION={bundle.group(0) if bundle else "0.0.0"}',
              f'-DHORIZON_ONLINE_URL={online_url}')
    app_src = find_dir(host, 'horizon-play.app')

    sw = checkout_core(work)
    core_build = os.path.join(work, 'core')
    ios_cmake(sw, core_build, a.jobs, '-DCMAKE_SYSTEM_PROCESSOR=arm64')
    core = player_build.find(core_build, {'swanstation_libretro.dylib'})

    # Payload/Horizon Play.app: the program (renamed to the app's name below), Frameworks/ the core, system/ the BIOS
    stage = os.path.join(work, 'stage')
    shutil.rmtree(stage, ignore_errors=True)
    app = os.path.join(stage, 'Payload', 'Horizon Play.app')
    shutil.copytree(app_src, app, symlinks=True)
    scene_free_sdk(os.path.join(app, 'horizon-play'))
    add_icon(app, work)
    os.makedirs(os.path.join(app, 'Frameworks'), exist_ok=True)
    shutil.copy2(core, os.path.join(app, 'Frameworks', 'swanstation_libretro.dylib'))
    os.makedirs(os.path.join(app, 'system'), exist_ok=True)
    shutil.copy2(a.openbios, os.path.join(app, 'system', 'openbios.bin'))
    lic = os.path.join(app, 'licenses')
    os.makedirs(lic, exist_ok=True)
    shutil.copy2(os.path.join(PLAYER, 'NOTICE.txt'), os.path.join(app, 'NOTICE.txt'))
    sw_license = os.path.join(sw, 'LICENSE')
    if os.path.exists(sw_license):
        shutil.copy2(sw_license, os.path.join(lic, 'SwanStation-GPL-3.0.txt'))
    bios_license = os.path.join(os.path.dirname(os.path.abspath(a.openbios)), 'OpenBIOS-MIT.txt')
    if os.path.exists(bios_license):
        shutil.copy2(bios_license, os.path.join(lic, 'OpenBIOS-MIT.txt'))
    shutil.copy2(player_build.find(os.path.join(host, '_deps'), {'LICENSE.txt'}), os.path.join(lic, 'SDL2-zlib.txt'))
    shutil.copy2(os.path.join(host, '_deps', 'zstd-src', 'LICENSE'), os.path.join(lic, 'zstd-BSD.txt'))
    shutil.copy2(os.path.join(REPO, 'LICENSE'), os.path.join(lic, 'Horizon-MIT.txt'))

    # an unsigned IPA: the player's tool signs it. (An ad hoc signature would only be replaced.)
    for d, _, files in os.walk(app):
        for f in files:
            if f == 'CodeResources':
                os.remove(os.path.join(d, f))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out):
        os.remove(out)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for d, _, files in os.walk(stage):
            for f in sorted(files):
                p = os.path.join(d, f)
                info = zipfile.ZipInfo.from_file(p, os.path.relpath(p, stage))
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(p, 'rb') as fh:
                    z.writestr(info, fh.read())
    print(f'Horizon Play for iOS: {out}')


if __name__ == '__main__':
    main()
