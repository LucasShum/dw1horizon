"""Andromon's service must finish ordinary conversations and remodel a Mamemon as the Guardromon do (the remodel itself in the
dispenser's library, script 219 section 54: script 162 has no room for it)."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[4]
MOD = ROOT / 'story/mods/what-the-island-forgot/city/file-city-services.py'
LIB = ROOT / 'story/mods/what-the-island-forgot/city/andromon-remodel.py'
BASE = ROOT / 'story/base/zones/file-city/s162-168-169-170/script.py'


def function(path, name, decorator=None):
    return next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef)
                and n.name == name and (decorator is None or ast.unparse(n.decorator_list[0]) == decorator))


class Andromon(unittest.TestCase):
    def conversation(self, species, answer='b', bits=3000, roll=99, recruited=True, spent=False, progress=1, beaten=False, jumps=None):
        service = function(MOD, 'remodel')
        guard = next(k.value for k in service.decorator_list[0].keywords if k.arg == 'when')
        library = function(LIB, 'remodel_mamemon')
        lib_guard = next(k.value for k in library.decorator_list[0].keywords if k.arg == 'when')
        self.assertEqual(ast.unparse(library.decorator_list[0].func), 'lib.section')
        self.assertEqual(library.decorator_list[0].args[0].value, 54)
        original = function(BASE, 'talk', 'andromon.on_talk')
        spoken, charges, evolutions = [], [], []
        target = []

        class Arg:      # engine.arg: 0 asks, 1 starts; the routine answers 2 once this egg had its remodel, 1 it can
            value = 0
            def set(self, n): self.value = n
            def __eq__(self, n): return self.value == n

        arg = Arg()
        pstats = {162: progress}       # card_duel_progress: 0 never opened the dispenser, 1 opened

        class Pstat:
            def __init__(self, n): self.n = n
            def set(self, v): pstats[self.n] = v
            def get(self): return arg.value if self.n == 254 else pstats.get(self.n, 0)     # 254: engine.arg
            def __eq__(self, v): return self.get() == v
            def __ne__(self, v): return self.get() != v

        def routine(_):
            if spent:
                arg.value = 2
            else:
                if arg.value:
                    evolutions.append(target[-1])
                arg.value = 1
        env = dict(partner=NS(species=species), Species=NS(Mamemon=13, Andromon=40, MetalMamemon=27, Giromon=41),
                   recruited=lambda _: recruited, bits=bits, say=spoken.append,
                   t7=NS(u0='original city greeting'), t=lambda name: name,
                   text=NS(s162=NS(sec7=NS(u0='original city greeting'))),
                   t5=NS(**{f'u{i}': f'remodel {i}' for i in range(11)}, m0=NS(o0='yes', o1='no')),
                   choose=lambda **_: answer, take=lambda **kw: charges.append(kw['bits']),
                   random=NS(roll=lambda _: roll), hide_hud=lambda: None, wait=lambda _: None,
                   engine=NS(arg=arg),
                   raw=NS(call_digimon_routine=routine, set_wreg=lambda reg, n: target.append(n)),
                   DigimonRoutine=NS(remodel=18), tamer=NS(say=spoken.append), w61=61,
                   pstat=Pstat, CARD_RIVAL_ANDROMON=0x9006, trigger=lambda n: beaten and n == 0x9006,
                   andromon_lib=NS(say=spoken.append))

        def jump(script, section):
            if (script, section) == (219, 54):      # the remodel, in the library: its own guard, then its talk
                if eval(compile(ast.Expression(lib_guard), str(LIB), 'eval'), env):
                    env['remodel_mamemon']()
                return
            (jumps if jumps is not None else []).append((script, section, pstats.get(138)))
        env['jump_to_script'] = jump
        service.decorator_list = original.decorator_list = library.decorator_list = []
        exec(compile(ast.Module(body=[service, original], type_ignores=[]), str(MOD), 'exec'), env)
        lib_env = dict(env, andromon=env['andromon_lib'])
        exec(compile(ast.Module(body=[library], type_ignores=[]), str(LIB), 'exec'), lib_env)
        env['remodel_mamemon'] = lib_env['remodel_mamemon']
        calls = 0

        def dispatch():
            nonlocal calls
            calls += 1
            if calls > 3:
                self.fail('talk re-entered its own service hook without yielding')
            selected = eval(compile(ast.Expression(guard), str(MOD), 'eval'), env)
            return env['remodel' if selected else 'talk']()

        env['andromon'] = NS(talk=dispatch)
        dispatch()
        return spoken, charges, evolutions

    def test_other_partners_finish_the_original_greeting(self):
        for species in (3, 318):  # Agumon and Gallantmon
            with self.subTest(species=species):
                self.assertEqual(self.conversation(species), (['original city greeting'], [], []))

    def test_card_rival_offers_its_duel_after_the_greeting_until_beaten(self):
        for progress, beaten, offered in ((1, False, True), (1, True, False), (0, False, False)):
            with self.subTest(progress=progress, beaten=beaten):
                jumps = []
                self.assertEqual(self.conversation(3, progress=progress, beaten=beaten, jumps=jumps),
                                 (['original city greeting'], [], []))
                # the offer in the dispenser's library, deck 22
                self.assertEqual(jumps, [(219, 53, 22)] if offered else [])

    def test_mamemon_can_decline_without_payment(self):
        self.assertEqual(self.conversation(13), (['remodel.fee3000'], [], []))

    def test_insufficient_bits_do_not_charge_or_evolve(self):
        self.assertEqual(self.conversation(13, answer='a', bits=2999),
                         (['remodel.fee3000', 'remodel 2'], [], []))

    def test_paid_outcomes_follow_the_guardromon_row(self):
        for roll, target in ((0, 41), (9, 41), (10, 27), (49, 27), (50, None), (99, None)):
            with self.subTest(roll=roll):
                _, charges, evolutions = self.conversation(13, answer='a', roll=roll)
                self.assertEqual(charges, [3000])
                self.assertEqual(evolutions, [] if target is None else [target])

    def test_one_remodel_per_life(self):
        self.assertEqual(self.conversation(13, answer='a', roll=0, spent=True), (['remodel.once'], [], []))


class VisitSchedule(unittest.TestCase):
    def test_daylight_visit_roll_and_resident_capacity(self):
        from test_story import Counter

        class Residents(Counter):
            def __gt__(self, other): return self.value > other

        visit = function(ROOT / 'story/base/maphead/hooks.py', 'L231')
        visit.decorator_list = []
        code = compile(ast.Module(body=[visit], type_ignores=[]), 'city visits', 'exec')
        ids = NS(Whamon=24, Whamon146=146, Greymon=5, Kokatorimon=50,
                 Kokatorimon168=168, Andromon=40, Andromon160=160,
                 Yuramon=43, Sukamon=39, Sukamon159=159)
        for recruited in (False, True):
            for hour in range(24):
                for roll in range(4):
                    for residents in (1, 2, 3):
                        spawned = []
                        env = dict(Species=ids, clock=NS(hour=hour), date_hour=hour,
                                   recruited=lambda species: recruited and species == ids.Andromon,
                                   greymon_challenge_ready=False, mt_infinity_entrance_found=False,
                                   city_resident_met=NS(kokatorimon=True),
                                   top_map_residents_placed=Residents(residents),
                                   random=NS(roll=lambda _: roll), load=lambda _: None,
                                   spawn=lambda species, **_: spawned.append(species))
                        exec(code, env)
                        env['L231']()
                        with self.subTest(hour=hour, roll=roll, residents=residents, recruited=recruited):
                            self.assertEqual(ids.Andromon160 in spawned,
                                             recruited and 7 <= hour < 19 and roll == 0 and residents <= 2)
