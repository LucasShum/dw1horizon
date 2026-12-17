"""The story's heap check, against the species step's DIGI.DAT: each story pass's MAPHEAD setups that place a Digimon,
measured with the models the disc carries (tools/dws/backend.py heap_check, membudget.screen_budget).

A story pass of a build that makes this step leaves its check for later (DW_HEAP_LATER: what the check reads of the
pass, in FOLDER/heap-later.json) instead of reading DIGI.DAT itself, so the story does not wait for the species: this
step does, and runs the same check on it, its lines (`screen N heap: ...`) in this step's log in place of the pass's
dws.log, and a screen without room fails the build with the error the pass gave. No byte of the disc comes from it.
"""
import os

from .. import runner
from . import story as ST

NAME = 'storyheap'
DESCRIPTION = 'Story heap check'
AFTER = ('story',)
# made after species when both are built (graph.waits): it measures the Digimon in species' DIGI.DAT (DW_MODEL_ARCHIVE),
# else the rougher check the story made without it; not AFTER: no byte comes from it (tools/patcher/variantreuse.py)
WAITS = ('species',)
FACTS = True


def outputs(ctx):
    return []


def check_pass(root, side, archive, facts):
    """One story pass's check (a unit) -> its log; StepError when a screen has no room."""
    if not os.path.isfile(side):
        return ''
    env = {k: None for k in ST.CLEAR}
    env['DW_MODEL_ARCHIVE'] = archive
    env['DW_EXE_FACTS'] = facts
    r = runner.run_script('tools/dws.py', ['heap-later', side], env=env, check=False)
    head = f'$ tools/dws.py heap-later {side}  ({r.seconds:.2f} s)\n'
    if r.code:
        raise runner.StepError(f'{head}exit {r.code}\n{r.out[-3000:]}')
    return head + r.out


def units(ctx):
    """One unit per story pass, in the story's order (story.units): its heap-later.json, when it placed a Digimon."""
    archive = ctx.path('DIGI.DAT') if os.path.isfile(ctx.path('DIGI.DAT')) else None
    facts = ctx.path('derived/exe-facts.json') if os.path.isfile(ctx.path('derived/exe-facts.json')) else None
    s = ST.Settings(ctx)
    out = []
    for lang, root, text, *_ in s.langs(ctx):
        for v in s.variants(text, ctx.facts):
            out.append(runner.Unit(ST.pass_name(lang, v), check_pass,
                                   (ctx.root, os.path.join(root, v, ST.HEAP_LATER), archive, facts),
                                   ['tools', 'content', 'extracted', 'docs/data', 'step:story', 'step:species'], []))
    return out


def build(ctx):
    ctx.run_units(units(ctx))
