#!/usr/bin/env python3
"""Release-side tooling for player updates (docs/handoff/player-updates-design.md).

  make_update.py add [--from-disc OLD.bin] --to-disc NEW.bin --to-version X.Y.Z --out DIR [--prev-manifest M]
  make_update.py add-player MANIFEST --platform windows FILE
  make_update.py players MANIFEST DIR      # the four program archives of the release, by their release names
  make_update.py check MANIFEST DIR DISCDIR...
  make_update.py plan MANIFEST FROM_SHA1

Standard library plus the `zstd` command. An edge is a zstd patch-from (window log 31) that turns the disc with SHA-1
`from` into the disc with SHA-1 `to`; the manifest `horizon-update.txt` accumulates every edge ever published.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path

MANIFEST_NAME = 'horizon-update.txt'
MAGIC = 'horizon-update 1'
PLATFORMS = ('windows', 'macos', 'linux', 'android')
PLAYER_FILES = {'linux': 'Horizon-Play-Linux-x86_64.tar.gz', 'windows': 'Horizon-Play-Windows.zip',
                'macos': 'Horizon-Play-macOS.zip', 'android': 'Horizon-Play.apk'}


def digest(path, algo):
    h = hashlib.new(algo)
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def vkey(version):
    return tuple(int(x) for x in version.split('.'))


class Manifest:
    def __init__(self):
        self.latest = None
        self.edges = []     # dicts: frm to version asset size sha256 tag
        self.players = {}   # platform -> (asset, size, sha256)
        self.current = []   # (sha1, version): every disc a release produced, edge into it or not

    @classmethod
    def parse(cls, text):
        lines = [l.split() for l in text.splitlines() if l.strip()]
        if not lines or ' '.join(lines[0]) != MAGIC:
            raise ValueError('not a horizon-update 1 manifest')
        m = cls()
        for w in lines[1:]:
            if w[0] == 'latest' and len(w) == 2:
                m.latest = w[1]
            elif w[0] == 'edge' and len(w) == 8:
                m.edges.append(dict(frm=w[1], to=w[2], version=w[3], asset=w[4], size=int(w[5]), sha256=w[6], tag=w[7]))
            elif w[0] == 'current' and len(w) == 3:
                m.current.append((w[1], w[2]))
            elif w[0] == 'player' and len(w) == 5:
                m.players[w[1]] = (w[2], int(w[3]), w[4])
            else:
                raise ValueError('bad manifest line: ' + ' '.join(w))
        return m

    @classmethod
    def load(cls, path):
        return cls.parse(Path(path).read_text())

    def text(self):
        out = [MAGIC]
        if self.latest:
            out.append('latest ' + self.latest)
        for e in self.edges:
            out.append('edge {frm} {to} {version} {asset} {size} {sha256} {tag}'.format(**e))
        for sha, version in self.current:
            out.append(f'current {sha} {version}')
        for p, (asset, size, sha) in sorted(self.players.items()):
            out.append(f'player {p} {asset} {size} {sha}')
        return '\n'.join(out) + '\n'

    def save(self, path):
        Path(path).write_text(self.text())

    def add_current(self, sha1, version):
        if (sha1, version) not in self.current:
            self.current.append((sha1, version))
        if self.latest is None or vkey(version) > vkey(self.latest):
            self.latest = version

    def add_edge(self, edge):
        self.edges = [e for e in self.edges if (e['frm'], e['to']) != (edge['frm'], edge['to'])] + [edge]
        self.add_current(edge['to'], edge['version'])


def plan(manifest, from_sha1):
    """Shortest edge list from a disc to the latest release (breadth first).
    [] when the disc already is the latest; None when there is no path."""
    if isinstance(manifest, str):
        manifest = Manifest.parse(manifest)
    final = {sha for sha, version in manifest.current if version == manifest.latest}
    if from_sha1 in final:
        return []
    seen = {from_sha1}
    queue = deque([(from_sha1, [])])
    while queue:
        node, path = queue.popleft()
        for e in manifest.edges:
            if e['frm'] != node or e['to'] in seen:
                continue
            seen.add(e['to'])
            if e['to'] in final:
                return path + [e]
            queue.append((e['to'], path + [e]))
    return None


def zstd(*args):
    r = subprocess.run(['zstd', '-q', '-f', *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('zstd failed: ' + r.stderr.strip())


def make_patch(old, new, out):
    zstd('-19', '--long=31', '-T0', f'--patch-from={old}', new, '-o', out)


def apply_patch(old, patch, out):
    zstd('-d', '--long=31', f'--patch-from={old}', patch, '-o', out)


def add(a):
    manifest = Manifest.load(a.prev_manifest) if a.prev_manifest else Manifest()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    frm, to = (digest(a.from_disc, 'sha1') if a.from_disc else None), digest(a.to_disc, 'sha1')
    manifest.add_current(to, a.to_version)
    if frm in (None, to):   # no previous disc, or the disc did not change: no edge, only the `current` line
        manifest.save(out / MANIFEST_NAME)
        print(f'{to}: no edge (' + ('no previous disc' if frm is None else 'unchanged') + ')')
        return
    asset = f'update-{frm[:12]}-{to[:12]}.zst'
    make_patch(a.from_disc, a.to_disc, out / asset)
    manifest.add_edge(dict(frm=frm, to=to, version=a.to_version, asset=asset, size=(out / asset).stat().st_size,
                           sha256=digest(out / asset, 'sha256'), tag='v' + a.to_version))
    manifest.save(out / MANIFEST_NAME)
    print(f'{asset}: {manifest.edges[-1]["size"]} bytes')


def add_player(a):
    manifest = Manifest.load(a.manifest)
    path = Path(a.file)
    manifest.players[a.platform] = (path.name, path.stat().st_size, digest(path, 'sha256'))
    manifest.save(a.manifest)


def add_players(a):
    manifest = Manifest.load(a.manifest)
    for platform, name in PLAYER_FILES.items():
        path = Path(a.dir) / name
        if not path.is_file():
            raise SystemExit(f'missing {path}')
        manifest.players[platform] = (name, path.stat().st_size, digest(path, 'sha256'))
    manifest.save(a.manifest)


def check(manifest_path, folder, disc_dirs):
    """Apply every edge whose start disc is found (by SHA-1) and verify the target. Returns a list of problems."""
    manifest = Manifest.load(manifest_path)
    discs = {}
    for d in disc_dirs:
        for p in sorted(Path(d).rglob('*.bin')):
            discs.setdefault(digest(p, 'sha1'), p)
    problems, applied = [], 0
    for e in manifest.edges:
        patch = Path(folder) / e['asset']
        if e['version'] != manifest.latest and not patch.is_file():
            print(f'skip {e["asset"]}: an earlier release\'s edge, not in this folder')
            continue
        if e['frm'] not in discs:
            print(f'skip {e["asset"]}: start disc not found')
            continue
        if not patch.is_file() or patch.stat().st_size != e['size'] or digest(patch, 'sha256') != e['sha256']:
            problems.append(f'{e["asset"]}: missing or does not match its size and SHA-256')
            continue
        with tempfile.TemporaryDirectory(dir=os.environ.get('MAKE_UPDATE_TMP')) as t:
            try:
                apply_patch(discs[e['frm']], patch, Path(t) / 'out.bin')
                got = digest(Path(t) / 'out.bin', 'sha1')
            except RuntimeError as err:
                problems.append(f'{e["asset"]}: {err}')
                continue
        if got != e['to']:
            problems.append(f'{e["asset"]}: result {got} is not {e["to"]}')
        else:
            applied += 1
            print(f'ok {e["asset"]}')
    if not applied and not problems:
        problems.append('no edge could be checked: none of its start discs was found')
    return problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('add')
    s.add_argument('--prev-manifest')
    s.add_argument('--from-version', help='informational: the version of --from-disc')
    s.add_argument('--from-disc')
    s.add_argument('--to-version', required=True)
    s.add_argument('--to-disc', required=True)
    s.add_argument('--out', required=True)
    s = sub.add_parser('add-player')
    s.add_argument('manifest')
    s.add_argument('--platform', required=True, choices=PLATFORMS)
    s.add_argument('file')
    s = sub.add_parser('players')
    s.add_argument('manifest')
    s.add_argument('dir')
    s = sub.add_parser('check')
    s.add_argument('manifest')
    s.add_argument('folder')
    s.add_argument('discs', nargs='+')
    s = sub.add_parser('plan')
    s.add_argument('manifest')
    s.add_argument('from_sha1')
    a = p.parse_args(argv)
    if a.cmd == 'add':
        add(a)
    elif a.cmd == 'add-player':
        add_player(a)
    elif a.cmd == 'players':
        add_players(a)
    elif a.cmd == 'check':
        problems = check(a.manifest, a.folder, a.discs)
        for line in problems:
            print('FAIL ' + line, file=sys.stderr)
        return 1 if problems else 0
    else:
        path = plan(Manifest.load(a.manifest), a.from_sha1)
        if path is None:
            print('no path', file=sys.stderr)
            return 1
        for e in path:
            print(e['asset'], e['to'], e['version'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
