#!/usr/bin/env python3
"""Tests of the patcher's steps kept between runs (tools/patcher/dwpatch.py StepStore): the folder per system, the
package's step checksums per pin, the store left out without a table, with --no-cache or on a full disk, the old files
removed after a good run, clear-cache, and a hole that comes out different with kept steps building everything again.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'patcher'))
import dwpatch as dw  # noqa: E402


def write(path, data=b''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


class Folder(unittest.TestCase):
    def test_patcher_home_first(self):
        with mock.patch.dict(os.environ, {'HORIZON_PATCHER_HOME': os.path.join('h', 'p')}):
            self.assertEqual(dw.step_store_dir(), os.path.join('h', 'p', 'cache', 'derive-steps'))

    def test_linux_xdg(self):
        env = {'XDG_CACHE_HOME': os.path.join('x', 'c')}
        with mock.patch.dict(os.environ, env), mock.patch.object(dw.os, 'name', 'posix'), \
                mock.patch.object(dw.sys, 'platform', 'linux'):
            os.environ.pop('HORIZON_PATCHER_HOME', None)
            self.assertEqual(dw.step_store_dir(), os.path.join('x', 'c', 'horizon-patcher', 'derive-steps'))

    def test_macos_caches(self):
        with mock.patch.dict(os.environ, {}), mock.patch.object(dw.os, 'name', 'posix'), \
                mock.patch.object(dw.sys, 'platform', 'darwin'):
            os.environ.pop('HORIZON_PATCHER_HOME', None)
            self.assertTrue(dw.step_store_dir().endswith(os.path.join('Library', 'Caches', 'Horizon Patcher',
                                                                      'derive-steps')))

    def test_windows_local_app_data(self):
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': 'L'}), mock.patch.object(dw.os, 'name', 'nt'):
            os.environ.pop('HORIZON_PATCHER_HOME', None)
            self.assertEqual(dw.step_store_dir(), os.path.join('L', 'Horizon Patcher', 'derive-steps'))


class Tables(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_step_table_needs_every_step(self):
        self.assertEqual(dw.step_table({'steps': {'a': {'sha1': {'x': '1'}}}}), {'a': {'x': '1'}})
        self.assertIsNone(dw.step_table({'steps': {'a': {'sha1': {'x': '1'}}, 'b': {}}}))
        self.assertIsNone(dw.step_table({'steps': {}}))

    def test_tables_shared_and_loaded_per_pin(self):
        us, jp = {'a': {'x': '1'}}, {'a': {'x': '2'}}
        pins = dw.write_step_tables(self.tmp.name, {'us': us, 'eu': us, 'jp1': jp, 'jp1+dw3-us': None})
        with open(os.path.join(self.tmp.name, dw.STEP_TABLES)) as f:
            self.assertEqual(len(json.load(f)['tables']), 2)
        self.assertEqual(set(pins), {'us', 'eu', 'jp1'})
        self.assertEqual(dw.load_step_table(self.tmp.name, 'eu'), us)
        self.assertEqual(dw.load_step_table(self.tmp.name, 'jp1'), jp)
        self.assertIsNone(dw.load_step_table(self.tmp.name, 'jp1+dw3-us'))
        self.assertIsNone(dw.load_step_table(os.path.join(self.tmp.name, 'none'), 'us'))     # an older package

    def test_collect_maps_pins_to_their_runs(self):
        work = self.tmp.name

        def run(root, table):
            write(os.path.join(root, 'tools', 'derive', 'recipes', 'everything.json'),
                  json.dumps({'environment': {'NAME': 'all'}}).encode())
            write(os.path.join(root, 'build', 'all', 'derived', 'manifest.json'),
                  json.dumps({'steps': {s: {'sha1': h} for s, h in table.items()}}).encode())
        run(os.path.join(work, 'verify'), {'a': {'x': 'us'}})
        run(os.path.join(work, 'jp1', 'derive', 'root'), {'a': {'x': 'jp'}})
        run(os.path.join(work, 'dw3', 'us', 'derive', 'root'), {'a': {'x': 'us3'}})
        t = dw.collect_step_tables(work, 'everything', ['us', 'eu', 'jp1'], {'jp1'}, ['dw3'])
        self.assertEqual(t['us'], {'a': {'x': 'us'}})
        self.assertEqual(t['eu'], {'a': {'x': 'us'}})
        self.assertEqual(t['jp1'], {'a': {'x': 'jp'}})
        self.assertEqual(t['eu+dw3'], {'a': {'x': 'us3'}})
        self.assertIsNone(t['jp1+dw3'])                 # no run of its own (variantreuse): no table


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rel = os.path.join(self.tmp.name, 'rel')
        self.folder = os.path.join(self.tmp.name, 'store')
        os.makedirs(self.rel)
        dw.write_step_tables(self.rel, {'us': {'a': {'x': 'aa11'}}})
        self.say = mock.patch.object(dw, 'say', lambda *a, **k: None)
        self.say.start()

    def tearDown(self):
        self.say.stop()
        self.tmp.cleanup()

    def args(self, **kw):
        return argparse.Namespace(**dict(dict(no_cache=False, cache=self.folder), **kw))

    def test_none_without_table_or_with_no_cache(self):
        self.assertIsNone(dw.StepStore.for_apply(self.args(no_cache=True), self.rel, 'us'))
        self.assertIsNone(dw.StepStore.for_apply(self.args(), self.rel, 'jp1'))
        self.assertIsNotNone(dw.StepStore.for_apply(self.args(), self.rel, 'us'))
        self.assertIsNotNone(dw.StepStore.for_apply(argparse.Namespace(cache=self.folder), self.rel, 'us'))

    def test_full_disk_empties_the_store(self):
        write(os.path.join(self.folder, 'objects', 'aa', 'aa11'), b'x')
        usage = types.SimpleNamespace(free=dw.STORE_FREE - 1)
        with mock.patch.object(dw.shutil, 'disk_usage', return_value=usage):
            self.assertIsNone(dw.StepStore.for_apply(self.args(), self.rel, 'us'))
        self.assertFalse(os.path.exists(os.path.join(self.folder, 'objects')))

    def test_arguments(self):
        s = dw.StepStore.for_apply(self.args(), self.rel, 'us')
        work = os.path.join(self.tmp.name, 'work')
        os.makedirs(work)
        args = s.arguments(work)
        self.assertEqual(args[:2], ['--keep', s.folder])
        with open(args[3]) as f:
            self.assertEqual(json.load(f), {'a': {'x': 'aa11'}})
        s.forget()
        self.assertEqual(s.arguments(work), ['--keep', s.folder])

    def test_tidy_keeps_only_the_release_files(self):
        write(os.path.join(self.folder, 'objects', 'aa', 'aa11'), b'x')
        write(os.path.join(self.folder, 'objects', 'bb', 'bb22'), b'y')
        write(os.path.join(self.folder, 'objects', 'aa', 'aa11.123.tmp'), b'z')
        dw.StepStore.for_apply(self.args(), self.rel, 'us').tidy()
        left = sorted(f for _, _, fs in os.walk(os.path.join(self.folder, 'objects')) for f in fs)
        self.assertEqual(left, ['aa11'])

    def test_tree_keeps_build_of_the_same_pin_only(self):
        s = dw.StepStore.for_apply(self.args(), self.rel, 'us')
        root = s.root()
        write(os.path.join(root, 'build', 'r', 'made.bin'), b'm')
        write(os.path.join(root, 'extracted', 'DISC.BIN'), b'player')
        write(os.path.join(root, 'tools', 'derive', 'x.py'), b'bundle')
        s.release()
        s = dw.StepStore.for_apply(self.args(), self.rel, 'us')
        self.assertEqual(s.root(), root)
        s.release()
        self.assertEqual(os.listdir(root), ['build'])
        self.assertTrue(os.path.isfile(os.path.join(root, 'build', 'r', 'made.bin')))
        dw.write_step_tables(self.rel, {'us': {'a': {'x': 'aa11'}}, 'jp1': {'a': {'x': 'cc33'}}})
        other = dw.StepStore.for_apply(self.args(), self.rel, 'jp1')
        self.assertEqual(os.listdir(other.root()), [])           # (another disc's build: nothing of it is kept)

    def test_forget_and_tidy_empty_the_tree(self):
        s = dw.StepStore.for_apply(self.args(), self.rel, 'us')
        write(os.path.join(s.root(), 'build', 'made.bin'), b'm')
        write(os.path.join(s.tree, 'root', 'extracted', 'DISC.BIN'), b'player')
        s.tidy()
        self.assertEqual(os.listdir(os.path.join(s.tree, 'root')), ['build'])
        s.forget()
        self.assertFalse(os.path.exists(s.tree))
        self.assertEqual(os.listdir(s.root()), [])

    def test_one_apply_at_a_time(self):
        first = dw.StepStore.for_apply(self.args(), self.rel, 'us')
        self.assertIsNotNone(first)
        self.assertIsNone(dw.StepStore.for_apply(self.args(), self.rel, 'us'))   # (the window's while a command runs)
        with self.assertRaises(dw.PatchError):
            dw.cmd_clear_cache(self.args())
        first.release()
        second = dw.StepStore.for_apply(self.args(), self.rel, 'us')
        self.assertIsNotNone(second)
        second.release()
        dw.cmd_clear_cache(self.args())

    def test_clear_cache(self):
        write(os.path.join(self.folder, 'objects', 'aa', 'aa11'), b'xyz')
        write(os.path.join(self.folder, 'tree', 'root', 'build', 'f'), b'ab')
        self.assertEqual(dw.clear_step_store(self.folder), 5)
        self.assertFalse(os.path.exists(os.path.join(self.folder, 'objects')))
        self.assertFalse(os.path.exists(os.path.join(self.folder, 'tree')))
        self.assertFalse(dw._main(['clear-cache', '--cache', self.folder]))


class Fallback(unittest.TestCase):
    """local_holes3: kept steps that give a hole other bytes than the release's build everything again."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rel = os.path.join(self.tmp.name, 'rel')
        self.work = os.path.join(self.tmp.name, 'work')
        os.makedirs(self.rel); os.makedirs(self.work)
        dw.write_step_tables(self.rel, {'us': {'a': {'x': 'aa11'}}})
        self.folder = os.path.join(self.tmp.name, 'store')
        write(os.path.join(self.folder, 'objects', 'aa', 'aa11'), b'kept')
        good = os.path.join(self.tmp.name, 'good.bin'); write(good, b'good')
        bad = os.path.join(self.tmp.name, 'bad.bin'); write(bad, b'bad')
        self.files = {'good': {'F.BIN': good}, 'bad': {'F.BIN': bad}}
        self.v = {'local': {'builder': 'derive'},
                  'holes': [{'id': 0, 'file': 'F.BIN', 'sha1': hashlib.sha1(b'good').hexdigest()}]}
        self.base = types.SimpleNamespace(key='us', pin='us')
        self.a = argparse.Namespace(no_cache=False, cache=self.folder, source_disc=None)
        self.say = mock.patch.object(dw, 'say', lambda *a, **k: None)
        self.say.start()

    def tearDown(self):
        self.say.stop()
        self.tmp.cleanup()

    def run_with(self, results):
        calls = []

        def derive_holes(rel, m, v, base, work, source_discs=None, store=None):
            calls.append(list(store.arguments(work)) if store else None)
            r = results[len(calls) - 1]
            if isinstance(r, Exception):
                raise r
            if store:
                store.kept = ['a'] if store.use else []
            return self.files[r]
        with mock.patch.object(dw, 'derive_holes', derive_holes):
            holes = dw.local_holes3({}, self.v, self.base, self.rel, self.work, self.a)
        return holes, calls

    def test_kept_steps_good(self):
        holes, calls = self.run_with(['good'])
        self.assertEqual(holes, {0: b'good'})
        self.assertEqual(len(calls), 1)
        self.assertIn('--reuse', calls[0])

    def test_bad_hole_with_kept_steps_builds_again_without_them(self):
        holes, calls = self.run_with(['bad', 'good'])
        self.assertEqual(holes, {0: b'good'})
        self.assertIn('--reuse', calls[0])
        self.assertNotIn('--reuse', calls[1])
        self.assertIn('--keep', calls[1])

    def test_derive_failing_with_kept_steps_builds_again(self):
        holes, calls = self.run_with([dw.PatchError('boom'), 'good'])
        self.assertEqual(holes, {0: b'good'})
        self.assertEqual(len(calls), 2)

    def test_bad_twice_is_the_error(self):
        with self.assertRaises(dw.PatchError):
            self.run_with(['bad', 'bad'])

    def test_no_cache_is_one_plain_run(self):
        self.a.no_cache = True
        with self.assertRaises(dw.PatchError):
            self.run_with(['bad', 'good'])


class Applies(unittest.TestCase):
    """Three applies through the real local_holes3, derive_holes and StepStore (derive_run stands in for derive build):
    the build and its run records stay in the store's tree across runs, a fallback included."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rel = os.path.join(self.tmp.name, 'rel')
        os.makedirs(os.path.join(self.rel, 'bundle'))
        write(os.path.join(self.rel, 'bundle', 'tools', 'x.py'), b'tool')
        dw.write_step_tables(self.rel, {'us': {'a': {'F.BIN': hashlib.sha1(b'good').hexdigest()}}})
        self.folder = os.path.join(self.tmp.name, 'store')
        self.v = {'local': {'builder': 'derive', 'recipe': 'r'},
                  'holes': [{'id': 0, 'file': 'F.BIN', 'sha1': hashlib.sha1(b'good').hexdigest()}]}
        self.m = {'extract': ['DISC.BIN']}
        self.base = types.SimpleNamespace(key='us', pin='us', data=lambda q: b'player')
        self.a = argparse.Namespace(no_cache=False, cache=self.folder, source_disc=None)
        self.say = mock.patch.object(dw, 'say', lambda *a, **k: None)
        self.say.start()

    def tearDown(self):
        self.say.stop()
        self.tmp.cleanup()

    def apply(self, results):
        calls = []

        def derive_run(root, recipe, facts, jobs=None, source_discs=None, extra=()):
            r = results[len(calls)]
            calls.append(dict(extra=list(extra), root=root, had=sorted(os.listdir(os.path.join(root, 'build')))
                              if os.path.isdir(os.path.join(root, 'build')) else []))
            self.assertTrue(os.path.isfile(os.path.join(root, 'extracted', 'DISC.BIN')))
            out = os.path.join(root, 'build', 'r')
            kept = '--reuse' in extra and os.path.isfile(os.path.join(out, 'derived', 'kept', 'a.json'))
            write(os.path.join(out, 'F.BIN'), r.encode())
            write(os.path.join(out, 'derived', 'kept', 'a.json'), b'{}')
            return dict(steps={'a': dict(kept=kept)}, files={'F.BIN': dict(file='F.BIN')}), out
        work = os.path.join(self.tmp.name, 'work')
        os.makedirs(work, exist_ok=True)
        with mock.patch.object(dw, 'derive_run', derive_run):
            holes = dw.local_holes3(self.m, self.v, self.base, self.rel, work, self.a)
        return holes, calls

    def test_the_tree_outlives_a_fallback(self):
        holes, calls = self.apply(['good'])
        self.assertEqual(holes, {0: b'good'})
        tree = os.path.join(self.folder, 'tree', 'root')
        self.assertEqual(sorted(os.listdir(tree)), ['build'])        # (the bundle and the disc's files are gone)
        holes, calls = self.apply(['bad', 'good'])                      # (kept steps went wrong: everything again)
        self.assertIn('--reuse', calls[0]['extra'])
        self.assertEqual(calls[0]['had'], ['r'])
        self.assertNotIn('--reuse', calls[1]['extra'])
        self.assertEqual(calls[1]['had'], [])                           # (the fallback starts from an empty tree)
        self.assertEqual(holes, {0: b'good'})
        holes, calls = self.apply(['good'])                             # (the fallback's build is kept for the next)
        self.assertIn('--reuse', calls[0]['extra'])
        self.assertEqual(calls[0]['had'], ['r'])
        self.assertTrue(os.path.isfile(os.path.join(tree, 'build', 'r', 'derived', 'kept', 'a.json')))


if __name__ == '__main__':
    unittest.main()
