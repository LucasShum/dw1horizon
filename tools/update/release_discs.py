#!/usr/bin/env python3
"""The discs of every cut, kept for the next cut's player updates, and the update-edge gate.

  release_discs.py store VERSION SRC_DIR PACKAGE_MANIFEST [--cache DIR] [--manifest horizon-update.txt]
  release_discs.py check-cache VERSION [--cache DIR]
  release_discs.py gate MANIFEST PACKAGE_MANIFEST [--cache DIR] [--prev-version X.Y.Z] [--player-assets DIR]

Cache layout: CACHE/<version>/<key>.bin for the 14 output discs (KEYS) plus discs.json (the version and each key's SHA-1,
from that cut's package manifest) and, when known, the release's horizon-update.txt. CACHE is --cache, else
$HORIZON_RELEASE_DISCS, else release-discs/cache beside the main checkout. `store` takes SRC_DIR/everything-<key>.bin (the
cut's reconstructed/ or update-discs/ folder) or SRC_DIR/<key>.bin, copies them in and checks every SHA-1 against
the package manifest.

The gate (docs/release/releasing.md): the release manifest must hold, for every one of the 14 discs of the previous
version, a path (`plan`) that ends on the new disc of the same key (or the disc is unchanged); every edge of the previous
manifest; a `current` line for each new disc; `latest` = the new version; the four `player` lines (checked against
--player-assets when given). Discs of older versions without a path are warnings only (their discs may be gone).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_update as mu  # noqa: E402

BASES = ('us', 'de', 'es', 'eu', 'fr', 'it', 'jp1')
KEYS = tuple(b + s for s in ('', '+dw3-us') for b in BASES)
INDEX = 'discs.json'
ROOT = Path(__file__).resolve().parents[2]


def default_cache():
    if os.environ.get('HORIZON_RELEASE_DISCS'):
        return Path(os.environ['HORIZON_RELEASE_DISCS']).expanduser().resolve()
    main = ROOT   # the main checkout, also from a linked worktree (its .git file names the common git dir)
    git = ROOT / '.git'
    try:
        if git.is_file():
            gitdir = Path(git.read_text().split(':', 1)[1].strip())
            gitdir = gitdir if gitdir.is_absolute() else (ROOT / gitdir)
            common = gitdir / (gitdir / 'commondir').read_text().strip() if (gitdir / 'commondir').is_file() else gitdir
            main = common.resolve().parent
    except (OSError, IndexError):
        pass
    return main.parent / 'release-discs' / 'cache'


def package_outputs(path):
    """(version, {key: sha1}) of a package manifest.json."""
    m = json.loads(Path(path).read_text())
    return m.get('version'), {k: v['sha1'] for k, v in m['variants'][m['default']]['outputs'].items()}


def index(cache, version):
    p = Path(cache) / version / INDEX
    return json.loads(p.read_text()) if p.is_file() else None


def rebuild_hint(cache, version):
    return (f'rebuild them from the published package of v{version} (horizon-package.tar.gz): for each base and with and '
            f'without the World 3 USA source, `python3 -I dwpatch.py apply BASE.bin --source-disc dcb=... --source-disc '
            f'dw2=... --source-disc dw2003=... -o OUT/<key>`, put the images as OUT/<key>.bin, then '
            f'`tools/update/release_discs.py store {version} OUT PACKAGE/manifest.json --cache {cache}`')


def check_cache(cache, version):
    """Problems of CACHE/<version>: [] when its 14 discs and index are complete."""
    d = Path(cache) / version
    idx = index(cache, version)
    if idx is None:
        return [f'{d}: no {INDEX} (the discs of v{version} are not cached)']
    problems = []
    for key in KEYS:
        if key not in idx.get('discs', {}):
            problems.append(f'{version} {key}: not in {INDEX}')
        elif not (d / (key + '.bin')).is_file() or (d / (key + '.bin')).stat().st_size != idx['discs'][key]['size']:
            problems.append(f'{version} {key}: {key}.bin missing or of another size')
    return problems


def store(cache, version, src, package_manifest, manifest=None):
    """Copy the 14 discs of a cut into CACHE/<version>/ and write its index. Returns the folder."""
    pkg_version, outputs = package_outputs(package_manifest)
    if pkg_version and pkg_version != version:
        raise RuntimeError(f'{package_manifest} is of v{pkg_version}, not v{version}')
    missing = [k for k in KEYS if k not in outputs]
    if missing:
        raise RuntimeError('the package has no output for ' + ', '.join(missing))
    src, dest = Path(src), Path(cache) / version
    dest.mkdir(parents=True, exist_ok=True)
    (dest / INDEX).unlink(missing_ok=True)
    discs = {}
    for key in KEYS:
        path = next((p for p in (src / f'everything-{key}.bin', src / f'{key}.bin') if p.is_file()), None)
        if path is None:
            raise RuntimeError(f'{src}: no everything-{key}.bin')
        target = dest / (key + '.bin')
        same = target.is_file() and os.path.samefile(path, target)
        if not same and not (target.is_file() and target.stat().st_size == path.stat().st_size
                             and mu.digest(target, 'sha1') == outputs[key]):
            # a copy, never a hardlink: a cut that rewrites its output folder in place must not change the cache
            tmp = dest / (key + '.bin.tmp')
            shutil.copyfile(path, tmp)
            if mu.digest(tmp, 'sha1') != outputs[key]:
                tmp.unlink()
                raise RuntimeError(f'{path}: SHA-1 is not the package manifest\'s {outputs[key]}')
            tmp.replace(target)
        elif same and mu.digest(target, 'sha1') != outputs[key]:
            raise RuntimeError(f'{target}: SHA-1 is not the package manifest\'s {outputs[key]}')
        discs[key] = dict(sha1=outputs[key], size=target.stat().st_size)
    if manifest and Path(manifest).is_file():
        shutil.copy2(manifest, dest / mu.MANIFEST_NAME)
    tmp = dest / (INDEX + '.tmp')
    tmp.write_text(json.dumps(dict(version=version, discs=discs), indent=1, sort_keys=True) + '\n')
    tmp.replace(dest / INDEX)
    return dest


def cached_versions(cache):
    root = Path(cache)
    if not root.is_dir():
        return []
    out = []
    for d in root.iterdir():
        try:
            mu.vkey(d.name)
        except ValueError:
            continue
        if (d / INDEX).is_file():
            out.append(d.name)
    return sorted(out, key=mu.vkey)


def previous_version(version, cache=None):
    """The highest published vX.Y.Z tag below VERSION (else the highest cached version below it), or None."""
    tags = subprocess.run(['git', 'tag', '-l', 'v*'], cwd=ROOT, capture_output=True, text=True).stdout.split()
    found = []
    for t in tags:
        try:
            found.append(mu.vkey(t[1:]))
        except ValueError:
            pass
    below = [v for v in found if v < mu.vkey(version)]
    if not below and cache:
        below = [mu.vkey(v) for v in cached_versions(cache) if mu.vkey(v) < mu.vkey(version)]
    return '.'.join(map(str, max(below))) if below else None


def lands_on(manifest, frm, to):
    if frm == to:
        return True
    path = mu.plan(manifest, frm)
    return bool(path) and path[-1]['to'] == to


def gate(manifest_text, version, new, prev_version, prev, prev_manifest_text=None, older=None, player_dir=None):
    """(problems, warnings). new/prev: {key: sha1} of this and the previous version; older: {version: {key: sha1}}.
    A problem about a missing edge reads 'missing update edge: <from_version> <key> (<sha1>)'."""
    problems, warnings = [], []
    try:
        m = mu.Manifest.parse(manifest_text) if manifest_text is not None else None
    except ValueError as e:
        m, problems = None, [f'release manifest unreadable: {e}']
    for key in KEYS:
        if key not in new:
            problems.append(f'this release has no output disc for {key}')
    if prev is None:
        problems.append(f'the discs of the previous version v{prev_version} are unknown (not cached)')
        prev = {}
    for key in KEYS:
        if key not in prev and prev_version and prev:
            problems.append(f'v{prev_version} {key}: previous disc not known')
    if m is None:
        if manifest_text is None:
            problems.append('no update manifest (horizon-update.txt): the cut made no player updates')
        problems += [f'missing update edge: {prev_version} {k} ({prev[k]})' for k in KEYS if k in prev]
        return problems, warnings
    if m.latest != version:
        problems.append(f'manifest latest is {m.latest}, not {version}')
    current = set(m.current)
    for key in KEYS:
        if key in new and (new[key], version) not in current:
            problems.append(f'no `current {new[key]} {version}` line for {key}')
    for key in KEYS:
        if key in prev and key in new and not lands_on(m, prev[key], new[key]):
            problems.append(f'missing update edge: {prev_version} {key} ({prev[key]})')
    if prev_manifest_text:
        have = {(e['frm'], e['to'], e['asset'], e['sha256']) for e in m.edges}
        for e in mu.Manifest.parse(prev_manifest_text).edges:
            if (e['frm'], e['to'], e['asset'], e['sha256']) not in have:
                problems.append(f'edge of the previous manifest dropped: {e["asset"]}')
    elif prev_version:
        problems.append(f'the published horizon-update.txt of v{prev_version} is not cached: its edges cannot be checked')
    for platform, name in mu.PLAYER_FILES.items():
        line = m.players.get(platform)
        if not line:
            problems.append(f'no `player {platform}` line')
        elif player_dir:
            p = Path(player_dir) / name
            if not p.is_file() or (line[0], line[1], line[2]) != (name, p.stat().st_size, mu.digest(p, 'sha256')):
                problems.append(f'player {platform}: the line does not match {name} of --player-assets')
    if not player_dir:
        warnings.append('player lines not checked against program files (no --player-assets): they may be the previous release\'s')
    for v, discs in sorted((older or {}).items(), key=lambda kv: mu.vkey(kv[0])):
        for key, sha in sorted(discs.items()):
            if key in new and not lands_on(m, sha, new[key]):
                warnings.append(f'no update path from older {v} {key} ({sha[:12]})')
    for sha, v in m.current:
        if v != m.latest and mu.plan(m, sha) is None:
            warnings.append(f'no update path from {v} disc {sha[:12]}')
    return problems, warnings


def gate_release(manifest_path, package_manifest, cache, prev_version=None, player_dir=None, prev_manifest=None,
                 prev_dir=None):
    """The gate on a cut's files. (problems, warnings, version). prev_dir: a folder of <key>.bin of the previous version,
    hashed when the cache has no index for it."""
    version, new = package_outputs(package_manifest)
    prev_version = prev_version or previous_version(version, cache)
    prev, prev_text, older = None, None, {}
    if prev_version:
        idx = index(cache, prev_version)
        bad = check_cache(cache, prev_version)
        if idx and not bad:
            prev = {k: v['sha1'] for k, v in idx['discs'].items()}
        elif prev_dir and all((Path(prev_dir) / (k + '.bin')).is_file() for k in KEYS):
            prev = {k: mu.digest(Path(prev_dir) / (k + '.bin'), 'sha1') for k in KEYS}
        pm = Path(prev_manifest) if prev_manifest else Path(cache) / prev_version / mu.MANIFEST_NAME
        prev_text = pm.read_text() if pm.is_file() else None
        for v in cached_versions(cache):
            if mu.vkey(v) < mu.vkey(prev_version):
                older[v] = {k: d['sha1'] for k, d in index(cache, v)['discs'].items()}
    text = Path(manifest_path).read_text() if manifest_path and Path(manifest_path).is_file() else None
    problems, warnings = gate(text, version, new, prev_version, prev, prev_text, older, player_dir)
    if prev is None and prev_version:
        problems.append(rebuild_hint(cache, prev_version))
    return problems, warnings, version


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('store')
    s.add_argument('version')
    s.add_argument('src')
    s.add_argument('package_manifest')
    s.add_argument('--cache', type=Path)
    s.add_argument('--manifest', help='the release\'s horizon-update.txt, kept beside the discs')
    s = sub.add_parser('check-cache')
    s.add_argument('version')
    s.add_argument('--cache', type=Path)
    s = sub.add_parser('gate')
    s.add_argument('manifest')
    s.add_argument('package_manifest')
    s.add_argument('--cache', type=Path)
    s.add_argument('--prev-version')
    s.add_argument('--prev-manifest', help='default: CACHE/<prev>/horizon-update.txt')
    s.add_argument('--player-assets')
    a = p.parse_args(argv)
    cache = a.cache or default_cache()
    if a.cmd == 'store':
        print(store(cache, a.version, a.src, a.package_manifest, a.manifest))
        return 0
    if a.cmd == 'check-cache':
        problems = check_cache(cache, a.version)
    else:
        problems, warnings, _ = gate_release(a.manifest, a.package_manifest, cache, a.prev_version, a.player_assets,
                                             a.prev_manifest)
        for w in warnings:
            print('warning: ' + w)
    for line in problems:
        print('FAIL ' + line, file=sys.stderr)
    if not problems:
        print('ok')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
