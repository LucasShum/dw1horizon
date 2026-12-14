#!/usr/bin/env python3
"""Disc-free Pages assembly; prepared engines/packages still require the local release gates.

See docs/release/releasing.md. Only the standard library is used. Input archives
are data: no bundled Python or shell scripts are executed.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile

import release

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'horizon-package.tar.gz'
ENGINE = 'horizon-engine.tar.gz'
LIMIT = 900 * 1024 * 1024
RAW = {'.bin', '.cue', '.iso', '.img', '.chd', '.ecm', '.pbp', '.str', '.xa', '.vab'}
LOCAL_PATH = re.compile(rb'/home/[a-z_][^/\s"]*/|/var/tmp/|/Users/[A-Za-z][^/\s"]*/|[A-Z]:\\+Users\\+')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def allowed(name):
    p = PurePosixPath(name)
    require(name not in ('', '.') and str(p) == name and not p.is_absolute()
            and '..' not in p.parts and '\\' not in name,
            f'unsafe path: {name}')
    require(p.suffix.lower() not in RAW, f'disc/game file refused: {name}')
    require(not set(p.parts) & {'extracted', 'source-games', '__pycache__', '.git'},
            f'private/scratch path refused: {name}')


def files(folder):
    result = {}
    for p in sorted(folder.rglob('*')):
        require(not p.is_symlink(), f'links are not publishable: {p}')
        if '__pycache__' in p.parts or p.suffix == '.pyc':
            continue
        if p.is_file():
            name = p.relative_to(folder).as_posix()
            allowed(name)
            result[name] = p.read_bytes()
    require(sum(map(len, result.values())) < LIMIT, 'payload exceeds Pages budget')
    return result


def read_archive(path):
    result, total = {}, 0
    with tarfile.open(path, 'r:gz') as archive:
        for member in archive:
            allowed(member.name)
            if member.isdir():
                continue
            require(member.isfile(), f'archive links/special files refused: {member.name}')
            require(member.name not in result, f'duplicate member: {member.name}')
            total += member.size
            require(total < LIMIT, 'archive exceeds size budget')
            result[member.name] = archive.extractfile(member).read()
    return result


def write_archive(path, entries):
    with tarfile.open(path, 'w:gz') as archive:
        for name, data in sorted(entries.items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            member.mode = 0o644
            archive.addfile(member, io.BytesIO(data))


def load(entries, name):
    return json.loads(entries[name])


def validate(package, engine, info):
    for name, data in package.items():
        found = LOCAL_PATH.search(data)
        require(not found, f'local path in package: {name}: {found and found[0].decode("latin-1")}')
    m = load(package, 'manifest.json')
    require(m.get('format') == 3, 'expected format 3 patch package')
    for key in ('version', 'date', 'commit'):
        require(m.get(key) == info[key], f'package {key} differs from tag')
    for name in ('dwpatch.py', 'isowriter.py', 'audit.txt', 'README.md'):
        require(name in package, f'package missing {name}')
    variant = m['variants'][m['default']]
    require(variant['patch'] in package, 'package missing patch')
    require(variant['local'].get('builder') == 'derive', 'expected derive builder')
    recipe = 'tools/derive/recipes/everything.json'
    require(package.get('bundle/' + recipe) == (ROOT / recipe).read_bytes(),
            'package recipe differs from checkout; page languages would be incorrect')
    cur = load(engine, 'current.json')
    version = cur['version']
    require(re.fullmatch('[0-9a-f]{12}', version), 'invalid engine hash')
    require(cur.get('release_version') == info['version'] and
            cur.get('release_date') == info['date'] and cur.get('commit') == info['commit'],
            'engine identity differs from tag')
    require(all(n == 'current.json' or n.startswith(version + '/') for n in engine),
            'engine must contain only current.json and the latest version folder')
    plan_bytes = engine[version + '/plan.json']
    plan = json.loads(plan_bytes)
    require(plan['release']['commit'] == info['commit'] and
            plan['release']['version'] == info['version'], 'plan identity differs from tag')
    require(plan['release']['outputs'] == variant['outputs'], 'plan output pins differ from package')
    hash_input = plan_bytes + b''.join(p['sha1'].encode() for p in plan['packs'])
    require(hashlib.sha1(hash_input).hexdigest()[:12] == version, 'engine hash mismatch')
    expected = {'current.json', version + '/plan.json'}
    expected.update(version + '/packs/' + p['name'] for p in plan['packs'])
    expected.update(version + '/pyodide/' + name for name, _ in plan['pyodide']['files'])
    require(set(engine) == expected, 'unexpected or missing engine files')
    for pack in plan['packs']:
        data = engine[version + '/packs/' + pack['name']]
        require(len(data) == pack['size'] and hashlib.sha1(data).hexdigest() == pack['sha1'],
                'engine pack checksum mismatch')
    for name, size in plan['pyodide']['files']:
        require(len(engine[version + '/pyodide/' + name]) == size, 'runtime size mismatch')
    for row in plan['files']:
        allowed(row[0])
    # The embedded manifest must be the exact package's manifest, not another build.
    import zlib
    embedded = next(row for row in plan['files'] if row[0] == '.release/manifest.json')
    _, pack, offset, stored, size, method = embedded
    data = engine[version + '/packs/' + plan['packs'][pack]['name']][offset:offset + stored]
    require(method in (0, 8), 'unsupported pack compression')
    require(size == len(package['manifest.json']), 'embedded manifest size differs')
    if method == 8:
        data = zlib.decompressobj(-15).decompress(data, size + 1)
    require(len(data) == size and data == package['manifest.json'], 'embedded manifest differs')
    return cur


def page(out):
    require(not out.exists(), f'output must be a new directory: {out}')
    # Copy tracked assets only: never developer clips, caches, tests, or engine tooling.
    names = release.git('ls-files', 'web').splitlines()
    entries = {}
    roots = {'js', 'i18n', 'data', 'content', 'media'}
    top = {'index.html', 'style.css', 'favicon.svg', 'engine-sw.js', 'CNAME'}
    for name in names:
        rel = Path(name).relative_to('web')
        if (len(rel.parts) == 1 and rel.name in top) or rel.parts[0] in roots:
            allowed(rel.as_posix())
            require(not (ROOT / name).is_symlink(), f'linked page asset: {name}')
            entries[rel.as_posix()] = (ROOT / name).read_bytes()
    # Showcase recordings are intentionally absent from the public source.
    # Render those cards as text rather than requesting private/missing media.
    features_key = (Path('content') / 'features.json').as_posix()
    features = json.loads(entries[features_key])
    def available(media):
        for field in ('src', 'poster', 'webm'):
            values = media.get(field, {})
            values = values.values() if isinstance(values, dict) else [values]
            if any(value not in entries for value in values):
                return False
        return True
    for feature in features['features']:
        feature['media'] = [m for m in feature['media'] if available(m)]
    if not any(f['media'] for f in features['features']):
        features.pop('note', None)
    entries[features_key] = (json.dumps(features, ensure_ascii=False) + '\n').encode()
    out.mkdir(parents=True)
    for name, data in entries.items():
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    subprocess.run(['python3', str(ROOT / 'tools/discs.py'), 'web-json',
                    str(out / 'data/discs.json'), '--recipe',
                    str(ROOT / 'tools/derive/recipes/everything.json')], check=True)
    for name in ('LICENSE', 'THIRD-PARTY.md'):
        (out / name).write_bytes((ROOT / name).read_bytes())
    shutil.copytree(ROOT / 'tools/font/japanese-license',
                    out / 'licenses/japanese-font', dirs_exist_ok=True)
    (out / 'licenses').mkdir(exist_ok=True)
    (out / 'licenses/raster.txt').write_bytes((ROOT / 'tools/image-license.txt').read_bytes())
    (out / '.nojekyll').write_text('')


def changelog_entry(version):
    path = ROOT / 'web/content/changelog.json'
    require(path.is_file(), f'missing changelog: web/content/changelog.json (version {version})')
    entries = json.loads(path.read_text())['versions']
    entry = next((entry for entry in entries if entry['version'] == version), None)
    require(entry is not None and isinstance(entry.get('en'), dict),
            f'missing English changelog entry for version {version} in web/content/changelog.json')
    return entry['en']


def release_notes(info, entry):
    text = f"Digimon World: Horizon {info['version']} ({info['date']}, UTC).\n\n"
    for group in ('new', 'changed', 'fixed'):
        if entry.get(group):
            text += f"## {group.capitalize()}\n\n"
            text += ''.join(f'- {bullet}\n' for bullet in entry[group]) + '\n'
    if entry.get('upgrade'):
        text += entry['upgrade'] + '\n\n'
    return (text + 'Apply the attached package to your own discs; see its README.\n\n'
            + f"Source commit: {info['commit']}.\n")


DESKTOP = {'windows': 'Horizon-Patcher-Windows.zip', 'macos': 'Horizon-Patcher-macOS.zip'}
DESKTOP_OPTIONAL = {'linux': 'Horizon-Patcher-Linux-x86_64.tar.gz'}   # older releases have none; not signed


def desktop_apps(folder, package, tag):
    """The desktop apps the page may offer (engine/current.json `desktop`), or None.

    desktop.yml attaches the zips and the Linux tarball to the tag's release and then horizon-desktop.json (their sizes
    and SHA-256, whether they are signed); release.yml downloads them into inputs/desktop/ when they are there. The page
    links to the release's own assets, so they are offered only when every zip is present and matches (the Linux
    tarball is optional: left out alone, with a warning, when listed but missing or different), and only when the
    package's dwpatch has the interface the app needs (GUI_API: older packages are refused by the app). Anything
    else leaves them out with a warning, never the deployment."""
    path = folder / 'horizon-desktop.json'
    if not path.is_file():
        return None
    try:
        info = json.loads(path.read_text())
        require(info.get('tag') == tag, f"desktop apps are for {info.get('tag')}, not {tag}")
        require(re.search(rb'^GUI_API = 1$', package.get('dwpatch.py', b''), re.M),
                "the package's dwpatch has no GUI_API = 1: the desktop app would refuse it")
        run = info.get('run')
        require(run is None or re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+/actions/runs/\d+', run),
                f'unexpected run URL: {run}')
        apps = {}
        for os_name, name in DESKTOP.items():
            app = info.get(os_name) or {}
            require(app.get('name') == name, f'desktop app for {os_name} must be {name}')
            zip_path = folder / name
            require(zip_path.is_file(), f'{name} is not on the release')
            data = zip_path.read_bytes()
            require(app.get('size') == len(data) and app.get('sha256') == digest(data),
                    f'{name} differs from horizon-desktop.json')
            flag = 'signed' if os_name == 'windows' else 'notarized'
            require(isinstance(app.get(flag), bool), f'{os_name}: {flag} must be true or false')
            apps[os_name] = {'name': name, 'size': len(data), 'sha256': app['sha256'], flag: app[flag]}
        for os_name, name in DESKTOP_OPTIONAL.items():
            app = info.get(os_name)
            if app is None:
                continue
            try:
                require(isinstance(app, dict) and app.get('name') == name, f'desktop app for {os_name} must be {name}')
                require((folder / name).is_file(), f'{name} is not on the release')
                data = (folder / name).read_bytes()
                require(app.get('size') == len(data) and app.get('sha256') == digest(data),
                        f'{name} differs from horizon-desktop.json')
                apps[os_name] = {'name': name, 'size': len(data), 'sha256': app['sha256']}
            except (ValueError, AttributeError, TypeError) as e:
                print(f'::warning::the page does not offer the {os_name} desktop app: {e}')
        return dict(apps, **({'run': run} if run else {}))
    except (ValueError, AttributeError, TypeError) as e:   # (json.JSONDecodeError is a ValueError)
        print(f'::warning::the page does not offer the desktop apps: {e}')
        return None


# The empty installers (Horizon Play with no game in it) the page puts the player's disc into, as the desktop patcher
# does (tools/patcher/desktop.py TEMPLATES): desktop.yml attaches them to the release, all but the Linux one, which is
# player.yml's. The browser cannot read GitHub's release downloads (no CORS), so the site serves copies of them.
PLAYERS = {'apk': 'Horizon-Play.apk', 'ipa': 'Horizon-Play-iOS.ipa', 'setup': 'Horizon-Setup.exe', 'mac': 'Horizon-Play-macOS.zip',
           'linux': 'Horizon-Play-Linux-x86_64.tar.gz'}
PLAYER_MAGIC = {'apk': b'PK\x03\x04', 'ipa': b'PK\x03\x04', 'setup': b'MZ', 'mac': b'PK\x03\x04', 'linux': b'\x1f\x8b'}


def players(folder, out, tag):
    """The installer templates the page may offer (engine/current.json `players`), or None; written to out/players/TAG/.

    release.yml downloads the templates the release has into inputs/players/, with assets.json (GitHub's list of the
    release's assets: name, size, digest). A template is offered when it is listed there and matches its size and
    SHA-256 (the check the desktop patcher makes before it uses one); any other is left out with a warning, never the
    deployment. Beside them, what the browser needs to make the same files the desktop makes: the APK's signing key
    (tools/patcher/android-key.json, the one every APK is signed with), the Linux .run's header (linux_run.header())
    and the icon the .run installs (make_icons.png(256)). URLs are relative to the site's root."""
    if not folder.is_dir():
        return None
    try:
        assets = {a['name']: a for a in json.loads((folder / 'assets.json').read_text())}
    except (OSError, ValueError, TypeError, KeyError) as e:
        print(f'::warning::the page does not offer the installers: no list of the release assets ({e})')
        return None
    base = PurePosixPath('players', tag)
    found = {}
    for kind, name in PLAYERS.items():
        path = folder / name
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
            asset = assets.get(name) or {}
            require(asset.get('size') == len(data), f'{name} differs from the release asset (size)')
            given = asset.get('digest') or ''
            require(not given or given == 'sha256:' + digest(data), f'{name} differs from the release asset (SHA-256)')
            require(data.startswith(PLAYER_MAGIC[kind]), f'{name} is not what it should be')
            require(len(data) < 100 * 1024 * 1024, f'{name} is too large for the site')
            found[kind] = (name, data)
        except ValueError as e:
            print(f'::warning::the page does not offer the {kind} installer: {e}')
    if not found:
        return None
    files, result = {}, {}
    for kind, (name, data) in found.items():
        files[name] = data
        result[kind] = {'name': name, 'url': str(base / name), 'size': len(data), 'sha256': digest(data)}
    if 'apk' in result:
        key = (ROOT / 'tools/patcher/android-key.json').read_bytes()
        require(set(json.loads(key)) >= {'n', 'e', 'd', 'cert'}, 'android-key.json is not a signing key')
        files['android-key.json'] = key
        result['apk']['key'] = str(base / 'android-key.json')
    if 'linux' in result:
        sys.path.insert(0, str(ROOT / 'tools/patcher'))
        sys.path.insert(1, str(ROOT / 'tools/patcher/app'))
        try:
            import linux_run
            import make_icons
        finally:
            del sys.path[:2]
        files['linux-run-header.sh'] = linux_run.header().encode()
        files['icon.png'] = make_icons.png(256)
        result['linux'].update(header=str(base / 'linux-run-header.sh'), icon=str(base / 'icon.png'))
    for name, data in files.items():
        p = out / base / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return result


def build(a):
    info = release.identity(a.tag)
    entry = changelog_entry(info['version'])
    package = read_archive(a.inputs / PACKAGE)
    engine = read_archive(a.inputs / ENGINE)
    checks = json.loads((a.inputs / 'horizon-checksums.json').read_text())
    require(checks == {kind: {n: digest(d) for n, d in entries.items()}
                       for kind, entries in [('package', package), ('engine', engine)]},
            'prepared asset inventory mismatch')
    cur = validate(package, engine, info)
    page(a.out)
    for name, data in engine.items():
        p = a.out / 'engine' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    # Add tag as metadata without mutating the immutable engine folder or package.
    cur['release_tag'] = a.tag
    desktop = desktop_apps(a.inputs / 'desktop', package, a.tag)
    if desktop:
        cur['desktop'] = desktop
    installers = players(a.inputs / 'players', a.out, a.tag)
    if installers:
        cur['players'] = installers
    (a.out / 'engine/current.json').write_text(json.dumps(cur) + '\n')
    total = sum(p.stat().st_size for p in a.out.rglob('*') if p.is_file())
    require(total < LIMIT, 'site exceeds Pages budget')
    require(all(p.stat().st_size < 100 * 1024 * 1024 for p in a.out.rglob('*') if p.is_file()),
            'site file exceeds 100 MiB')
    metadata = dict(info, tag=a.tag)
    (a.inputs / 'release.json').write_text(json.dumps(metadata) + '\n')
    (a.inputs / 'release-notes.md').write_text(release_notes(info, entry))
    print(json.dumps(metadata))


def update_gate(a):
    """Publication gate: the cut's horizon-update.txt must update every disc of the previous version to this release
    (tools/update/release_discs.py). Only --allow-missing-update-edges lets a failure through, and it is recorded."""
    from tools.update import release_discs
    cache = (a.release_discs or release_discs.default_cache()).expanduser().resolve()
    manifest = a.update / 'horizon-update.txt' if a.update else None
    problems, warnings, version = release_discs.gate_release(manifest, a.package / 'manifest.json', cache)
    if not a.update:
        problems.insert(0, 'no --update folder: the release would carry no player updates')
    for line in warnings:
        print('update edges warning: ' + line, file=sys.stderr)
    record = dict(version=version, passed=not problems, problems=problems, warnings=warnings,
                  allow_missing_update_edges=bool(a.allow_missing_update_edges))
    if problems and not a.allow_missing_update_edges:
        raise SystemExit('update edges gate failed (players of these discs would get "No update is available"):\n'
                         + '\n'.join(problems) + '\n(--allow-missing-update-edges publishes without them, recorded)')
    if problems:
        print('!! --allow-missing-update-edges: preparing WITHOUT these update edges:\n' + '\n'.join(problems), file=sys.stderr)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare', help='archive locally verified artifacts; no disc reads')
    prepare.add_argument('tag')
    prepare.add_argument('--package', type=Path, required=True)
    prepare.add_argument('--engine', type=Path, required=True)
    prepare.add_argument('--out', type=Path, required=True)
    prepare.add_argument('--update', type=Path, metavar='DIR',
                         help="the cut's update folder (horizon-update.txt and update-*.zst); required, gated and copied")
    prepare.add_argument('--release-discs', type=Path, metavar='CACHE', help='disc cache (tools/update/release_discs.py)')
    prepare.add_argument('--allow-missing-update-edges', action='store_true',
                         help='prepare even when the update edges gate fails (recorded in OUT/update-edges.json)')
    site = sub.add_parser('build', help='validate prepared assets and assemble Pages')
    site.add_argument('tag')
    site.add_argument('--inputs', type=Path, required=True)
    site.add_argument('--out', type=Path, required=True)
    preview = sub.add_parser('page', help='page-only preview, no playable engine; never deployed by CI')
    preview.add_argument('--out', type=Path, required=True)
    a = parser.parse_args()
    if a.command == 'page':
        page(a.out)
    elif a.command == 'build':
        build(a)
    else:
        info = release.identity(a.tag)
        changelog_entry(info['version'])
        package, engine = files(a.package), files(a.engine)
        validate(package, engine, info)
        require(not a.out.exists(), 'prepare output must be a new directory')
        record = update_gate(a)
        a.out.mkdir(parents=True)
        (a.out / 'update-edges.json').write_text(json.dumps(record, indent=1) + '\n')
        if a.update:
            for p in [a.update / 'horizon-update.txt', *sorted(a.update.glob('update-*.zst'))]:
                if p.is_file():
                    shutil.copy2(p, a.out / p.name)
        write_archive(a.out / PACKAGE, package)
        write_archive(a.out / ENGINE, engine)
        (a.out / 'horizon-checksums.json').write_text(json.dumps({
            kind: {n: digest(d) for n, d in entries.items()}
            for kind, entries in [('package', package), ('engine', engine)]}, indent=2) + '\n')


if __name__ == '__main__':
    main()
