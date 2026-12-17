"""Generate reviewed imported-model field animations.

The registry in content/models/imports/species.py binds 65 species to generators
and output names. Each overlay is an independent unit, reading the imported-models
folder produced by the imports step and writing a model/report pair into
build/NAME/imported-species-models. The species step reads these results with
make(out, generate=False) and checks their final pins in one process.

Without SPECIES_PROVIDER=imports the step has no unit and makes nothing.

A unit runs with the repository's modules it imported forgotten afterwards (species_tools, as the species step does):
one process running them one after another (the reference), a forked process per unit (--jobs) and a reused Web Worker
see the same fresh modules, so no overlay can depend on what an earlier one left in a module.

Icons: the species step draws them (steps/species.py species_parts), from the species files it has made by then.
"""
import importlib.util
import os

from .. import progress, runner
from .species import IMPORTED_MODELS_SCRIPT, providers, species_tools

NAME = 'overlays'
DESCRIPTION = 'Imported model field animations'
AFTER = ('imports', 'record_originals')
FACTS = False


def imported_models(base=None):
    """content/models/imports/species.py, loaded afresh."""
    spec = importlib.util.spec_from_file_location('imported_species', os.path.join(runner.ROOT, IMPORTED_MODELS_SCRIPT))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.BASE_MODELS = base
    return m


def folder(ctx):
    """The imported species folder (steps/species.py ImportedModels.folder); the overlays go in its -models sibling."""
    return ctx.path('imported-species')


def make_overlay(out, t):
    """One overlay (a unit; in this process, a forked one or a worker) -> its log."""
    with species_tools():     # (every repository module it imports is forgotten afterwards)
        m = imported_models(os.path.join(os.path.dirname(out), 'imported-models'))
        progress.say('animating')
        path, proof = m.overlay(out, t)
        return f'{t}: {os.path.relpath(path, os.path.dirname(out))} ({os.path.getsize(path)} bytes)'


def wanted(ctx):
    """[(id, field_overlay, generator, model name)] of the records with an overlay, in models.json's order; [] without
    the provider imports."""
    if 'imports' not in providers(ctx.env):
        return []
    m = imported_models()
    out = []
    for t, e in m.records().items():
        if e.get('field_overlay'):
            r = m._recipe(t, e)
            out.append((t, e['field_overlay'], r[1], r[2]))
    return out


def units(ctx):
    out = folder(ctx)
    rel = os.path.relpath(out, ctx.out)
    imported_models_in = [IMPORTED_MODELS_SCRIPT, os.path.join(os.path.dirname(IMPORTED_MODELS_SCRIPT), 'models.json'),
              ctx.path('imported-models'), 'tools', 'content/species', 'content/models/imports']
    return [runner.Unit(f'{t} {ov} ({gen})', make_overlay, (out, t), imported_models_in + [f'{gen.replace(".", "/")}.py'],
                        [f'{rel}-models/{name}.MMD', f'{rel}-models/{name}-report.json'])
            for t, ov, gen, name in wanted(ctx)]


def outputs(ctx):
    rel = os.path.relpath(folder(ctx), ctx.out)
    return [(f'{rel}-models/{name}.MMD', None) for _, _, _, name in wanted(ctx)]


def prepare(ctx):
    os.makedirs(folder(ctx) + '-models', exist_ok=True)


def finish(ctx):
    """Every overlay is there (a unit that failed stopped the build already; this is the scheduler's check)."""
    missing = [p for p, _ in outputs(ctx) if not os.path.isfile(ctx.path(p))]
    if missing:
        raise runner.StepError(f'overlays: not made: {", ".join(missing[:5])}')


def build(ctx):
    prepare(ctx)
    ctx.run_units(units(ctx))
    finish(ctx)
