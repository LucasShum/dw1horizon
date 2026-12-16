"""The partner/NPC models of the disc's own species (build-full.sh), into build/NAME/models as the bash.

Eight replace a CHDAT model (model.file of content/species), three are new partner-only files in the root
(model.partner_file): the disc paths come from content/species. REUSE_MODELS=1 keeps a model already there (the bash's
model()); the imports' models are the bash's (a disc with the species provider imports needs none).

Units: each model is one (units(ctx)); no script reads another's model. derive build --jobs N runs them side by side
(runner.run_units; one process, in order, is the reference), the browser's workers too.
"""
import os

from .. import progress, runner

NAME = 'models'
DESCRIPTION = 'Partner and NPC model generation'
AFTER = ()
X = 'content/models'
MODELS = [   # (file, script): the order of build-full.sh
    ('TIRS-partner.MMD', f'{X}/master-tyrannomon/make-model.py'),        # MasterTyrannomon 124
    ('JURE-partner.MMD', f'{X}/cherrymon/make-model.py'),                # Cherrymon 121
    ('SCUD-partner.MMD', f'{X}/partners/kingsukamon-model.py'),    # KingSukamon 120
    ('ICEM-partner.MMD', f'{X}/partners/icemon-model.py'),         # Icemon 94
    ('INSE-partner.MMD', f'{X}/partners/meteormon-model.py'),      # Meteormon 113
    ('WARU-partner.MMD', f'{X}/partners/warumonzaemon/make-model.py'),  # 70
    ('VAND-partner.MMD', f'{X}/partners/myotismon/make-model.py'),      # 66
    ('TONO-partner.MMD', f'{X}/partners/shogungekomon/make-model.py'),  # 119
    ('HOEE-partner.MMD', f'{X}/partners/whamon-model.py'),        # Whamon 24 (replaces HOEE.MMD)
    ('MUGP.MMD', f'{X}/partners/machinedramon.py'),   # Machinedramon 115 (partner-only file)
    ('JIJP.MMD', f'{X}/partners/jijimon.py'),         # Jijimon 117 (partner-only file)
    ('ANLP.MMD', f'{X}/partners/analogman.py'),       # Analogman 116 (partner-only file)
]

# Native partners sized like the imports (content/models/imports/sizes.json): file -> (type, uniform factor), baked into
# every clip after the script, with the field cycles retimed to keep their follow pace. The record's height and radius
# (content/species) carry the same factor. Meteormon's mesh is drawn 1.5 times larger by the engine (1.2 times the
# tamer's idle height at 0.915), Myotismon 1.3 times at 0.945.
SIZES = {
    'INSE-partner.MMD': (113, 0.915),
    'VAND-partner.MMD': (66, 0.945),
}


def outputs(ctx):
    # These are authored intermediates. The plan step owns the disc claims after
    # applying partner headroom, whose bytes can differ from these model files.
    return [(f'models/{f}', None) for f, _ in MODELS]


def make_model(script, out, reuse):
    """One model (a unit; in this process, a forked one or a worker) -> its log."""
    if reuse and os.path.isfile(out) and os.path.getsize(out):
        return f'reuse {os.path.basename(out)}'
    progress.say('building the clips')
    r = runner.run_script(script, [out])
    note = ''
    size = SIZES.get(os.path.basename(out))
    if size:
        progress.say('sizing')
        from tools.models import resize
        import mmd
        with open(out, 'rb') as f:
            data = f.read()
        skeleton = mmd.exe().skeleton[size[0]]
        data = resize.resize_with_pace(data, skeleton, size[0], size[1])
        with open(out, 'wb') as f:
            f.write(data)
        note = f'size x{size[1]}: {len(data)} bytes\n'
    return f'$ {script} {out}  ({r.seconds:.2f} s)\n' + r.out + note


def units(ctx):
    reuse = ctx.env.get('REUSE_MODELS') == '1'
    return [runner.Unit(f, make_model, (script, ctx.path('models', f), reuse),
                        [os.path.dirname(script), 'tools', 'extracted'], [f'models/{f}']) for f, script in MODELS]


def prepare(ctx):
    os.makedirs(ctx.path('models'), exist_ok=True)


def build(ctx):
    prepare(ctx)
    ctx.run_units(units(ctx))
