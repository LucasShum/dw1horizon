"""Rejected model edits must leave the author's deltas and pins intact (temporary fixtures only)."""
import contextlib
import hashlib
import io
import importlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.models import edit as v


class ProviderPins(unittest.TestCase):
    def test_battle_repair_is_pinned_without_a_field_overlay(self):
        def species_file(out, sid, generate):
            base = Path(out).parent / 'imported-models'
            self.assertEqual((base / f'{sid}.MMD').read_bytes(), b'base model')
            final = Path(out).parent / 'battle.MMD'
            final.write_bytes(b'final battle model')
            return 'species.json', {'model': {'file': str(final)},
                                    'texture': {'file': str(base / f'{sid}.TIM')}}

        module = SimpleNamespace(species_file=species_file)
        spec = SimpleNamespace(loader=SimpleNamespace(exec_module=Mock()))
        with patch.object(v.importlib.util, 'spec_from_file_location', return_value=spec), \
                patch.object(v.importlib.util, 'module_from_spec', return_value=module), \
                patch.object(v, 'import_records', return_value={'289': {}}):
            actual = v.provider_pin(289, b'base model', b'texture')
        self.assertEqual(actual, [hashlib.sha1(b'final battle model').hexdigest(),
                                  hashlib.sha1(b'texture').hexdigest()])


class Put(unittest.TestCase):
    def test_rejected_field_overlay_preserves_deltas_and_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            row = dict(id=203, name='Veedramon')  # a gaits.py field overlay with reviewed source pins
            for kind, data in (('mmd', b'previous model'), ('tim', b'previous texture')):
                delta = v.modeldelta.encode(data, [b'source'])
                (root / (kind + '.mdelta')).write_bytes(delta)
                row[kind] = dict(delta=kind + '.mdelta', sources=[], delta_sha256=v.sha256(delta),
                                 sha256=v.sha256(data), size=len(data))
            manifest = root / 'models.json'
            manifest.write_text(json.dumps({'models': [row]}))
            edited = root / 'edited.MMD'
            edited.write_bytes(b'not a reviewed field model')
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            a = SimpleNamespace(id='203', mmd=str(edited), tim=None, force=False,
                                games_dir=td, no_species_pins=False)
            with patch.object(v, 'ROOT', root), patch.object(v, 'MODELS', manifest), \
                    patch.object(v, 'provider', return_value=SimpleNamespace(keep=lambda: None)), \
                    patch.object(v, 'importing', side_effect=lambda _: contextlib.nullcontext()), \
                    patch.object(v, 'sources_of', return_value=[b'source']), \
                    patch.object(v, 'species_pins', return_value=(None, {'imports': {}})), \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, 'No reviewed field-acting profile'):
                    v.cmd_put(a)
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})


class Twin(unittest.TestCase):
    """A twin species (another species' body, recoloured) is read through the twin and never stored on its own row."""
    twin = {'species': 211, 'recolour': 'twin_recolour'}

    def test_put_refuses_a_twin_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            manifest = Path(td) / 'models.json'
            manifest.write_text(json.dumps({'models': [dict(id=479, name='ChaosSeadramon')]}))
            before = manifest.read_bytes()
            a = SimpleNamespace(id='479', mmd=str(Path(td) / 'none.MMD'), tim=None, force=False)
            with patch.object(v, 'MODELS', manifest), \
                    patch.object(v, 'import_records', return_value={'479': {'twin': self.twin}}):
                with self.assertRaisesRegex(SystemExit, "species 211's body recoloured"):
                    v.cmd_put(a)
            self.assertEqual(before, manifest.read_bytes())

    def test_get_writes_the_twin_body_recoloured(self):
        with tempfile.TemporaryDirectory() as td:
            manifest = Path(td) / 'models.json'
            manifest.write_text(json.dumps({'models': [dict(id=211, name='MegaSeadramon'),
                                                       dict(id=479, name='ChaosSeadramon')]}))
            built = {211: (b'body', b'palette', None), 479: (b'stale own delta', b'stale', None)}
            recolour = SimpleNamespace(recolour=lambda tim: tim + b' recoloured')
            a = SimpleNamespace(id='479', out=td)
            with patch.object(v, 'MODELS', manifest), \
                    patch.object(v, 'import_records', return_value={'479': {'twin': self.twin}}), \
                    patch.object(v, 'build', side_effect=lambda _a, row: built[row['id']]), \
                    patch.object(v.importlib, 'import_module', return_value=recolour), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                v.cmd_get(a)
            self.assertEqual((Path(td) / '479-ChaosSeadramon.MMD').read_bytes(), b'body')
            self.assertEqual((Path(td) / '479-ChaosSeadramon.TIM').read_bytes(), b'palette recoloured')
            self.assertNotIn('store:', out.getvalue())


class Repin(unittest.TestCase):
    """`edit.py repin` moves a species' reviewed-input pins and nothing else (the committed files, edited in memory)."""
    GAITS = v.ROOT / 'tools/models/field_animations/gaits.py'
    NEW, POST = 'a' * 64, 'b' * 64

    def test_technique_repin_validates_provider_and_preserves_other_species(self):
        from tools.models import technique_timing
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = root / 'models.json'
            recipe = dict(source='Punch', source_sha256='a' * 64)
            row = dict(technique_timing={'Punch': recipe})
            other = ' "320": ' + json.dumps(row)
            registry.write_text('{\n "319": ' + json.dumps(row) + ',\n' + other + '\n}\n')
            source = SimpleNamespace(build=lambda: b'new proportion translations')

            def provider(*args):
                return technique_timing.program(source, 22, 54, recipe)

            with patch.object(v, 'ROOT', root), patch.object(v, 'IMPORTED_MODELS_SCRIPT', root / 'species.py'), \
                    patch.object(v, 'import_records', side_effect=lambda: json.loads(registry.read_text())), \
                    patch.object(v, 'provider_output', side_effect=provider), \
                    patch.object(technique_timing, 'program', return_value=b'validated clip') as program, \
                    contextlib.redirect_stdout(io.StringIO()):
                v.repin_technique_inputs(319, b'model', b'tim')
                self.assertEqual(program.call_args.args[3]['source_sha256'], v.sha256(source.build()))
                self.assertIn(other, registry.read_text())
                before = registry.read_bytes()
                with patch.object(v, 'provider_output', side_effect=ValueError('heap exceeded')):
                    with self.assertRaisesRegex(ValueError, 'heap exceeded'):
                        v.repin_technique_inputs(319, b'model', b'tim')
                self.assertEqual(before, registry.read_bytes())

    def test_followthrough_moves_while_retired_pace_stays_exact(self):
        from tools.models import variants
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            imports = root / 'content/models/imports'
            imports.mkdir(parents=True)
            (root / 'tools/models/field_animations').mkdir(parents=True)
            (root / 'content/species').mkdir()
            (root / 'content/species/239-gizamon.json').write_text(json.dumps({'model': {'skeleton': []}}))
            before, after = b'previous reviewed model', b'new finisher translation'
            old, new = v.sha256(before), v.sha256(after)
            manifests = {
                'MODELS': {'models': [dict(id=239, name='Gizamon')]},
                'PACE_ROWS': {'239': dict(source_sha256='e' * 64, base_generator='retired.generator')},
                'FOLLOWTHROUGH_ROWS': {'239': dict(source_sha256=old)},
                'CHIBI_ROWS': {}, 'CELEBRATION_ROWS': {}, 'NATIVE_ROWS': {}}
            paths = {}
            for key, value in manifests.items():
                path = imports / (key.lower() + '.json')
                path.write_text(json.dumps(value, indent=2) + '\n')
                paths[key] = path
            edited = root / 'edited.MMD'
            edited.write_bytes(after)
            pace_before = paths['PACE_ROWS'].read_bytes()
            args = SimpleNamespace(id='239', mmd=str(edited), tim=None)
            with patch.object(v, 'ROOT', root), patch.multiple(v, **paths), \
                    patch.object(v, 'PROFILE_MODULES', ()), \
                    patch.object(v, 'build', return_value=(before, b'texture', {})), \
                    patch.object(variants, 'overlay_input', side_effect=lambda sid, model, tim: model), \
                    contextlib.redirect_stdout(io.StringIO()):
                v.cmd_repin(args)
            self.assertEqual(json.loads(paths['FOLLOWTHROUGH_ROWS'].read_text())['239']['source_sha256'], new)
            self.assertEqual(paths['PACE_ROWS'].read_bytes(), pace_before)

    def test_profile_pin_moves_in_its_row_only(self):
        text = self.GAITS.read_text()
        old = json.loads(v.CHIBI_ROWS.read_text())['354']['source_sha256']
        moved = v.repin_profile(text, 354, old, self.NEW)
        changed = [(a, b) for a, b in zip(text.splitlines(), moved.splitlines()) if a != b]
        self.assertEqual(len(text.splitlines()), len(moved.splitlines()))
        self.assertEqual(len(changed), 1)
        self.assertTrue(changed[0][1].lstrip().startswith(f"354:dict(source='{self.NEW}'"))
        self.assertNotIn(old, moved)

    def test_profile_refuses_another_input_and_ignores_other_species(self):
        text = self.GAITS.read_text()
        with self.assertRaisesRegex(ValueError, 'not the current input'):
            v.repin_profile(text, 354, 'c' * 64, self.NEW)
        self.assertIsNone(v.repin_profile(text, 999, 'c' * 64, self.NEW))

    def test_chibi_row_moves_and_matches_the_new_input(self):
        rows = json.loads(v.CHIBI_ROWS.read_text())
        before = json.loads(json.dumps(rows))
        old = rows['354']['source_sha256']
        self.assertTrue(v.repin_chibi(rows, 354, old, self.NEW, self.POST))
        # chibi.build picks the one row whose source is the input
        self.assertEqual([sid for sid, row in rows.items() if row['source_sha256'] == self.NEW], ['354'])
        self.assertEqual(rows['354']['post_source_sha256'], self.POST)
        lines = [a != b for a, b in zip(json.dumps(before, indent=2).splitlines(), json.dumps(rows, indent=2).splitlines())]
        self.assertEqual(sum(lines), 2)
        with self.assertRaisesRegex(ValueError, 'not the current input'):
            v.repin_chibi(rows, 354, old, self.NEW, self.POST)
        self.assertFalse(v.repin_chibi(rows, 999, old, self.NEW, self.POST))

    def test_pace_row_moves_in_its_block_only(self):
        old = json.loads(v.PACE_ROWS.read_text())['263']['source_sha256']
        text = v.PACE_ROWS.read_text()
        moved = v.repin_pace(text, 263, old, self.NEW)
        self.assertEqual(json.loads(moved)['263']['source_sha256'], self.NEW)
        self.assertEqual(json.loads(moved)['263']['post_source_sha256'], self.NEW)
        after = json.loads(moved)
        after['263'] = json.loads(text)['263']
        self.assertEqual(after, json.loads(text))
        with self.assertRaisesRegex(ValueError, 'does not pin'):
            v.repin_pace(text, 263, 'c' * 64, self.NEW)
        self.assertIsNone(v.repin_pace(text, 999, old, self.NEW))

    def test_pace_row_with_a_base_generator_moves_its_source_and_post_source(self):
        text = v.PACE_ROWS.read_text()
        old = json.loads(text)['191']['source_sha256']
        with self.assertRaisesRegex(ValueError, 'base generator'):
            v.repin_pace(text, 191, old, self.NEW)
        moved = json.loads(v.repin_pace(text, 191, old, self.NEW, self.POST))
        self.assertEqual((moved['191']['source_sha256'], moved['191']['post_source_sha256']), (self.NEW, self.POST))
        before = json.loads(text)
        before['191'].update(source_sha256=self.NEW, post_source_sha256=self.POST)
        self.assertEqual(moved, before)

    def test_profile_line_of_a_generator_module_moves(self):
        text = "PROFILE = dict(\n    species=191, name='X',\n    source='" + 'e' * 64 + "',\n    parents=[])\n"
        self.assertEqual(v.repin_constant(text, 'e' * 64, self.NEW), text.replace('e' * 64, self.NEW))
        self.assertIsNone(v.repin_constant(text + "SOURCE = '" + 'e' * 64 + "'\n", 'e' * 64, self.NEW))   # two pins: not moved

    def test_stage_module_reads_the_moved_pin_without_touching_the_imported_one(self):
        path = v.ROOT / 'tools/models/field_animations/nefertimon_care.py'
        module = importlib.import_module('tools.models.field_animations.nefertimon_care')
        moved = v.stage_module('tools.models.field_animations.nefertimon_care',
                               {path: v.repin_constant(path.read_text(), module.SOURCE, self.NEW)})
        self.assertEqual((moved.SOURCE, module.SOURCE == self.NEW), (self.NEW, False))

    def test_a_generator_without_any_pin_has_nothing_to_move(self):
        self.assertTrue(v.pins_nothing("TOLERANCE = 14\nSPECIES = 328\n"))
        self.assertFalse(v.pins_nothing("SOURCE = '" + 'e' * 64 + "'\n"))

    def test_source_constant_and_species_keyword_profile_move(self):
        text = "X = 1\nSOURCE='" + 'e' * 64 + "'\nOTHER = 2\n"
        self.assertEqual(v.repin_constant(text, 'e' * 64, self.NEW), text.replace('e' * 64, self.NEW))
        self.assertIsNone(v.repin_constant(text, 'f' * 64, self.NEW))
        profile = "PROFILE = dict(\n    species=285, source='" + 'e' * 64 + "',\n    parents=[])\n"
        self.assertEqual(v.repin_profile(profile, 285, 'e' * 64, self.NEW), profile.replace('e' * 64, self.NEW))
        self.assertIsNone(v.repin_profile(profile, 286, 'e' * 64, self.NEW))

    def test_donor_pin_of_a_native_binding_moves(self):
        text = ('{\n  "1": {\n    "donor_species": 5,\n    "donor_sha256": "' + 'e' * 64 + '"\n  },\n'
                '  "2": {\n    "donor_species": 6,\n    "donor_sha256": "' + 'e' * 64 + '"\n  }\n}\n')
        moved = json.loads(v.repin_donors(text, 5, 'e' * 64, self.NEW))
        self.assertEqual((moved['1']['donor_sha256'], moved['2']['donor_sha256']), (self.NEW, 'e' * 64))
        self.assertIsNone(v.repin_donors(text, 7, 'e' * 64, self.NEW))
    def test_celebration_row_moves_by_its_digits_only(self):
        text = v.CELEBRATION_ROWS.read_text()
        old = json.loads(text)['321']['source_sha256']
        moved = v.repin_celebration(text, 321, old, self.NEW)
        changed = [(a, b) for a, b in zip(text.splitlines(), moved.splitlines()) if a != b]
        self.assertEqual(len(text.splitlines()), len(moved.splitlines()))
        self.assertEqual(len(changed), 1)
        self.assertEqual(json.loads(moved)['321']['source_sha256'], self.NEW)
        with self.assertRaisesRegex(ValueError, 'not the current input'):
            v.repin_celebration(text, 321, 'c' * 64, self.NEW)
        self.assertIsNone(v.repin_celebration(text, 999, old, self.NEW))

    def test_input_pinned_elsewhere_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'pins').mkdir()
            (root / 'pins' / 'moved.json').write_text('"' + 'd' * 64 + '"')
            (root / 'pins' / 'other.py').write_text("PIN = '" + 'd' * 64 + "'")
            with patch.object(v, 'ROOT', root), patch.object(v, 'PIN_FOLDERS', ('pins',)):
                stray = v.stray_pins({root / 'pins' / 'moved.json': '"' + self.NEW + '"'}, 'd' * 64)
        self.assertEqual(stray, ['pins/other.py'])


class Rebase(unittest.TestCase):
    def test_authoring_snapshot_follows_importer_without_changing_its_target(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            old, new = root / 'old', root / 'new'
            old.mkdir(); new.mkdir()
            (old / 'mesh').write_bytes(b'old material source')
            (new / 'mesh').write_bytes(b'new material source')
            profiles = root / 'content/models/authoring/native-polish'
            profiles.mkdir(parents=True)

            def record(name, target):
                src = (old / 'mesh').read_bytes()
                delta = v.modeldelta.encode(target, [src])
                (root / name).write_bytes(delta)
                return dict(sources=[dict(path='mesh', sha256=v.sha256(src), size=len(src))],
                            delta=name, delta_sha256=v.sha256(delta), sha256=v.sha256(target), size=len(target))

            main = record('main.mdelta', b'accepted model')
            preceding = record('preceding.mdelta', b'reviewed historical snapshot')
            manifest, sizes, rebased = root / 'models.json', root / 'sizes.json', root / 'rebased.json'
            v.save(manifest, dict(models=[dict(id=409, name='Kyubimon', mmd=main,
                                              tim=record('texture.mdelta', b'accepted texture'))]))
            v.save(sizes, dict(files=[])); v.save(rebased, dict(models=[]))
            profile_path = profiles / '409.json'
            v.save(profile_path, dict(species=409, preceding_delta=preceding))
            args = SimpleNamespace(old=old, new=new, ids=['409'])
            with patch.multiple(v, ROOT=root, MODELS=manifest, SIZES=sizes, REBASED=rebased), \
                    contextlib.redirect_stdout(io.StringIO()):
                v.cmd_rebase(args)
                saved = profile_path.read_bytes()
                v.cmd_rebase(args)
            updated = v.load(profile_path)['preceding_delta']
            self.assertEqual(profile_path.read_bytes(), saved)
            self.assertEqual(updated['sha256'], preceding['sha256'])
            self.assertEqual(updated['sources'][0]['sha256'], v.sha256((new / 'mesh').read_bytes()))
            self.assertEqual(v.modeldelta.decode((root / updated['delta']).read_bytes(), [(new / 'mesh').read_bytes()]),
                             b'reviewed historical snapshot')


if __name__ == '__main__':
    unittest.main()
