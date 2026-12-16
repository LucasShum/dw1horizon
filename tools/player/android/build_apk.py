"""Build Horizon Play for Android (docs/player.md): one APK for arm64 phones and handhelds.

    python3 tools/player/android/build_apk.py --out Horizon-Play.apk [--openbios openbios.bin]

Needs ANDROID_HOME (platform android-35, build-tools 35.0.0) and an NDK (ANDROID_NDK_HOME, or the newest under
ANDROID_HOME/ndk), a JDK 17, CMake and Ninja; OpenBIOS needs mipsel-linux-gnu-gcc unless --openbios is given. No Gradle:
the APK is put together with the SDK's own tools (aapt2, javac, d8, zipalign, apksigner).

Signing: by default with the project's shared key (tools/patcher/android-key.json, the key the patcher's apk.py signs
every APK with), so this template, and every APK the patcher makes from it, installs over any other and keeps the saves:
the in-place update installs the next release's template over the running app. HORIZON_KEYSTORE (a .jks/.p12 file),
HORIZON_KEYSTORE_PASS and HORIZON_KEY_ALIAS sign with another key instead (an APK that cannot update the shared one).
"""
import argparse
import glob
import math
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYER = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PLAYER))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


player_build = _load('player_build', os.path.join(PLAYER, 'build.py'))      # the pinned sources
patcher_apk = _load('patcher_apk', os.path.join(REPO, 'tools', 'patcher', 'apk.py'))                  # the shared key
make_icons = _load('make_icons', os.path.join(REPO, 'tools', 'patcher', 'app', 'make_icons.py'))

ABI, MIN_SDK, TARGET_SDK, BUILD_TOOLS = 'arm64-v8a', 24, 35, '35.0.0'
ICONS = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}
run = player_build.run


def sdk_paths():
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    if not sdk:
        raise SystemExit('set ANDROID_HOME to the Android SDK')
    ndk = os.environ.get('ANDROID_NDK_HOME') or os.environ.get('ANDROID_NDK_LATEST_HOME')
    if not ndk:
        found = sorted(glob.glob(os.path.join(sdk, 'ndk', '*')))
        if not found:
            raise SystemExit('no NDK: set ANDROID_NDK_HOME')
        ndk = found[-1]
    tools = os.path.join(sdk, 'build-tools', BUILD_TOOLS)
    jar = os.path.join(sdk, 'platforms', f'android-{TARGET_SDK}', 'android.jar')
    for p in (tools, jar):
        if not os.path.exists(p):
            raise SystemExit(f'missing {p} (sdkmanager "build-tools;{BUILD_TOOLS}" "platforms;android-{TARGET_SDK}")')
    return ndk, tools, jar


def origin_repository():
    """OWNER/NAME of this checkout's GitHub origin, or None."""
    try:
        url = subprocess.run(['git', 'remote', 'get-url', 'origin'], cwd=REPO, capture_output=True, text=True,
                             timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$', url)
    return m.group(1) if m else None


def ndk_cmake(ndk, src, build, jobs, *extra):
    run(['cmake', '-S', src, '-B', build, '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
         f'-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake', f'-DANDROID_ABI={ABI}',
         f'-DANDROID_PLATFORM=android-{MIN_SDK}', '-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-z,max-page-size=16384', *extra])
    run(['cmake', '--build', build, '--parallel', str(jobs)])


def _factor(n, e, d):
    """p, q of an RSA modulus from its exponents (the key file keeps only n, e and d)."""
    k = e * d - 1
    t, s = k, 0
    while t % 2 == 0:
        t, s = t // 2, s + 1
    for g in range(2, 100):
        x = pow(g, t, n)
        for _ in range(s):
            y = pow(x, 2, n)
            if y == 1 and x not in (1, n - 1):
                p = math.gcd(x - 1, n)
                return p, n // p
            x = y
    raise SystemExit('android-key.json: cannot factor the modulus')


def shared_key_files(work):
    """tools/patcher/android-key.json as the PKCS#8 key and DER certificate apksigner takes (--key, --cert)."""
    key = patcher_apk.load_key(patcher_apk.SHARED_KEY)
    n, e, d = key['n'], key['e'], key['d']
    p, q = _factor(n, e, d)
    if p < q:
        p, q = q, p
    i, der = patcher_apk._int, patcher_apk._der
    rsa = patcher_apk._seq(i(0), i(n), i(e), i(d), i(p), i(q), i(d % (p - 1)), i(d % (q - 1)), i(pow(q, -1, p)))
    pk8 = patcher_apk._seq(i(0), patcher_apk._RSA_ALG, der(0x04, rsa))
    paths = os.path.join(work, 'shared-key.pk8'), os.path.join(work, 'shared-cert.der')
    for path, data in zip(paths, (pk8, key['cert'])):
        with open(path, 'wb') as f:
            f.write(data)
    return paths


def version_code(ver):
    """X.Y.Z[-dev.N]: later builds get larger codes, so each one installs over the one before."""
    m = re.match(r'(\d+)\.(\d+)\.(\d+)(?:-dev\.(\d+))?', ver)
    x, y, z, n = (int(g or 0) for g in m.groups()) if m else (0, 0, 0, 0)
    return ((x * 100 + y) * 100 + z) * 1000 + min(n, 999)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=os.path.join(REPO, 'build', 'player', 'Horizon-Play.apk'))
    ap.add_argument('--work', default=os.path.join(REPO, 'build', 'player', 'android'))
    ap.add_argument('--openbios', help='an OpenBIOS image to use instead of building it')
    ap.add_argument('--version', help='the version name (default: tools/version.py)')
    ap.add_argument('--repository', help='OWNER/NAME whose GitHub releases the app checks for a newer version '
                    '(default: GITHUB_REPOSITORY, else the checkout\'s origin; none: no check)')
    ap.add_argument('--update-base', help='TEST BUILDS ONLY: the folder URL the app updates from instead of the GitHub '
                    'releases (horizon-update.txt and every asset). Never given for a release.')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()
    ndk, tools, jar = sdk_paths()
    work, out = os.path.abspath(a.work), os.path.abspath(a.out)
    os.makedirs(work, exist_ok=True)
    ver = a.version or (subprocess.run([sys.executable, os.path.join(REPO, 'tools', 'version.py'), 'version'],
                                       capture_output=True, text=True).stdout.strip() or '0.0.0')
    ver = ver.lstrip('v')

    # native: the core, the host (libmain.so) and SDL (libSDL2.so)
    bios = a.openbios or player_build.build_openbios(work, a.jobs)
    sw = player_build.checkout_swanstation(work)
    ndk_cmake(ndk, sw, os.path.join(work, 'core'), a.jobs)
    core = player_build.find(os.path.join(work, 'core'), {'swanstation_libretro_android.so'})
    host = os.path.join(work, 'host')
    ndk_cmake(ndk, PLAYER, host, a.jobs, f'-DHORIZON_VERSION={ver}', f'-DHORIZON_ONLINE_URL={player_build.ONLINE_URL}')
    player_build.check_online(host, player_build.ONLINE_URL)
    libs = {'libmain.so': player_build.find(host, {'libmain.so'}),
            'libSDL2.so': player_build.find(host, {'libSDL2.so'}),
            # the in-place update's native part (update_android.c), loaded by UpdateActivity in the app's main process
            'libhorizonupd.so': player_build.find(host, {'libhorizonupd.so'}),
            # the package manager only installs lib*.so; the host dlopens this name
            'libswanstation_libretro_android.so': core}
    strip = glob.glob(os.path.join(ndk, 'toolchains', 'llvm', 'prebuilt', '*', 'bin', 'llvm-strip'))[0]

    # resources: ours, the launcher icon, the licences as assets
    stage = os.path.join(work, 'stage')
    shutil.rmtree(stage, ignore_errors=True)
    res, assets = os.path.join(stage, 'res'), os.path.join(stage, 'assets')
    shutil.copytree(os.path.join(HERE, 'res'), res)
    for dpi, size in ICONS.items():
        os.makedirs(os.path.join(res, f'mipmap-{dpi}'))
        with open(os.path.join(res, f'mipmap-{dpi}', 'ic_launcher.png'), 'wb') as f:
            f.write(make_icons.png(size))
    os.makedirs(os.path.join(assets, 'licenses'))
    shutil.copy2(bios, os.path.join(assets, 'openbios.bin'))
    shutil.copy2(os.path.join(PLAYER, 'NOTICE.txt'), os.path.join(assets, 'NOTICE.txt'))
    repo = a.repository or os.environ.get('GITHUB_REPOSITORY') or origin_repository()
    if repo:   # HorizonActivity.checkVersion: a newer release is shown in the menu
        with open(os.path.join(assets, 'releases.txt'), 'w') as f:
            f.write(repo + '\n')
    if a.update_base:
        with open(os.path.join(assets, 'update-base.txt'), 'w') as f:
            f.write(a.update_base + '\n')
    licences = {'SwanStation-GPL-3.0.txt': os.path.join(sw, 'LICENSE'),
                'OpenBIOS-MIT.txt': os.path.join(work, 'nugget', 'LICENSE') if not a.openbios else
                os.path.join(os.path.dirname(os.path.abspath(a.openbios)), 'OpenBIOS-MIT.txt'),
                'SDL2-zlib.txt': player_build.find(os.path.join(host, '_deps'), {'LICENSE.txt'}),
                'zstd-BSD.txt': os.path.join(host, '_deps', 'zstd-src', 'LICENSE'),   # the updater's decoder
                'mbedTLS-Apache-2.0.txt': os.path.join(host, '_deps', 'mbedtls-src', 'LICENSE'),   # online battles' TLS
                'Horizon-MIT.txt': os.path.join(REPO, 'LICENSE')}
    for name, path in licences.items():
        if os.path.exists(path):
            shutil.copy2(path, os.path.join(assets, 'licenses', name))
        else:
            print(f'warning: no {name} ({path})')

    manifest = os.path.join(HERE, 'AndroidManifest.xml')
    if a.update_base and a.update_base.startswith('http://'):   # a test server on the LAN or over adb reverse: plain HTTP
        text = open(manifest).read().replace('<application', '<application android:usesCleartextTraffic="true"', 1)
        manifest = os.path.join(stage, 'AndroidManifest.xml')
        with open(manifest, 'w') as f:
            f.write(text)
    aapt2 = os.path.join(tools, 'aapt2')
    flat = os.path.join(stage, 'res.zip')
    run([aapt2, 'compile', '--dir', res, '-o', flat])
    gen, base = os.path.join(stage, 'gen'), os.path.join(stage, 'base.apk')
    run([aapt2, 'link', '-I', jar, '--manifest', manifest, '-A', assets,
         '--min-sdk-version', str(MIN_SDK), '--target-sdk-version', str(TARGET_SDK),
         '--version-code', str(version_code(ver)), '--version-name', ver, '--java', gen, '-o', base, flat])

    # Java: SDL's own activity classes from the SDL source CMake fetched (they match libSDL2.so), then ours
    sdl_java = os.path.join(host, '_deps', 'sdl2-src', 'android-project', 'app', 'src', 'main', 'java')
    sources = [os.path.join(d, f) for root in (sdl_java, os.path.join(HERE, 'java'), gen)
               for d, _, fs in os.walk(root) for f in fs if f.endswith('.java')]
    classes = os.path.join(stage, 'classes')
    run(['javac', '-nowarn', '-Xlint:-options', '-source', '8', '-target', '8', '-encoding', 'UTF-8',
         # core-lambda-stubs: the java.lang.invoke classes lambdas compile against (d8 desugars them)
         '-bootclasspath', os.pathsep.join([jar, os.path.join(tools, 'core-lambda-stubs.jar')]),
         '-classpath', jar, '-d', classes, *sources])
    class_files = [os.path.join(d, f) for d, _, fs in os.walk(classes) for f in fs if f.endswith('.class')]
    dex = os.path.join(stage, 'dex')
    os.makedirs(dex)
    run([os.path.join(tools, 'd8'), '--release', '--min-api', str(MIN_SDK), '--lib', jar, '--output', dex,
         *class_files])

    # the APK: resources + dex + native libraries, aligned and signed
    unsigned = os.path.join(stage, 'unsigned.apk')
    shutil.copy2(base, unsigned)
    with zipfile.ZipFile(unsigned, 'a', zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(dex, 'classes.dex'), 'classes.dex')
        for name, path in libs.items():
            stripped = os.path.join(stage, name)
            run([strip, '--strip-unneeded', '-o', stripped, path])
            z.write(stripped, f'lib/{ABI}/{name}')
    aligned = os.path.join(stage, 'aligned.apk')
    run([os.path.join(tools, 'zipalign'), '-f', '-P', '16', '4', unsigned, aligned])

    ks, pw, alias = (os.environ.get(k) for k in ('HORIZON_KEYSTORE', 'HORIZON_KEYSTORE_PASS', 'HORIZON_KEY_ALIAS'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if ks:
        sign = ['--ks', ks, '--ks-pass', 'env:HORIZON_APK_PASS', '--ks-key-alias', alias]
    else:   # the project's shared key, the one every patcher-made APK has: installs over any of them
        key, cert = shared_key_files(work)
        sign = ['--key', key, '--cert', cert]
    run([os.path.join(tools, 'apksigner'), 'sign', *sign, '--out', out, aligned], env=dict(os.environ, HORIZON_APK_PASS=pw or ''))
    run([os.path.join(tools, 'apksigner'), 'verify', out])
    print(f'Horizon Play {ver} for Android: {out} ({os.path.getsize(out) // 1024} KB)')


if __name__ == '__main__':
    main()
