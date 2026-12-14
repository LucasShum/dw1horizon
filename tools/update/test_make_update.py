"""python3 -m unittest tools.update.test_make_update  (synthetic discs, no game data)"""
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.update import make_update as mu


def disc(seed, size=3 << 20):
    return random.Random(seed).randbytes(size)


def evolve(data, seed):
    """A next release: changed blocks, an inserted block and a moved block."""
    r = random.Random(seed)
    data = bytearray(data)
    for _ in range(5):
        i = r.randrange(len(data) - 4096)
        data[i:i + 4096] = r.randbytes(4096)
    data[1000:1000] = r.randbytes(5000)
    block = data[200000:300000]
    del data[200000:300000]
    data[1500000:1500000] = block
    return bytes(data)


@unittest.skipUnless(shutil.which('zstd'), 'zstd is not installed')
class MakeUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.v = [disc(1)]
        self.v += [evolve(self.v[0], 2), None]
        self.v[2] = evolve(self.v[1], 3)
        self.discs = self.tmp / 'discs'
        self.discs.mkdir()
        self.paths = []
        for n, data in enumerate(self.v):
            (self.discs / f'v{n}.bin').write_bytes(data)
            self.paths.append(self.discs / f'v{n}.bin')
        self.out = self.tmp / 'out'

    def add(self, a, b, version, prev=True):
        argv = ['add', '--from-disc', str(self.paths[a]), '--to-disc', str(self.paths[b]),
                '--to-version', version, '--out', str(self.out)]
        if prev and (self.out / mu.MANIFEST_NAME).exists():
            argv += ['--prev-manifest', str(self.out / mu.MANIFEST_NAME)]
        self.assertEqual(mu.main(argv), 0)
        return mu.Manifest.load(self.out / mu.MANIFEST_NAME)

    def sha(self, n):
        return mu.digest(self.paths[n], 'sha1')

    def test_chain_of_three(self):
        self.add(0, 1, '0.0.2')
        m = self.add(1, 2, '0.0.3')
        self.assertEqual(m.latest, '0.0.3')
        self.assertEqual(len(m.edges), 2)
        self.assertEqual([e['version'] for e in mu.plan(m, self.sha(0))], ['0.0.2', '0.0.3'])
        self.assertEqual([e['version'] for e in mu.plan(m, self.sha(1))], ['0.0.3'])
        self.assertEqual(mu.plan(m, self.sha(2)), [])
        self.assertEqual(mu.check(self.out / mu.MANIFEST_NAME, self.out, [self.discs]), [])
        e = m.edges[0]
        self.assertEqual(e['tag'], 'v0.0.2')
        self.assertLess(e['size'], len(self.v[0]) // 10)

    def test_shortcut_is_taken(self):
        self.add(0, 1, '0.0.2')
        self.add(1, 2, '0.0.3')
        m = self.add(0, 2, '0.0.3')
        path = mu.plan(m, self.sha(0))
        self.assertEqual(len(path), 1)
        self.assertEqual(path[0]['to'], self.sha(2))
        self.assertEqual(mu.check(self.out / mu.MANIFEST_NAME, self.out, [self.discs]), [])

    def test_no_path(self):
        m = self.add(0, 1, '0.0.2')
        self.assertIsNone(mu.plan(m, 'f' * 40))
        self.assertIsNone(mu.plan(m, self.sha(2)))

    def test_current_and_unchanged(self):
        self.add(0, 1, '0.0.2')
        # a disc that did not change in 0.0.3: no edge, but it is recognised as current
        m = self.add(1, 1, '0.0.3')
        self.assertEqual(len(m.edges), 1)
        self.assertEqual(m.latest, '0.0.3')
        self.assertEqual(mu.plan(m, self.sha(1)), [])
        # a disc of the latest release with no previous disc at all
        self.assertEqual(mu.main(['add', '--to-disc', str(self.paths[2]), '--to-version', '0.0.3', '--out', str(self.out),
                                  '--prev-manifest', str(self.out / mu.MANIFEST_NAME)]), 0)
        m = mu.Manifest.load(self.out / mu.MANIFEST_NAME)
        self.assertEqual(mu.plan(m, self.sha(2)), [])
        self.assertIn(f'current {self.sha(2)} 0.0.3', m.text().splitlines())
        # the first disc still reaches the unchanged one through the 0.0.2 edge
        self.assertEqual([e['to'] for e in mu.plan(m, self.sha(0))], [self.sha(1)])
        self.assertIsNone(mu.plan(m, 'f' * 40))

    def test_players_by_release_names(self):
        self.add(0, 1, '0.0.2')
        folder = self.tmp / 'assets'
        folder.mkdir()
        for name in mu.PLAYER_FILES.values():
            (folder / name).write_bytes(name.encode())
        manifest = self.out / mu.MANIFEST_NAME
        self.assertEqual(mu.main(['players', str(manifest), str(folder)]), 0)
        self.assertEqual(set(mu.Manifest.load(manifest).players), set(mu.PLATFORMS))

    def test_add_dedupes(self):
        self.add(0, 1, '0.0.2')
        m = self.add(0, 1, '0.0.2')
        self.assertEqual(len(m.edges), 1)

    def test_manifest_roundtrip_and_player(self):
        self.add(0, 1, '0.0.2')
        manifest = self.out / mu.MANIFEST_NAME
        archive = self.tmp / 'Horizon-Play-Windows.zip'
        archive.write_bytes(b'program')
        self.assertEqual(mu.main(['add-player', str(manifest), '--platform', 'windows', str(archive)]), 0)
        m = mu.Manifest.load(manifest)
        name, size, sha = m.players['windows']
        self.assertEqual((name, size), (archive.name, 7))
        self.assertEqual(sha, mu.digest(archive, 'sha256'))
        self.assertEqual(mu.Manifest.parse(m.text()).text(), m.text())
        lines = m.text().splitlines()
        self.assertEqual(lines[0], 'horizon-update 1')
        self.assertEqual(lines[1], 'latest 0.0.2')

    def test_check_skips_an_earlier_releases_edge_kept_elsewhere(self):
        # the next cut's folder holds only its own deltas; the previous release's edge lives in that release
        self.add(0, 1, '0.0.2')
        nxt = self.tmp / 'next'
        argv = ['add', '--from-disc', str(self.paths[1]), '--to-disc', str(self.paths[2]), '--to-version', '0.0.3',
                '--out', str(nxt), '--prev-manifest', str(self.out / mu.MANIFEST_NAME)]
        self.assertEqual(mu.main(argv), 0)
        self.assertEqual(mu.check(nxt / mu.MANIFEST_NAME, nxt, [self.discs]), [])
        # an edge of this release that is missing is still a failure
        m = mu.Manifest.load(nxt / mu.MANIFEST_NAME)
        (nxt / m.edges[-1]['asset']).unlink()
        self.assertEqual(len(mu.check(nxt / mu.MANIFEST_NAME, nxt, [self.discs])), 1)

    def test_corrupted_patch_refused(self):
        m = self.add(0, 1, '0.0.2')
        patch = self.out / m.edges[0]['asset']
        data = bytearray(patch.read_bytes())
        data[len(data) // 2] ^= 0xFF
        patch.write_bytes(bytes(data))
        problems = mu.check(self.out / mu.MANIFEST_NAME, self.out, [self.discs])
        self.assertEqual(len(problems), 1)

    def test_wrong_target_refused(self):
        # a patch that is intact but gives another disc than the manifest says
        m = self.add(0, 1, '0.0.2')
        e = m.edges[0]
        other = self.out / 'other.zst'
        mu.make_patch(self.paths[0], self.paths[2], other)
        shutil.copy(other, self.out / e['asset'])
        e['size'], e['sha256'] = other.stat().st_size, mu.digest(other, 'sha256')
        m.save(self.out / mu.MANIFEST_NAME)
        problems = mu.check(self.out / mu.MANIFEST_NAME, self.out, [self.discs])
        self.assertTrue(problems and 'is not' in problems[0])


if __name__ == '__main__':
    unittest.main()
