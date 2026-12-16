"""The player's source discs + plain deltas -> the 175 imported base models and the hand-made babies."""
import contextlib
import io
import json
import os

from .. import progress, runner
from ..importers import Provider
from .species import providers, species_tools

NAME = 'imports'
DESCRIPTION = 'Imported model and delta replay'
AFTER = ()
FACTS = False


def ids(ctx):
    """The 175 source-game imports, then the species whose registry entry names a builder or a twin of their own (the
    hand-made babies: native DW1 donors and plain deltas, tools/models/babies; the recolours of other species)."""
    if 'imports' not in providers(ctx.env):
        return []
    with open(os.path.join(runner.ROOT, 'content/modeldelta/models.json')) as f:
        out = [r['id'] for r in json.load(f)['models']]
    with open(os.path.join(runner.ROOT, 'content/models/imports/models.json')) as f:
        registry = json.load(f)
    out += [int(t) for t, e in registry.items() if (e.get('builder') or e.get('twin')) and int(t) not in out]
    return out


def bound(species):
    """The species bound offline whose overlay plays a battle source (content/models/imports/bound-battle.json)."""
    with open(os.path.join(runner.ROOT, 'content/models/imports/bound-battle.json')) as f:
        return str(species) in json.load(f)


def files(species):
    return [f'imported-models/{species}.{ext}' for ext in ('MMD', 'TIM')] + \
        ([f'imported-models/{species}.battle.MMD'] if bound(species) else [])


def make_model(out, species):
    log = io.StringIO()
    with species_tools(), contextlib.redirect_stdout(log):
        progress.say('opening the source discs')
        provider = Provider(os.path.join(out, 'source-games'), os.path.join(out, 'import-work', str(species)))
        progress.say('rebuilding the model')
        m, x = provider.model(species)
        progress.say('battle source')
        battle = provider.battle_source(species)
        target = os.path.join(out, 'imported-models')
        os.makedirs(target, exist_ok=True)
        made = [('MMD', m), ('TIM', x)] + ([('battle.MMD', battle)] if battle is not None else [])
        progress.say('writing')
        for ext, data in made:
            with open(os.path.join(target, f'{species}.{ext}'), 'wb') as f:
                f.write(data)
    return f'{species}: imported MMD/TIM SHA-256 verified ({len(m)}/{len(x)} bytes)' + \
        (f', battle source {len(battle)} bytes' if battle is not None else '')


def units(ctx):
    return [runner.Unit(str(t), make_model, (ctx.out, t),
                        ['tools', 'content/modeldelta', 'content/models', 'content/species',
                         'content/imports/specs', 'extracted', ctx.path('source-games')],
                        files(t)) for t in ids(ctx)]


def outputs(ctx):
    return [(path, None) for t in ids(ctx) for path in files(t)]


def prepare(ctx):
    if not ids(ctx):
        return
    missing = [game for game in ('dcb', 'dw2', 'dw2003') if not os.path.isfile(ctx.path('source-games', game, 'disc', 'SYSTEM.CNF'))]
    if missing:
        raise ValueError('source discs required: ' + ', '.join(missing) +
                         '; derive build --source-disc dcb=IMAGE --source-disc dw2=IMAGE --source-disc dw2003=IMAGE')
    os.makedirs(ctx.path('imported-models'), exist_ok=True)


def finish(ctx):
    missing = [p for p, _ in outputs(ctx) if not os.path.isfile(ctx.path(p))]
    if missing:
        raise ValueError('missing imported models: ' + ', '.join(missing))


def build(ctx):
    prepare(ctx)
    ctx.run_units(units(ctx))
    finish(ctx)
