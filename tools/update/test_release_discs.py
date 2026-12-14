#!/usr/bin/env python3
"""tools/update/release_discs.py and its release wiring: the disc cache of every cut and the update edges gate
(synthetic discs and manifests, no game data, no zstd).  python3 tools/update/test_release_discs.py"""
import argparse
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.update import make_update as mu  # noqa: E402
from tools.update import release_discs as rd  # noqa: E402

PREV, NEW, OLD = '1.2.2', '1.2.3', '1.2.1'


def sha(*parts):
    return hashlib.sha1('/'.join(parts).encode()).hexdigest()


def discs(version):
    return {k: sha(version, k) for k in rd.KEYS}


def edge(frm, to, version):
    return dict(frm=frm, to=to, version=version, asset=f'update-{frm[:12]}-{to[:12]}.zst', size=10,
                sha256=hashlib.sha256((frm + to).encode()).hexdigest(), tag='v' + version)


def manifest(prev=None, new=None, version=NEW, skip=(), base=None, players=True):
    """The manifest a complete cut writes: BASE's edges plus PREV[key] -> NEW[key] for every key not in SKIP."""
    m = mu.Manifest.parse(base) if base else mu.Manifest()
    prev, new = prev or discs(PREV), new or discs(NEW)
    for key in rd.KEYS:
        if key in skip:
            m.add_current(new[key], version)
        elif prev[key] == new[key]:
            m.add_current(new[key], version)
        else:
            m.add_edge(edge(prev[key], new[key], version))
    m.players = {} if not players else m.players
    if players:
        for platform, name in mu.PLAYER_FILES.items():
            m.players[platform] = (name, 3, hashlib.sha256(b'abc').hexdigest())
    return m.text()


def prev_manifest():
    """The previous release's manifest: OLD -> PREV for every key."""
    return manifest(discs(OLD), discs(PREV), PREV)


class Gate(unittest.TestCase):
    def run_gate(self, text, new=None, prev='default', older=None, prev_text='default', player_dir=None):
        return rd.gate(text, NEW, new or discs(NEW), PREV, discs(PREV) if prev == 'default' else prev,
                       prev_manifest() if prev_text == 'default' else prev_text, older, player_dir)

    def test_complete_release_passes(self):
        problems, warnings = self.run_gate(manifest(base=prev_manifest()))
        self.assertEqual(problems, [])

    def test_every_missing_disc_is_named(self):
        for key in rd.KEYS:
            with self.subTest(key=key):
                problems, _ = self.run_gate(manifest(skip=(key,), base=prev_manifest()))
                self.assertEqual(problems, [f'missing update edge: {PREV} {key} ({discs(PREV)[key]})'])

    def test_only_three_edges_like_v0_0_13_fails_for_the_other_eleven(self):
        keep = ('us', 'jp1', 'eu+dw3-us')
        problems, _ = self.run_gate(manifest(skip=[k for k in rd.KEYS if k not in keep], base=prev_manifest()))
        self.assertEqual(sorted(p.split()[4] for p in problems), sorted(k for k in rd.KEYS if k not in keep))

    def test_edge_to_another_keys_disc_fails(self):
        m = mu.Manifest.parse(manifest(skip=('de',), base=prev_manifest()))
        m.add_edge(edge(discs(PREV)['de'], discs(NEW)['fr'], NEW))
        problems, _ = self.run_gate(m.text())
        self.assertEqual(problems, [f'missing update edge: {PREV} de ({discs(PREV)["de"]})'])

    def test_unchanged_disc_needs_no_edge(self):
        new = dict(discs(NEW), it=discs(PREV)['it'])
        problems, _ = self.run_gate(manifest(new=new, base=prev_manifest()), new=new)
        self.assertEqual(problems, [])

    def test_chained_path_counts(self):
        m = mu.Manifest.parse(manifest(skip=('es',), base=prev_manifest()))
        mid = sha('mid', 'es')
        m.edges.append(edge(discs(PREV)['es'], mid, '1.2.2'))
        m.edges.append(edge(mid, discs(NEW)['es'], NEW))
        problems, _ = self.run_gate(m.text())
        self.assertEqual(problems, [])

    def test_no_manifest_fails_for_all_fourteen(self):
        problems, _ = self.run_gate(None)
        self.assertEqual(len([p for p in problems if p.startswith('missing update edge')]), 14)
        self.assertIn('no update manifest', problems[0])

    def test_previous_discs_unknown_fails(self):
        problems, _ = self.run_gate(manifest(base=prev_manifest()), prev=None)
        self.assertTrue(any('previous version v1.2.2 are unknown' in p for p in problems))

    def test_previous_disc_set_incomplete_fails(self):
        prev = discs(PREV)
        del prev['jp1+dw3-us']
        problems, _ = self.run_gate(manifest(base=prev_manifest()), prev=prev)
        self.assertEqual(problems, [f'v{PREV} jp1+dw3-us: previous disc not known'])

    def test_new_release_without_a_disc_fails(self):
        new = discs(NEW)
        del new['fr+dw3-us']
        problems, _ = self.run_gate(manifest(skip=('fr+dw3-us',), base=prev_manifest()), new=new)
        self.assertIn('this release has no output disc for fr+dw3-us', problems)

    def test_dropped_published_edge_fails(self):
        problems, _ = self.run_gate(manifest())   # built without the previous manifest
        self.assertEqual(len(problems), 14)
        self.assertTrue(all(p.startswith('edge of the previous manifest dropped') for p in problems))

    def test_previous_manifest_not_cached_fails(self):
        problems, _ = self.run_gate(manifest(base=prev_manifest()), prev_text=None)
        self.assertEqual(len(problems), 1)
        self.assertIn('horizon-update.txt of v1.2.2 is not cached', problems[0])

    def test_latest_and_current_lines(self):
        m = mu.Manifest.parse(manifest(base=prev_manifest()))
        m.latest = PREV
        m.current = [c for c in m.current if c != (discs(NEW)['us'], NEW)]
        problems, _ = self.run_gate(m.text())
        self.assertIn(f'manifest latest is {PREV}, not {NEW}', problems)
        self.assertIn(f'no `current {discs(NEW)["us"]} {NEW}` line for us', problems)

    def test_player_lines_required_and_checked(self):
        problems, warnings = self.run_gate(manifest(base=prev_manifest(), players=False))
        self.assertEqual(sorted(problems), sorted(f'no `player {p}` line' for p in mu.PLATFORMS))
        self.assertTrue(any('player lines not checked' in w for w in warnings))
        with tempfile.TemporaryDirectory() as td:
            for name in mu.PLAYER_FILES.values():
                (Path(td) / name).write_bytes(b'abc')
            self.assertEqual(self.run_gate(manifest(base=prev_manifest()), player_dir=td)[0], [])
            (Path(td) / mu.PLAYER_FILES['android']).write_bytes(b'new')
            problems, _ = self.run_gate(manifest(base=prev_manifest()), player_dir=td)
            self.assertEqual(problems, ['player android: the line does not match Horizon-Play.apk of --player-assets'])

    def test_older_versions_are_warnings_only(self):
        older = {'1.2.0': {'de': sha('1.2.0', 'de')}}
        problems, warnings = self.run_gate(manifest(base=prev_manifest()), older=older)
        self.assertEqual(problems, [])
        self.assertTrue(any('older 1.2.0 de' in w for w in warnings))
        # an older disc reached through the previous release's edges is fine
        problems, warnings = self.run_gate(manifest(base=prev_manifest()), older={OLD: {'de': discs(OLD)['de']}})
        self.assertFalse(any('older' in w for w in warnings))

    def test_unreadable_manifest_fails(self):
        problems, _ = self.run_gate('not a manifest\n')
        self.assertTrue(problems[0].startswith('release manifest unreadable'))


def package_manifest(path, version, outputs):
    path.write_text(json.dumps({'version': version, 'default': 'everything',
                                'variants': {'everything': {'outputs': {k: {'sha1': v} for k, v in outputs.items()}}}}))
    return path


def disc_folder(folder, version, prefix='everything-'):
    """Fourteen tiny discs and their SHA-1s."""
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for key in rd.KEYS:
        data = f'{version} {key}'.encode() * 50
        (folder / f'{prefix}{key}.bin').write_bytes(data)
        out[key] = hashlib.sha1(data).hexdigest()
    return out


class Cache(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name)
        self.cache = self.root / 'cache'

    def cut(self, version):
        src = self.root / ('cut-' + version)
        outputs = disc_folder(src / 'reconstructed', version)
        pm = package_manifest(src / 'manifest.json', version, outputs)
        return src, outputs, pm

    def test_store_and_check(self):
        src, outputs, pm = self.cut(PREV)
        (src / 'm.txt').write_text(prev_manifest())
        dest = rd.store(self.cache, PREV, src / 'reconstructed', pm, src / 'm.txt')
        self.assertEqual(rd.check_cache(self.cache, PREV), [])
        idx = rd.index(self.cache, PREV)
        self.assertEqual({k: v['sha1'] for k, v in idx['discs'].items()}, outputs)
        self.assertEqual((dest / mu.MANIFEST_NAME).read_text(), prev_manifest())
        # a copy, not a hardlink: rewriting the cut's folder does not touch the cache
        self.assertEqual((src / 'reconstructed/everything-us.bin').stat().st_nlink, 1)
        self.assertEqual(rd.cached_versions(self.cache), [PREV])
        self.assertEqual(rd.store(self.cache, PREV, src / 'reconstructed', pm), dest)   # again: idempotent

    def test_store_takes_plain_key_names(self):
        src = self.root / 'rebuilt'
        outputs = disc_folder(src, PREV, prefix='')
        rd.store(self.cache, PREV, src, package_manifest(self.root / 'pm.json', PREV, outputs))
        self.assertEqual(rd.check_cache(self.cache, PREV), [])

    def test_store_refuses_wrong_bytes_version_or_missing_disc(self):
        src, outputs, pm = self.cut(PREV)
        (src / 'reconstructed/everything-es.bin').write_bytes(b'other')
        with self.assertRaisesRegex(RuntimeError, 'everything-es.bin: SHA-1'):
            rd.store(self.cache, PREV, src / 'reconstructed', pm)
        self.assertIsNone(rd.index(self.cache, PREV))
        with self.assertRaisesRegex(RuntimeError, 'not v9.9.9'):
            rd.store(self.cache, '9.9.9', src / 'reconstructed', pm)
        (src / 'reconstructed/everything-es.bin').unlink()
        with self.assertRaisesRegex(RuntimeError, 'no everything-es.bin'):
            rd.store(self.cache, PREV, src / 'reconstructed', pm)
        short = dict(outputs)
        del short['it']
        with self.assertRaisesRegex(RuntimeError, 'no output for it'):
            rd.store(self.cache, PREV, src / 'reconstructed', package_manifest(self.root / 's.json', PREV, short))

    def test_check_cache_failures(self):
        self.assertIn('not cached', rd.check_cache(self.cache, PREV)[0])
        src, _, pm = self.cut(PREV)
        rd.store(self.cache, PREV, src / 'reconstructed', pm)
        (self.cache / PREV / 'de+dw3-us.bin').unlink()
        (self.cache / PREV / 'us.bin').write_bytes(b'short')
        self.assertEqual(rd.check_cache(self.cache, PREV),
                         [f'{PREV} us: us.bin missing or of another size', f'{PREV} de+dw3-us: de+dw3-us.bin missing or of another size'])

    def test_gate_release_on_files(self):
        src, prev_out, pm = self.cut(PREV)
        (src / 'm.txt').write_text(prev_manifest().replace(discs(PREV)['us'], prev_out['us']))
        rd.store(self.cache, PREV, src / 'reconstructed', pm, src / 'm.txt')
        new_src, new_out, new_pm = self.cut(NEW)
        text = manifest(prev_out, new_out, base=(src / 'm.txt').read_text())
        (self.root / 'new.txt').write_text(text)
        problems, warnings, version = rd.gate_release(self.root / 'new.txt', new_pm, self.cache, PREV)
        self.assertEqual((problems, version), ([], NEW))
        (self.root / 'new.txt').write_text(manifest(prev_out, new_out, skip=('it',), base=(src / 'm.txt').read_text()))
        problems, _, _ = rd.gate_release(self.root / 'new.txt', new_pm, self.cache, PREV)
        self.assertEqual(problems, [f'missing update edge: {PREV} it ({prev_out["it"]})'])
        # the previous version's cache loses a disc: the gate says how to rebuild it
        (self.cache / PREV / 'it.bin').unlink()
        problems, _, _ = rd.gate_release(self.root / 'new.txt', new_pm, self.cache, PREV)
        self.assertTrue(any('are unknown' in p for p in problems))
        self.assertTrue(any('dwpatch.py apply' in p and 'release_discs.py store 1.2.2' in p for p in problems))
        # ... unless --update-from holds the discs under their key names
        self.assertEqual(rd.gate_release(self.root / 'new.txt', new_pm, self.cache, PREV, prev_dir=self.root / 'none')[0][0][:30],
                         problems[0][:30])

    def test_previous_version_from_cache_without_tags(self):
        for v in ('1.2.0', '1.2.2', '1.3.0'):
            src, _, pm = self.cut(v)
            rd.store(self.cache, v, src / 'reconstructed', pm)
        with mock.patch.object(rd.subprocess, 'run', return_value=mock.Mock(stdout='')):
            self.assertEqual(rd.previous_version('1.2.3', self.cache), '1.2.2')
        with mock.patch.object(rd.subprocess, 'run', return_value=mock.Mock(stdout='v1.2.1\nv1.2.3\nv0.9.9\nvbad\n')):
            self.assertEqual(rd.previous_version('1.2.3', self.cache), '1.2.1')

    def test_cli(self):
        src, _, pm = self.cut(PREV)
        self.assertEqual(rd.main(['store', PREV, str(src / 'reconstructed'), str(pm), '--cache', str(self.cache)]), 0)
        self.assertEqual(rd.main(['check-cache', PREV, '--cache', str(self.cache)]), 0)
        self.assertEqual(rd.main(['check-cache', NEW, '--cache', str(self.cache)]), 1)


class ReleaseWiring(unittest.TestCase):
    """tools/release.py: the gate helper, its recorded override, the disc cache step and the --update-from default."""

    def setUp(self):
        import release
        self.release = release
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name)
        self.cache = self.root / 'cache'
        prev = self.root / 'prev'
        self.prev = disc_folder(prev, PREV)
        self.prev_text = manifest(discs(OLD), self.prev, PREV)
        (prev / 'm.txt').write_text(self.prev_text)
        rd.store(self.cache, PREV, prev, package_manifest(prev / 'pm.json', PREV, self.prev), prev / 'm.txt')
        self.out = self.root / 'out'
        self.new = disc_folder(self.out / 'reconstructed', NEW)
        (self.out / 'package').mkdir()
        package_manifest(self.out / 'package/manifest.json', NEW, self.new)
        (self.out / 'update').mkdir()

    def args(self, **kw):
        a = dict(update_from=self.cache / PREV, release_discs=self.cache, player_assets=None,
                 allow_missing_update_edges=False)
        a.update(kw)
        return argparse.Namespace(**a)

    def write(self, **kw):
        (self.out / 'update/horizon-update.txt').write_text(manifest(self.prev, self.new, base=self.prev_text, **kw))

    def test_gate_passes_and_records(self):
        self.write()
        self.release.audit_update_edges(self.args(), self.out)
        rec = json.loads((self.out / 'update-edges.json').read_text())
        self.assertEqual((rec['passed'], rec['allow_missing_update_edges'], rec['version']), (True, False, NEW))

    def test_gate_fails_without_the_flag(self):
        self.write(skip=('es', 'jp1+dw3-us'))
        with self.assertRaisesRegex(RuntimeError, r'update edges gate failed[\s\S]*1.2.2 es[\s\S]*1.2.2 jp1\+dw3-us'):
            self.release.audit_update_edges(self.args(), self.out)
        self.assertFalse(json.loads((self.out / 'update-edges.json').read_text())['passed'])

    def test_flag_overrides_and_is_recorded(self):
        self.write(skip=('es',))
        self.release.audit_update_edges(self.args(allow_missing_update_edges=True), self.out)
        rec = json.loads((self.out / 'update-edges.json').read_text())
        self.assertEqual((rec['passed'], rec['allow_missing_update_edges']), (False, True))
        self.assertEqual(rec['problems'], [f'missing update edge: {PREV} es ({self.prev["es"]})'])

    def test_cut_without_update_step_fails_the_gate(self):
        with self.assertRaisesRegex(RuntimeError, 'no update manifest'):
            self.release.audit_update_edges(self.args(update_from=None), self.out)

    def test_store_and_published_manifest(self):
        self.write()
        self.release.store_release_discs(self.args(), self.out, self.out / 'reconstructed')
        self.assertEqual(rd.check_cache(self.cache, NEW), [])
        self.assertEqual(json.loads((self.out / 'release-discs.json').read_text())['version'], NEW)
        (self.out / 'update/horizon-update.txt').write_text('published\n')
        self.release.keep_published_manifest(self.args(), self.out)
        self.assertEqual((self.cache / NEW / mu.MANIFEST_NAME).read_text(), 'published\n')

    def test_older_cached_version_gets_a_direct_edge_when_stranded(self):
        older = self.root / 'older'
        old = disc_folder(older, '1.2.0')
        rd.store(self.cache, '1.2.0', older, package_manifest(older / 'pm.json', '1.2.0', old))
        self.write()
        found = self.release.older_direct_edges(self.args(), self.out, self.out / 'update/horizon-update.txt')
        self.assertEqual(sorted(k for _, k, _ in found), sorted(rd.KEYS))
        # reached through a published chain: no direct edge
        m = mu.Manifest.load(self.out / 'update/horizon-update.txt')
        for key in rd.KEYS:
            m.edges.append(edge(old[key], self.prev[key], PREV))
        m.save(self.out / 'update/horizon-update.txt')
        self.assertEqual(self.release.older_direct_edges(self.args(), self.out, self.out / 'update/horizon-update.txt'), [])

    def test_pages_prepare_gate(self):
        import release_pages
        def pages(**kw):
            a = dict(update=self.out / 'update', package=self.out / 'package', release_discs=self.cache,
                     allow_missing_update_edges=False)
            a.update(kw)
            return release_pages.update_gate(argparse.Namespace(**a))
        self.write()
        with mock.patch.object(rd, 'previous_version', return_value=PREV), mock.patch('sys.stderr'):
            self.assertTrue(pages()['passed'])
            with self.assertRaisesRegex(SystemExit, 'no --update folder'):
                pages(update=None)
            self.write(skip=('us+dw3-us',))
            with self.assertRaisesRegex(SystemExit, f'missing update edge: {PREV} us\\+dw3-us'):
                pages()
            record = pages(allow_missing_update_edges=True)
        self.assertEqual((record['passed'], record['allow_missing_update_edges']), (False, True))
        self.assertEqual(record['problems'], [f'missing update edge: {PREV} us+dw3-us ({self.prev["us+dw3-us"]})'])

    def run_main(self, argv):
        seen = {}
        def pipeline(a, r):
            seen['a'] = a
        with mock.patch.object(self.release, 'pipeline', pipeline), \
                mock.patch.object(self.release.Run, 'summary', lambda *x: None), \
                mock.patch.object(rd, 'previous_version', return_value=PREV):
            code = self.release.main([*argv, '--release-discs', str(self.cache), '--out', str(self.root / 'cut')])
        return code, seen.get('a')

    def test_tagged_cut_defaults_update_from_to_the_cache(self):
        code, a = self.run_main(['v' + NEW])
        self.assertEqual((code, a.update_from), (0, self.cache / PREV))
        code, a = self.run_main([])   # a dev cut: no default
        self.assertIsNone(a.update_from)

    def test_tagged_cut_stops_at_once_when_previous_discs_are_incomplete(self):
        (self.cache / PREV / 'fr.bin').unlink()
        with mock.patch('sys.stderr'), self.assertRaises(SystemExit):
            self.run_main(['v' + NEW])
        code, a = self.run_main(['v' + NEW, '--allow-missing-update-edges'])
        self.assertEqual((code, a.update_from, a.allow_missing_update_edges), (0, None, True))


if __name__ == '__main__':
    unittest.main()
