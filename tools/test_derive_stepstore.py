#!/usr/bin/env python3
"""Tests of the steps kept between runs (tools/derive/stepstore.py): a file in the store is whole and has the SHA-1 it
is named by, a damaged one is not put back (and goes), choose() keeps a step only with every file and sends back a later
writer of a shared file whose earlier step is made again, and reuse() puts the files back with the step's manifest entry.
"""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools', 'patcher'))
from tools.derive import stepstore as S  # noqa: E402
import variantreuse  # noqa: E402


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def step(name, after=(), outputs=()):
    return types.SimpleNamespace(NAME=name, AFTER=tuple(after), DESCRIPTION=name,
                                 outputs=lambda ctx, o=tuple(outputs): [(rel, disc) for rel, disc in o])


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, 'build', 'all')
        self.store = os.path.join(self.tmp.name, 'store')

    def tearDown(self):
        self.tmp.cleanup()

    def test_hashes_names_folders_with_slashes(self):
        write(os.path.join(self.out, 'a.bin'), b'a')
        write(os.path.join(self.out, 'dir', 'sub', 'b.bin'), b'b')
        h = S.hashes(self.out, ['a.bin', 'dir', 'missing.bin'])
        self.assertEqual(set(h), {'a.bin', 'dir/sub/b.bin'})
        self.assertEqual(sorted(S.hashes_names(self.out, ['a.bin', 'dir', 'missing.bin'])), sorted(h))

    def test_keep_then_restore(self):
        write(os.path.join(self.out, 'a.bin'), b'abc' * 1000)
        h = S.hashes(self.out, ['a.bin'])
        self.assertEqual(S.keep(self.store, self.out, h), 3000)
        self.assertEqual(S.keep(self.store, self.out, h), 0)            # already there: not copied again
        os.remove(os.path.join(self.out, 'a.bin'))
        self.assertTrue(S.restore(self.store, self.out, 'a.bin', h['a.bin']))
        self.assertEqual(open(os.path.join(self.out, 'a.bin'), 'rb').read(), b'abc' * 1000)
        self.assertEqual([f for _, _, fs in os.walk(self.store) for f in fs if f.endswith('.tmp')], [])

    def test_keep_skips_a_file_changed_since_it_was_hashed(self):
        write(os.path.join(self.out, 'a.bin'), b'one')
        h = S.hashes(self.out, ['a.bin'])
        write(os.path.join(self.out, 'a.bin'), b'two')
        S.keep(self.store, self.out, h)
        self.assertFalse(os.path.exists(S.object_path(self.store, h['a.bin'])))
        self.assertEqual([f for _, _, fs in os.walk(self.store) for f in fs], [])

    def test_keep_leaves_no_partial_object(self):
        write(os.path.join(self.out, 'a.bin'), b'x' * 10)
        h = S.hashes(self.out, ['a.bin'])
        real = os.replace
        with mock.patch.object(S.os, 'replace', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                S.keep(self.store, self.out, h)
        self.assertEqual([f for _, _, fs in os.walk(self.store) for f in fs], [])
        self.assertIs(os.replace, real)

    def test_damaged_object_is_not_restored_and_goes(self):
        write(os.path.join(self.out, 'a.bin'), b'good')
        h = S.hashes(self.out, ['a.bin'])
        S.keep(self.store, self.out, h)
        write(S.object_path(self.store, h['a.bin']), b'bad!')
        os.remove(os.path.join(self.out, 'a.bin'))
        self.assertFalse(S.restore(self.store, self.out, 'a.bin', h['a.bin']))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'a.bin')))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'a.bin.restoring')))
        self.assertFalse(os.path.exists(S.object_path(self.store, h['a.bin'])))
        self.assertFalse(S.restore(self.store, self.out, 'a.bin', h['a.bin']))     # missing: False too

    def objects(self, *shas):
        for sha in shas:
            write(S.object_path(self.store, sha), b'')

    def choose(self, mods, table):
        for n, files in table.items():            # (each step last ran here with the release's files)
            S.record_run(self.out, n, files)
        return S.choose(mods, table, self.store, self.out)

    def test_choose_needs_the_last_run_here_to_have_made_those_files(self):
        mods = [step('a'), step('b')]
        self.objects('1', '2')
        table = {'a': {'a.bin': '1'}, 'b': {'b.bin': '2'}}
        S.record_run(self.out, 'a', {'a.bin': '1'})
        S.record_run(self.out, 'b', {'b.bin': 'other'})
        self.assertEqual(S.choose(mods, table, self.store, self.out), ['a'])
        S.forget_run(self.out, 'a')                # (a started again and stopped half way)
        self.assertEqual(S.choose(mods, table, self.store, self.out), [])

    def test_choose_needs_every_file(self):
        mods = [step('a'), step('b', ['a'])]
        self.objects('1')
        table = {'a': {'a.bin': '1'}, 'b': {'b.bin': '2'}}
        self.assertEqual(self.choose(mods, table), ['a'])
        self.objects('2')
        self.assertEqual(self.choose(mods, table), ['a', 'b'])
        self.assertEqual(self.choose(mods, {'a': {'a.bin': '1'}}), ['a'])    # b not in the table: made

    def test_choose_sends_back_a_later_writer_of_a_shared_file(self):
        # models writes m.mmd, plan (after models) edits it in place; story is unrelated
        mods = [step('models'), step('story'), step('plan', ['models', 'story'])]
        self.objects('m1', 'm2', 's')
        table = {'models': {'m.mmd': 'm1'}, 'story': {'s.dws': 's'}, 'plan': {'m.mmd': 'm2'}}
        self.assertEqual(self.choose(mods, table), ['models', 'story', 'plan'])
        # story made again: plan comes after it, and plan's edit of m.mmd must start from models' file
        os.remove(S.object_path(self.store, 's'))
        self.assertEqual(self.choose(mods, table), ['models'])
        # models made again: plan too
        self.objects('s')
        os.remove(S.object_path(self.store, 'm1'))
        self.assertEqual(self.choose(mods, table), ['story'])

    def test_choose_reaches_a_fixpoint(self):
        # b writes x, c edits it after b, d edits it after c; a (made again: its object is missing) comes before c
        # only: b is kept (its files are the release's, whatever a does), c goes back, and so does d, after c
        mods = [step('a'), step('b'), step('c', ['a', 'b']), step('d', ['c'])]
        self.objects('x1', 'x2', 'x3')
        table = {'a': {'a.bin': 'a'}, 'b': {'x': 'x1'}, 'c': {'x': 'x2'}, 'd': {'x': 'x3'}}
        self.assertEqual(self.choose(mods, table), ['b'])
        self.objects('a')
        self.assertEqual(self.choose(mods, table), ['a', 'b', 'c', 'd'])

    def ctx(self):
        out = self.out
        return types.SimpleNamespace(out=out, root=self.tmp.name, path=lambda *p: os.path.join(out, *p))

    def test_reuse_puts_files_back_with_the_entry(self):
        mods = [step('a', outputs=[('a.bin', 'A.BIN'), ('dir', None), ('../all-maps/m.bin', None)])]
        write(os.path.join(self.out, 'a.bin'), b'a')
        write(os.path.join(self.out, 'dir', 'x.bin'), b'x')
        write(os.path.join(self.out + '-maps', 'm.bin'), b'm')
        table = {'a': S.hashes(self.out, ['a.bin', 'dir', '../all-maps/m.bin'])}
        S.keep(self.store, self.out, table['a'])
        for p in ('a.bin', os.path.join('dir', 'x.bin'), os.path.join('..', 'all-maps', 'm.bin')):
            os.remove(os.path.join(self.out, p))
        S.record_run(self.out, 'a', table['a'])
        got = S.reuse(self.ctx(), mods, table, self.store)
        name, files, s = got['a'][0]
        self.assertEqual(name, 'a')
        self.assertTrue(s['kept'])
        self.assertEqual(s['sha1'], table['a'])
        self.assertEqual(files['A.BIN']['sha1'], table['a']['a.bin'])
        self.assertEqual(open(os.path.join(self.out + '-maps', 'm.bin'), 'rb').read(), b'm')
        self.assertTrue(os.path.exists(os.path.join(self.out, 'derived', 'logs', 'a.log')))

    def test_reuse_refuses_a_file_outside_the_build(self):
        mods = [step('a', outputs=[('a.bin', None)])]
        self.objects('e')
        S.record_run(self.out, 'a', {'../../evil.bin': 'e'})
        with self.assertRaises(SystemExit):
            S.reuse(self.ctx(), mods, {'a': {'../../evil.bin': 'e'}}, self.store)

    def test_reuse_puts_back_the_partner_headroom_files(self):
        # (species writes them to build/partner-headroom, beside the build folder; plan names them)
        rel = '../partner-headroom/113-x.MMD'
        mods = [step('a', outputs=[(rel, None)])]
        write(os.path.join(self.out, rel), b'h')
        h = S.hashes(self.out, [rel])
        S.keep(self.store, self.out, h)
        os.remove(os.path.join(self.out, rel))
        S.record_run(self.out, 'a', h)
        S.reuse(self.ctx(), mods, {'a': h}, self.store)
        self.assertEqual(open(os.path.join(self.tmp.name, 'build', 'partner-headroom', '113-x.MMD'), 'rb').read(), b'h')

    def test_reuse_refuses_files_the_step_does_not_make(self):
        mods = [step('a', outputs=[('a.bin', None)])]
        write(os.path.join(self.out, 'a.bin'), b'a')
        h = S.hashes(self.out, ['a.bin'])
        write(os.path.join(self.out, 'b.bin'), b'b')
        h.update(S.hashes(self.out, ['b.bin']))
        S.keep(self.store, self.out, h)
        S.record_run(self.out, 'a', h)
        with self.assertRaises(SystemExit):
            S.reuse(self.ctx(), mods, {'a': h}, self.store)

    def test_worth_keeping_only_the_release_files(self):
        a = types.SimpleNamespace(reuse=None)
        self.assertTrue(S.worth_keeping(a, 'a', {'x': '1'}))
        t = os.path.join(self.tmp.name, 'table.json')
        with open(t, 'w') as f:
            f.write('{"a": {"x": "1"}}')
        a.reuse = t
        self.assertTrue(S.worth_keeping(a, 'a', {'x': '1'}))
        self.assertFalse(S.worth_keeping(a, 'a', {'x': '2'}))
        self.assertFalse(S.worth_keeping(a, 'b', {'x': '1'}))

    def test_source_readers_are_the_variant_reuse_ones(self):
        self.assertEqual(set(S.SOURCE_READERS), set(variantreuse.SOURCE_STEPS))
        steps = os.path.join(ROOT, 'tools', 'derive', 'steps')
        readers = {f[:-3] for f in os.listdir(steps) if f.endswith('.py')
                   and 'source-games' in open(os.path.join(steps, f), encoding='utf-8').read()}
        self.assertLessEqual(readers, set(S.SOURCE_READERS))


if __name__ == '__main__':
    unittest.main()
