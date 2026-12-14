#!/usr/bin/env python3
"""Build, verify, package and deploy Horizon. See docs/patcher.md#release-pipeline."""
import argparse
import contextlib
import datetime as dt
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import patch_series  # noqa: E402
from tools import script_buffers  # noqa: E402
from tools.update import release_discs  # noqa: E402
FAST = ('test_version', 'test_savecompat', 'test_pysum', 'test_derive_units',
        'test_patchbundle', 'test_patcher_reloc', 'test_release', 'test_release_reuse', 'test_release_workers',
        'test_engine_record', 'test_web_engine_plan', 'test_sign_units', 'test_record_groups', 'test_release_steps',
        'update/test_release_discs')


ONLINE_STATUS = os.environ.get('ONLINE_STATUS_URL', 'http://127.0.0.1:8300/status')


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', '-C', str(cwd), *args], text=True).strip()


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def python_cache(path):
    path = Path(path)
    return '__pycache__' in path.parts or path.suffix == '.pyc'


def pack_release(package, archive):
    """Keep runtime-generated Python caches out of player downloads."""
    with tarfile.open(archive, 'w:gz') as tar:
        tar.add(package, arcname='release-pkg',
                filter=lambda item: None if python_cache(item.name) else item)


def stop_group(process):
    """Stop a command and descendants, including a browser left after node fails."""
    try:
        os.killpg(process.pid, signal.SIGINT)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def clean():
    status = git('status', '--porcelain', '--ignore-submodules=all')
    if status:
        raise RuntimeError('working tree must be clean (including untracked files):\n' + status)


def identity(tag):
    clean()
    import version
    info = version.describe(str(ROOT))
    if tag:
        ref = 'refs/tags/' + tag
        if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
            raise RuntimeError('tag must be an owner-created annotated vMAJOR.MINOR.PATCH')
        if git('cat-file', '-t', ref) != 'tag':
            raise RuntimeError(f'{tag}: release tag must be annotated')
        if git('rev-parse', ref + '^{commit}') != info['commit']:
            raise RuntimeError(f'HEAD must be exactly on {tag}')
        if info['version'] != tag[1:]:
            raise RuntimeError('version.py selected a different tag on HEAD')
    elif '-dev.' not in info['version']:
        raise RuntimeError('HEAD is a release: supply its tag explicitly, or move to a dev commit')
    return info


def record_key(release, environment=None, source_discs=()):
    """Fingerprint extraction inputs, derive inputs and recorder code.

    Patch/version metadata alone may reuse records. Regional mappings, readers,
    extraction lists and the selected builder can change dynamic graph reads.
    """
    h = hashlib.sha256()
    manifest = json.loads((release / 'manifest.json').read_text())
    variant = manifest.get('variants', {}).get(manifest.get('default'), {})
    from tools.derive.release_cache import environment as normalized
    context = {'environment': normalized(os.environ if environment is None else environment),
               'source_bytes': sorted((game, sha1(image)) for game, image in source_discs),
               'interpreter': hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(),
               'bases': manifest['bases'], 'sources': manifest.get('source_discs'),
               'extract': manifest.get('extract'), 'local': variant.get('local'),
               'python': list(sys.version_info[:3]), 'implementation': sys.implementation.name,
               'platform': sys.platform}
    h.update(json.dumps(context, sort_keys=True).encode())
    scheduler = ROOT / 'tools/patcher/release_workers.py'
    h.update(b'scheduler\0' + scheduler.read_bytes())
    # These readers perform extraction before the bundled derive jobs run.
    for path in sorted(release.glob('*.py')):
        h.update(b'reader/' + path.name.encode() + b'\0' + path.read_bytes())
    for label, base in (('bundle', release / 'bundle'), ('bases', release / 'bases'),
                        ('recorder', ROOT / 'web/enginebuild')):
        for path in sorted(base.rglob('*')):
            if not python_cache(path):
                h.update(str(path.stat().st_mode & 0o7777).encode() + b'\0')
            if path.is_dir() and not python_cache(path):
                h.update(label.encode() + b'/directory/' + str(path.relative_to(base)).encode() + b'\0')
            if path.is_file() and not python_cache(path):
                h.update(label.encode() + b'/' + str(path.relative_to(base)).encode()
                         + b'\0' + path.read_bytes())
    return h.hexdigest()


def offline_environment(recipe):
    """Toolchain regressions exercise the original defaults, not a disc recipe."""
    from tools.derive.recipe import NOT_THE_RECIPES
    env = dict(os.environ)
    for key in (*recipe['environment'], *NOT_THE_RECIPES, 'W', 'NAME', 'HEAP_OK',
                'MOD_VERSION', 'DERIVE_ARGS', 'SCREEN_CONTENT', 'DWS_MAPS',
                'EXTRA_STORY', 'EXTRA_FILES', 'DW_BUILD_CACHE', 'DW_RECORD_CACHE'):
        env.pop(key, None)
    return env


def selftest_fixtures(build):
    """Materialize default offline fixtures without borrowing a developer cache."""
    from tools.derive.importers import Provider, source_context
    from tools.dws import textx
    bank = ROOT / 'text/us/dialogue.json'
    bank.parent.mkdir(parents=True, exist_ok=True)
    textx.write_bank(textx.extract(), str(bank))
    copied = set()
    for folder in ('models', 'record-originals'):
        shutil.copytree(build / folder, ROOT / 'build' / folder, dirs_exist_ok=True)
        copied.update('build/' + folder + '/' + p.relative_to(build / folder).as_posix()
                      for p in (build / folder).rglob('*') if p.is_file())
    games = build / 'source-games'
    provider = Provider(games, build / 'selftest-imports')
    # The native imports already generated these exact legacy sources before
    # applying model deltas. Reuse only independently hash-verified bytes.
    for name, pin in provider.source_pins.items():
        for source in sorted((build / 'import-work').glob('*/' + name)):
            data = source.read_bytes()
            if hashlib.sha256(data).hexdigest() == pin:
                provider.cache[name] = data
                break
    names = set()
    for source in (ROOT / 'content/species').glob('*.json'):
        species = json.loads(source.read_text())
        for kind in ('model', 'texture'):
            for field in ('file', 'partner_file'):
                name = species.get(kind, {}).get(field)
                if name and name.startswith('build/'):
                    names.add(name)
    with source_context(games):
        for name in sorted(names):
            target = ROOT / name
            if name in copied:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            # A model made by a builder (224) has no import recipe: this
            # build's own derived file is the source.
            built = build / name.removeprefix('build/')
            target.write_bytes(built.read_bytes() if built.is_file() else provider.source(name))

    return sorted(copied | names | {'text/us/dialogue.json'})


class Run:
    def __init__(self, dry, out):
        self.dry, self.out = dry, out
        self.created = False
        self.times, self.sums = [], {}
        self.started = time.monotonic()

    @contextlib.contextmanager
    def step(self, name):
        print(f'\n== {name}', flush=True)
        start = time.monotonic()
        try:
            yield
        except BaseException:
            self.times.append((name, round(time.monotonic() - start, 2), 'FAILED'))
            raise
        else:
            self.times.append((name, round(time.monotonic() - start, 2),
                               'planned' if self.dry else 'ok'))

    def cmd(self, argv, env=None, cwd=ROOT):
        argv = list(map(str, argv))
        if env:
            print('Environment: ' + shlex.join(f'{k}={env[k]}' for k in
                  ('W', 'NAME', 'DW_HEAP_MAP', 'DERIVE_JOBS', 'RECORDS', 'ISOS', 'RELEASE', 'ENGINE', 'ENGINE_WORK') if k in env))
        print(shlex.join(argv), flush=True)
        if self.dry:
            return
        # A separate process group lets interruption stop docker/node/emu children too.
        p = subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True)
        try:
            if p.wait():
                raise RuntimeError(f'command exited {p.returncode}: {shlex.join(argv)}')
        finally:
            # Also reap browsers left behind by a failed browser runner.
            stop_group(p)

    def cmds(self, runs, env=None, cwd=ROOT):
        """Commands at once: runs {name: (argv, log file)}; each one's output goes to its log. Waits for all; when
        one fails the others are stopped and the failure raised (with its log's last lines)."""
        if env:
            print('Environment: ' + shlex.join(f'{k}={env[k]}' for k in
                  ('W', 'NAME', 'DW_HEAP_MAP', 'DERIVE_JOBS', 'RECORDS', 'ISOS', 'RELEASE', 'ENGINE', 'ENGINE_WORK') if k in env))
        for name, run in runs.items():
            argv, log = run[:2]
            print(f'{shlex.join(map(str, argv))}  > {log}', flush=True)
        if self.dry:
            return
        procs, starts = {}, {}
        try:
            for name, run in runs.items():
                argv, log = run[:2]
                command_env = run[2] if len(run) > 2 else env
                starts[name] = time.monotonic()
                with open(log, 'w') as f:
                    procs[name] = subprocess.Popen(list(map(str, argv)), cwd=cwd, env=command_env, stdout=f,
                                                   stderr=subprocess.STDOUT, start_new_session=True)
            pending = dict(procs)
            while pending:
                for name, p in list(pending.items()):
                    if p.poll() is None:
                        continue
                    del pending[name]
                    self.times.append((name, round(time.monotonic() - starts[name], 2),
                                       'ok' if not p.returncode else 'FAILED'))
                    tail = Path(runs[name][1]).read_text(errors='replace').splitlines()[-15:]
                    print(f'  {name}: exit {p.returncode}', flush=True)
                    if p.returncode:
                        print('\n'.join(tail), flush=True)
                        raise RuntimeError(f'command exited {p.returncode}: {shlex.join(map(str, runs[name][0]))}')
                if pending:
                    time.sleep(1)
        finally:
            for p in procs.values():
                stop_group(p)

    def summary(self, result):
        data = dict(result=result, seconds=round(time.monotonic() - self.started, 2),
                    steps=self.times, sha1=self.sums)
        print('\n' + json.dumps(data, indent=2), flush=True)
        if not self.dry and self.created:
            (self.out / 'summary.json').write_text(json.dumps(data, indent=2) + '\n')


def browser(r, out, engine, bases, sources, env, timeout=3600):
    site = out / 'site'
    print(f'Prepare {site} with candidate engine; serve on an ephemeral localhost port')
    if r.dry:
        r.cmd(['node', 'web/test/run.mjs', 'http://127.0.0.1:PORT/?test=1',
               bases['us'], out / 'browser-profile', str(timeout)])
        print('Require done phase AND independent OPFS SHA-1 = manifest USA output')
        return
    shutil.copytree(ROOT / 'web', site, ignore=shutil.ignore_patterns('enginebuild', 'test', 'media'))
    (site / 'engine').symlink_to(engine, target_is_directory=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    benv = dict(env, BASES='us', OTHERS=';'.join(f'{k}={v}' for k, v in sources.items()))
    try:
        # suite.sh reports failures with exit 0: invoke its USA runner directly,
        # then parse the final JSON rather than trusting its exit alone.
        log = out / 'browser.log'
        script = ROOT / 'web/test/run.mjs'
        # Capture the runner's evidence for the explicit manifest comparison below.
        with log.open('w') as f:
            p = subprocess.Popen(['node', str(script),
                f'http://127.0.0.1:{server.server_port}/?test=1', str(bases['us']),
                str(out / 'browser-profile'), str(timeout)], env=benv, stdout=f,
                stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = p.wait(timeout=timeout + 600)
            finally:
                stop_group(p)
        if code:
            raise RuntimeError(f'USA browser failed; see {log}')
        text = log.read_text()
        start = text.index('{\n "phase"')
        result, _ = json.JSONDecoder().raw_decode(text[start:])
        manifest = json.loads((out / 'package/manifest.json').read_text())
        expected = manifest['variants'][manifest['default']]['outputs']['us']['sha1']
        if result['phase'] != 'done' or result['file']['sha1'] != expected:
            raise RuntimeError(f'USA browser output differs from release; see {log}')
        r.sums['browser-USA'] = result['file']['sha1']
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(out / 'browser-profile', ignore_errors=True)
        shutil.rmtree(site)


def pipeline(a, r):
    py = sys.executable
    with r.step('Clean tree and owner tag'):
        info = identity(a.tag)
        print(json.dumps(info))
        if a.publish and not a.tag:
            raise RuntimeError('--publish requires a release tag')
    if a.quiet_machine:
        print('Quiet-machine cut: other heavy jobs paused; this command does not stop unrelated processes.', flush=True)
    with r.step('Published saves: mandatory file gate'):
        r.cmd([py, 'tools/dev/saves/releases.py', 'check'])
    with r.step('Fast offline regression tests'):
        for test in FAST:
            r.cmd([py, '-W', 'ignore::ResourceWarning', f'tools/{test}.py'])
    if a.preflight_only:
        return
    if a.prepare_reuse or a.reuse_from:
        import release_reuse
        if a.prepare_reuse:
            release_reuse.prepare(a, r, info)
        else:
            release_reuse.reuse(a, r, info)
        return
    isos = Path(os.environ.get('ISOS', 'build/isos/digimon-world')).expanduser()
    src = Path(os.environ.get('SOURCE_ISOS', 'build/isos')).expanduser()
    names = {'us': 'Digimon World (USA)', 'eu': 'Digimon World (Europe)',
             'fr': 'Digimon World (France)', 'de': 'Digimon World (Germany)',
             'es': 'Digimon World (Spain)', 'it': 'Digimon World (Italy)',
             'jp1': 'DigimonWorld (Japan) (Rev 1)'}
    bases = {k: Path(os.environ.get(f'DW1_{k.upper()}_IMAGE', isos / (v + '.bin'))).expanduser().resolve()
             for k, v in names.items()}
    sources = {k: Path(os.environ.get(var, src / default)).expanduser().resolve()
               for k, var, default in (
                   ('dcb', 'DCB_IMAGE', 'digital-card-battle/Digimon Digital Card Battle (USA).bin'),
                   ('dw2', 'DW2_IMAGE', 'digimon-world-2/Digimon World 2 (USA).bin'),
                   ('dw2003', 'DW3_IMAGE', 'digimon-world-2003/Digimon World 2003 (E) [SLES-03936].bin'))}
    # source discs of another release whose imports differ (content/modeldelta/variants/): every base's checksums
    # with them too, "<base>+<release>" in the manifest
    variants = {'dw3-us': ('dw2003', Path(os.environ.get('DW3_US_IMAGE', src / 'digimon-world-2003/Digimon World 3 (USA).bin'))
                           .expanduser().resolve())}
    out = r.out
    package, engine = out / 'package', out / 'engine'
    player_env = out / 'player-python'
    player_py = player_env / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    w = out / 'decomp'
    common = Path(git('rev-parse', '--path-format=absolute', '--git-common-dir')).parent
    seed = Path(os.environ.get('DECOMP_REPO', common / 'decomp')).expanduser().resolve()
    pin = git('ls-tree', 'HEAD', 'decomp').split()[2]
    name = 'release-' + out.name
    build = ROOT / 'build' / name
    env = dict(os.environ)
    # Never inherit developer byte overrides or a heap bypass into a release.
    from tools.derive.recipe import NOT_THE_RECIPES
    for key in (*NOT_THE_RECIPES, 'HEAP_OK', 'MOD_VERSION', 'DEV', 'EXTRA_SPECIES', 'DERIVE_ARGS',
                'DW_BUILD_CACHE', 'DW_RECORD_CACHE', 'DW_CLEAN_NATIVE'):
        env.pop(key, None)
    recipe = json.loads((ROOT / 'tools/derive/recipes/everything.json').read_text())
    for key, value in recipe['environment'].items():
        if value is None:
            env.pop(key, None)
    env.update({k: str(v) for k, v in recipe['environment'].items() if v is not None})
    env.update(W=str(w), NAME=name, DERIVE_JOBS=str(a.jobs), REUSE_MODELS='0',
               DW_PORTRAITS_CACHE=str(build / 'derived/portraits-cache'))
    with r.step('Prerequisites and ten input SHA-1s'):
        if not r.dry:
            if out.exists():
                raise RuntimeError(f'output must be a new folder: {out}')
            if build.exists() or Path(str(build) + '.bin').exists():
                raise RuntimeError(f'native build name already exists: {build}; choose another --out basename')
            for p in (*bases.values(), *sources.values(), *(v[1] for v in variants.values()), ROOT / 'extracted/SLUS_010.32',
                      ROOT / '.tools/mkpsxiso/build/mkpsxiso', ROOT / 'build/digimonworld.xml', seed / 'asm',
                      ROOT / 'decomp/config/us/symbols.txt',
                      seed / 'build/us/psx/generated', seed / 'external/psyq_headers'):
                if not p.exists():
                    raise RuntimeError(f'missing prerequisite: {p}; see patcher.md §12')
            if git('rev-parse', '--show-toplevel', cwd=seed) != str(seed):
                raise RuntimeError('DECOMP_REPO must be the decomp repository')
            for k, p in {**bases, **sources}.items():
                r.sums[f'input-{k}: {p}'] = sha1(p)
            from discs import DISCS, DW1_RELEASES, SOURCE_DISCS
            expected = {'us': DISCS[0]['sha1'], **{d['id'][4:]: d['sha1']
                        for d in DW1_RELEASES if d['supported']},
                        **{d['id']: d['sha1'] for d in SOURCE_DISCS}}
            for k, path in {**bases, **sources}.items():
                if r.sums[f'input-{k}: {path}'] != expected[k]:
                    raise RuntimeError(f'{k}: input SHA-1 differs from registered source: {path}')
            from discs import SOURCE_VARIANTS
            for vid, (game, path) in variants.items():
                r.sums[f'input-{vid}: {path}'] = sha1(path)
                if r.sums[f'input-{vid}: {path}'] != next(d['sha1'] for d in SOURCE_VARIANTS if d['id'] == vid):
                    raise RuntimeError(f'{vid}: input SHA-1 differs from registered source: {path}')
            for rel, expected_sha in DISCS[0]['files'].items():
                if sha1(ROOT / 'extracted' / rel) != expected_sha:
                    raise RuntimeError(f'extracted/{rel} is not from the USA source disc')
            out.mkdir(parents=True)
            r.created = True
    with r.step('Isolated Python for standalone player gates'):
        r.cmd([py, '-m', 'venv', '--without-pip', player_env])
    with r.step('Private decomp worktree, pinned base and full patch series'):
        r.cmd(['git', '-C', seed, 'worktree', 'add', '--detach', w, pin])
        r.cmd(['git', '-C', w, '-c', 'user.name=Horizon authors', '-c', 'user.email=',
               'am', *patch_series.paths(ROOT)])
        if not r.dry:
            for rel in ('asm', 'build/us/psx/generated', 'external/psyq_headers'):
                shutil.copytree(seed / rel, w / rel, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns('.git'))
    with r.step('Source disc extraction for native imports'):
        cmd = [py, '-m', 'tools.derive', 'sources', '--out', build / 'source-games']
        for k, p in sources.items():
            cmd += ['--source-disc', f'{k}={p}']
        r.cmd(cmd, env)
    with r.step('Build everything disc (original 2 MB hardware)'):
        r.cmd(['story/mods/what-the-island-forgot/build.sh'], env)
    online = [py, 'tools/online/check_deploy.py', '--tree', w, '--url', ONLINE_STATUS]
    with r.step('Online server: installed referee package against this release\'s battle code'):
        # the stamp of the very tree just built; a mismatch means every online fight of the release ends at once
        # (reason 4) until the package is rebuilt, installed and the server restarted (server/online/DEPLOY.md)
        try:
            r.cmd(online, env)
        except RuntimeError as e:
            if a.publish and not a.skip_online_check:
                raise RuntimeError(f'{e}\nnot publishing with an online package of other battle code '
                                   '(install the package of this build, restart, or --skip-online-check)')
            print('\n' + '!' * 78 + '\n!! ONLINE BATTLES WILL BREAK: the deployed referee package is not of this release.\n'
                  '!! Rebuild/install the package and restart the server BEFORE players update.\n' + '!' * 78, flush=True)
    elfmap = w / 'build/us/psx/gcc/SLUS_010.32.elf.map'
    with r.step('Executable heapcheck'):
        r.cmd([py, 'tools/heapcheck.py', elfmap], env)
    with r.step('Story heap check with final executable map'):
        from tools.derive import recipe as recipes
        checkenv = dict(env, **({} if r.dry else recipes.env(recipe, str(build))), DW_HEAP_MAP=str(elfmap),
                        DW_MODEL_ARCHIVE=str(build / 'DIGI.DAT'), DW_EXE_FACTS=str(build / 'derived/exe-facts.json'),
                        DWS_RELAYOUT='1', SCNASM_PACK_ASCII='1')
        facts = {} if r.dry else json.loads((build / 'derived/exe-facts.json').read_text())
        target = ['--ground-pickup-max', str(facts.get('ground_pickup_max') or 0),
                  '--maphead-max', str(facts.get('maphead_script_max') or 0x6800),
                  '--font-glyphs', str(facts.get('font_glyphs') or 0),
                  '--exe-font', facts.get('makefile_font') or 'original']
        if r.dry:
            print('Story buffer/font arguments below are placeholders; real run reads final derived/exe-facts.json')
        r.cmd([py, 'tools/dws.py', 'story-build', *recipe['story']['sources'], '--mods', 'all', '--read-only-locks',
               '--exe', 'mods', '--imported-npcs', '--exe-dir', w / 'build/us/psx/gcc',
               *target, '-o', out / 'story-check/DG.SCN'], checkenv)
    with r.step('Prepare source-derived fixtures for offline selftest'):
        # Original-content regressions resolve these declared paths, independently
        # of the everything recipe's model provider and output directory.
        if not r.dry:
            selftest_fixtures(build)
    with r.step('Fresh-disc gates and packaging in parallel'):
        cmd = [py, 'tools/patcher/dwpatch.py', 'make-release', '--original', bases['us'],
               '--variant', f'everything={build}.bin', '--title', 'Digimon World Horizon', '-o', package]
        for k, p in bases.items():
            if k != 'us':
                cmd += ['--base', f'{k}={p}']
        for k, p in sources.items():
            cmd += ['--source-disc', f'{k}={p}']
        for game, p in variants.values():
            cmd += ['--source-variant', f'{game}={p}']
        cmd += ['--variant-jobs', str(a.base_jobs), '--base-jobs', str(a.base_jobs),
                '--worker-memory-mib', str(a.worker_memory_mib), '--metrics', out / 'package-timing.json']
        if a.derive_cache:
            cmd += ['--derive-cache', a.derive_cache]
        if a.update_from or a.tag:   # every base's output disc (and each source-variant one): update step, disc cache
            cmd += ['--keep-outputs', out / 'update-discs']
        testenv = offline_environment(recipe)
        testenv['DW_SELFTEST_DERIVE'] = str(build)
        runs = {'selftest': (['tools/selftest.sh'], out / 'selftest.log', testenv),
                'package': (cmd, out / 'package.log', env)}
        exe = build / 'exe/SLUS_010.32'
        cue = Path(str(build) + '.cue')
        if a.save_check_emu:
            runs['published-save'] = ([py, 'tools/dev/saves/releases.py', 'emu', cue, '--exe', exe,
                                      '--port', str(a.emu_port_base), '--work', out / 'published-save'],
                                     out / 'published-save.log', dict(env, DW_OBJECT_DIR=str(w)))
            runs['journey'] = ([py, 'tools/dev/playtest/journey.py', cue, out / 'journey'],
                               out / 'journey.log', dict(env, EMU_PORT=str(a.emu_port_base + 1), DW_SYMS=str(exe), DW_OBJECT_DIR=str(w)))
        if a.ending_card:
            runs['ending'] = ([py, 'tools/dev/playtest/ending.py', cue, out / 'ending', '--card', a.ending_card],
                              out / 'ending.log', dict(env, EMU_PORT=str(a.emu_port_base + 2), DW_SYMS=str(exe), DW_OBJECT_DIR=str(w)))
        r.cmds(runs)
        if not r.dry:
            manifest = json.loads((package / 'manifest.json').read_text())
            for k, output in manifest['variants'][manifest['default']]['outputs'].items():
                r.sums['output-' + k] = output['sha1']
    with r.step('Engine graph fingerprint and record cache preparation'):
        cache = ROOT / 'build/release-records'
        key = '<bundle-and-recorder-SHA256>' if r.dry else record_key(package, env, sources.items())
        records = cache / key
        print(f'RECORDS={records} (reuse only for identical graph inputs)')
        # build-engine.sh uses fixed filenames under ISOS; give it a private directory.
        alias = out / 'base-discs'
        if not r.dry:
            alias.mkdir()
            for k, p in bases.items():
                (alias / (names[k] + '.bin')).symlink_to(p)
        webenv = dict(env, RECORDS=str(records), ISOS=str(alias), ENGINE_WORK=str(out / 'engine-work'),
                      PYODIDE_CACHE=str(ROOT / 'build/pyodide-314.0.7'),
                      ENGINE_JOBS=str(min(a.base_jobs, 2)), WORKER_MEMORY_MIB=str(a.worker_memory_mib),
                      DCB_IMAGE=str(sources['dcb']), DW2_IMAGE=str(sources['dw2']),
                      DW3_IMAGE=str(sources['dw2003']))
    with r.step('Standalone package apply and engine recording in parallel (USA, Japan Rev 1, Europe with World 3 USA)'):
        # Run the shipped reader outside the checkout, without developer imports.
        standalone_env = dict(env)
        for name in ('PYTHONPATH', 'PYTHONHOME'):
            standalone_env.pop(name, None)
        standalone_env.update(PYTHONNOUSERSITE='1', VIRTUAL_ENV=str(player_env),
                              PATH=str(player_py.parent) + os.pathsep + standalone_env.get('PATH', ''))
        applies = (('us', None), ('jp1', None), ('eu', 'dw3-us'))
        # Share the CPUs with two engine recordings. Apply gives tools/derive
        # --jobs os.cpu_count(); output bytes do not depend on the job count.
        engine_bases = min(a.base_jobs, 2)
        share = max(1, (os.cpu_count() or 1) // (len(applies) + engine_bases))
        webenv['ENGINE_RECORD_JOBS'] = str(engine_bases * share)
        runs = {}
        for base, vid in applies:
            key = base + ('+' + vid if vid else '')
            dest = out / ('standalone-' + key)
            used = dict(sources, **({variants[vid][0]: variants[vid][1]} if vid else {}))
            cmd = [player_py, '-B', '-E', '-S', '-X', f'cpu_count={share}', package / 'dwpatch.py', 'apply',
                   bases[base], '-o', dest]
            for game, path in used.items():
                cmd += ['--source-disc', f'{game}={path}']
            runs[key] = (cmd, out / f'standalone-{key}.log')
        apply_keys = tuple(runs)
        runs['engine'] = ([ROOT / 'web/build-engine.sh', package, engine], out / 'engine.log', webenv)
        r.cmds(runs, standalone_env, cwd=out)
        if not r.dry:
            for key in apply_keys:
                dest = out / ('standalone-' + key)
                images = list(dest.glob('*.bin'))
                expected = manifest['variants'][manifest['default']]['outputs'][key]['sha1']
                if len(images) != 1 or sha1(images[0]) != expected:
                    raise RuntimeError(f'{key}: standalone image differs from package manifest')
                audit_script_buffers(images, build)
                r.sums['standalone-' + key] = expected
                shutil.rmtree(dest)
            shutil.rmtree(player_env)
    if a.record_save:
        with r.step('Record this release save in a private corpus copy'):
            corpus = out / 'save-corpus'
            if not r.dry:
                shutil.copytree(ROOT / 'tools/dev/saves/corpus', corpus)
            r.cmd([py, 'tools/dev/saves/releases.py', 'add', str(build) + '.cue',
                   '--exe', build / 'exe/SLUS_010.32', '--corpus', corpus,
                   '--name', info['version'] + '-' + info['commit'][:8],
                   '--version', info['version'], '--commit', info['commit'],
                   '--date', info['date'], '--from', a.record_save,
                   '--work', out / 'save-recording'], env)
    if not a.skip_browser:
        with r.step('USA browser suite on candidate before deployment'):
            browser(r, out, engine, bases, sources, env, a.browser_timeout)
    else:
        r.times.append(('USA browser suite (--skip-browser)', 0, 'SKIPPED'))
    with r.step('Pack release (package only, never images) and SHA-1 inventory'):
        archive = out / ('horizon-' + info['version'] + '.tar.gz')
        if not r.dry:
            pack_release(package, archive)
            for p in [Path(str(build) + '.bin'), archive, *sorted(package.rglob('*')),
                      *sorted(engine.rglob('*'))]:
                if p.is_file() and not python_cache(p):
                    r.sums[str(p)] = sha1(p)
    assets = []
    if a.update_from:
        with r.step('Player update deltas against the previous release discs, and their check'):
            assets = update_assets(r, a, out, info['version'])
    if a.tag:
        with r.step('Release discs kept for the next cut\'s updates'):
            if not r.dry:
                store_release_discs(a, out, out / 'update-discs')
        with r.step('Update edges gate: every previous-version disc updates to this release'):
            if not r.dry:
                audit_update_edges(a, out)
    with r.step('Verify checkout still names the built commit'):
        if not r.dry and identity(a.tag) != info:
            raise RuntimeError('checkout or version changed during build')
    if a.deploy:
        with r.step('Deploy candidate engine and page'):
            r.cmd(['web/deploy.sh'], dict(env, RELEASE=str(package), ENGINE=str(engine)))
    if a.publish:
        with r.step('Push owner tag and create GitHub release'):
            r.cmd(['git', 'push', a.remote, f'refs/tags/{a.tag}:refs/tags/{a.tag}'])
            r.cmd(['gh', 'release', 'create', a.tag, archive, *assets, '--verify-tag',
                   '--title', 'Digimon World Horizon ' + info['version'],
                   '--notes-file', a.notes_file])
            if not r.dry:
                keep_published_manifest(a, out)
        online_error = None
        with r.step('Online server: package, minimum version and restart for this release (after publishing)'):
            try:
                online_update(r, a, info, name, build, w, env, online)
            except RuntimeError as e:
                online_error = e
                print(f'!! the online server does not require {info["version"]} yet: {e}', flush=True)
        with r.step('Publish the engine source to the decompilation fork'):
            publish_engine_tree(r, a)
        if online_error:
            raise RuntimeError(f'published, but the online server was not updated: {online_error}')


def online_update(r, a, info, name, build, w, env, check):
    """After publishing: install this build's referee package on the local online server, drop -allow-dev, require
    this version and restart (tools/release_online.py). Not local or --skip-online-install: print the steps only."""
    from tools import release_online as ro
    version, cfg = info['version'], ro.settings()
    pkg = ROOT / 'build' / (name + '-online')
    manual = (f'by hand: online-server -install {pkg} -referee-dir {cfg["referee"]}; remove -allow-dev from the unit; '
              f'echo {version} > {cfg["min_version"]}; systemctl --user restart {cfg["service"]}; check_deploy.py --version')
    if a.skip_online_install or not (r.dry or ro.server_is_local(ONLINE_STATUS)):
        why = '--skip-online-install' if a.skip_online_install else f'no local online server at {ONLINE_STATUS}'
        print(f'Online server NOT updated ({why}); {manual}', flush=True)
        return
    have = (pkg / 'manifest.json').is_file() and (r.dry or subprocess.run(
        [sys.executable, 'tools/online/check_deploy.py', '--tree', str(w), '--manifest', str(pkg / 'manifest.json'), '-q'],
        cwd=ROOT, env=env, capture_output=True).returncode == 0)
    if not have:
        runs = ROOT / 'build' / (name + '-online-runs')
        try:
            r.cmd(ro.kits_argv(sys.executable, build, w, pkg, runs, a.jobs, ROOT / 'tools/online/arenas.txt'), env)
        except RuntimeError:  # exit 1 = some arenas not proven, like tools/dev/build.py accepts
            if not (pkg / 'arenas.json').is_file():
                raise
        for scratch in ('scratch', 'check'):
            if not r.dry:
                shutil.rmtree(pkg / scratch, ignore_errors=True)
    verify = [str(x) for x in (*check, '--version', version)]
    if r.dry:
        print(f'plan: online-server -install {pkg}; drop -allow-dev; min-version {version}; restart; {shlex.join(verify)}')
        return
    ro.install(version, pkg, verify, lambda argv: r.cmd(argv, None), cfg)


def audit_script_buffers(paths, build):
    """Gate: no DG.SCN entry of a finished disc image (or folder of them) is bigger than the executable's MAP_SCRIPT_BUFFER,
    no MAPHEAD.SCN than its MAPHEAD_SCRIPT_BUFFER (tools/script_buffers.py; an oversize one hangs the next screen change)."""
    facts = Path(build) / 'derived/exe-facts.json'
    maphead = (json.loads(facts.read_text()).get('maphead_script_max') if facts.exists() else None) or script_buffers.MAPHEAD_SCRIPT_MAX
    seen, problems = script_buffers.audit([str(p) for p in paths], maphead_max=maphead)
    if problems:
        raise RuntimeError('script buffer gate failed:\n' + '\n'.join(problems))
    print(f'script buffers: {seen} files within MAP_SCRIPT_BUFFER and MAPHEAD_SCRIPT_BUFFER', flush=True)


def release_discs_root(a):
    return Path(getattr(a, 'release_discs', None) or release_discs.default_cache())


def store_release_discs(a, out, discs):
    """Keep this cut's 14 output discs in CACHE/<version>/ (tools/update/release_discs.py) for the next cut's update edges."""
    version, _ = release_discs.package_outputs(out / 'package/manifest.json')
    manifest = out / 'update/horizon-update.txt'
    dest = release_discs.store(release_discs_root(a), version, discs, out / 'package/manifest.json',
                               manifest if manifest.is_file() else None)
    (out / 'release-discs.json').write_text(json.dumps({'version': version, 'cache': str(dest)}) + '\n')
    print(f'release discs of {version} kept in {dest}', flush=True)


def keep_published_manifest(a, out):
    """After publishing: the disc cache keeps the manifest that went out, the one the next cut must extend."""
    manifest = out / 'update/horizon-update.txt'
    version, _ = release_discs.package_outputs(out / 'package/manifest.json')
    dest = release_discs_root(a) / version
    if manifest.is_file() and dest.is_dir():
        shutil.copy2(manifest, dest / manifest.name)


def audit_update_edges(a, out):
    """Gate: the release manifest out/update/horizon-update.txt updates every disc of the previous version to this
    release's disc of the same key, keeps every published edge and has the four player lines (release_discs.gate).
    --allow-missing-update-edges turns a failure into a record in out/update-edges.json."""
    manifest = out / 'update/horizon-update.txt'
    prev_manifest = a.update_from / 'horizon-update.txt' if a.update_from else None
    cache = release_discs_root(a)
    prev_version = a.update_from.name if a.update_from and a.update_from.parent == cache else None
    problems, warnings, version = release_discs.gate_release(
        manifest if a.update_from else None, out / 'package/manifest.json', cache, prev_version,
        player_dir=a.player_assets, prev_manifest=prev_manifest if prev_manifest and prev_manifest.is_file() else None,
        prev_dir=a.update_from)
    allowed = bool(getattr(a, 'allow_missing_update_edges', False))
    for line in warnings:
        print('update edges warning: ' + line, flush=True)
    (out / 'update-edges.json').write_text(json.dumps(dict(version=version, passed=not problems, problems=problems,
                                                           warnings=warnings, allow_missing_update_edges=allowed),
                                                      indent=1) + '\n')
    if problems and not allowed:
        raise RuntimeError('update edges gate failed (players of these discs would get "No update is available"):\n'
                           + '\n'.join(problems))
    if problems:
        print('!! --allow-missing-update-edges: publishing WITHOUT these update edges (recorded in update-edges.json):\n'
              + '\n'.join(problems), flush=True)
    else:
        print(f'update edges: every disc of the previous version updates to {version}', flush=True)


def older_direct_edges(a, out, manifest):
    """[(version, key, disc)]: discs of versions before the previous one, kept in the disc cache, whose `plan` in MANIFEST
    does not end on this cut's disc of the same key (a release that missed their edge): they get a direct edge.
    Only when --update-from is the cache's own <previous version> folder."""
    cache, prev = release_discs_root(a), a.update_from.name
    if a.update_from.parent != cache or not manifest.is_file() or not (out / 'package/manifest.json').is_file():
        return []
    try:
        release_discs.mu.vkey(prev)
    except ValueError:
        return []
    _, new = release_discs.package_outputs(out / 'package/manifest.json')
    m = release_discs.mu.Manifest.load(manifest)
    found = []
    for v in release_discs.cached_versions(cache):
        if release_discs.mu.vkey(v) >= release_discs.mu.vkey(prev):
            continue
        for key, disc in sorted(release_discs.index(cache, v)['discs'].items()):
            path = cache / v / (key + '.bin')
            if key in new and path.is_file() and not release_discs.lands_on(m, disc['sha1'], new[key]):
                found.append((v, key, path))
    return found


def update_assets(r, a, out, version, new=None):
    """Deltas from the previous release's discs (a.update_from/<key>.bin) to this cut's, then the check.
    <key> is the make-release output key: us, de, eu, ..., jp1 and <base>+<source variant>. Returns the files to upload.
    The discs of a tagged cut go to the disc cache in their own step (store_release_discs).
    new: the folder make-release kept the output discs in (default out/update-discs)."""
    tool = ROOT / 'tools/update/make_update.py'
    new = new or out / 'update-discs'
    dest = out / 'update'
    manifest = dest / 'horizon-update.txt'
    prev = a.update_from / 'horizon-update.txt'
    keys = ['us', 'eu+dw3-us'] if r.dry else sorted(p.stem[len('everything-'):] for p in new.glob('everything-*.bin'))
    if not keys:
        raise RuntimeError('make-release kept no output disc')
    for key in keys:
        old = a.update_from / (key + '.bin')
        cmd = [sys.executable, tool, 'add', '--to-disc', new / ('everything-' + key + '.bin'),
               '--to-version', version, '--out', dest]
        if old.is_file() or r.dry:
            cmd += ['--from-disc', old]
        else:
            print(f'{key}: no previous disc cached, no update edge')
        if manifest.is_file():
            cmd += ['--prev-manifest', manifest]
        elif prev.is_file():
            cmd += ['--prev-manifest', prev]
        r.cmd(cmd)
    older = [] if r.dry else older_direct_edges(a, out, manifest)
    for v, key, old in older:   # a disc of an older version with no path to this release's disc of its key
        r.cmd([sys.executable, tool, 'add', '--from-disc', old, '--to-disc', new / ('everything-' + key + '.bin'),
               '--to-version', version, '--out', dest, '--prev-manifest', manifest])
    if a.player_assets:
        r.cmd([sys.executable, tool, 'players', manifest, a.player_assets])
    r.cmd([sys.executable, tool, 'check', manifest, dest, a.update_from, new,
           *sorted({str(Path(old).parent) for _, _, old in older})])
    if r.dry:
        return [manifest, dest / 'update-*.zst']
    return [manifest, *sorted(dest.glob('update-*.zst'))]


def engine_remote(a):
    """The fork that publishes the engine source: --engine-remote, else the repository dw_decomp of --remote's owner."""
    if getattr(a, 'engine_remote', None):
        return a.engine_remote
    return re.sub(r'[^/:]+$', 'dw_decomp.git', git('remote', 'get-url', a.remote).strip())


def publish_engine_tree(r, a):
    """Rebuild the engine branch from this checkout's series and push it with the tag horizon-TAG (releasing.md)."""
    r.cmd(['tools/engine_tree.sh', 'build'])
    r.cmd(['tools/engine_tree.sh', 'push', a.tag, engine_remote(a)], dict(os.environ, DW1H_PUBLISH='1'))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tag', nargs='?', help='existing annotated owner tag; omit for dev')
    p.add_argument('--dry-run', action='store_true', help='print commands; no builds, writes or deployment')
    p.add_argument('--keep-going', action='store_true', help='run independent steps after failures and write a complete failure list')
    p.add_argument('--resume', action='store_true', help='resume --out after verifying completed input/output hashes')
    p.add_argument('--step-workers', type=int, default=4, help='bounded concurrent recovery phases')
    p.add_argument('--preflight-only', action='store_true', help='clean/tag, save file gate and fast tests only')
    p.add_argument('--save-check-emu', action='store_true')
    p.add_argument('--ending-card', type=Path,
                   help='private save before the final fight; run ending/credits gate alongside packaging')
    p.add_argument('--emu-port-base', type=int, default=38410,
                   help='three private emulator API ports starting here (default 38410)')
    p.add_argument('--base-jobs', type=int, default=4)
    p.add_argument('--worker-memory-mib', type=int, default=6144)
    p.add_argument('--derive-cache', type=Path, default=ROOT / 'build/release-derive-cache')
    p.add_argument('--no-derive-cache', action='store_true', help='uncached sequential/parallel comparison')
    p.add_argument('--quiet-machine', action='store_true',
                   help='record that other heavy jobs have been paused for timing the cut')
    p.add_argument('--record-save', type=Path, metavar='SEED.mcd',
                   help='also run releases.py add into OUT/save-corpus (emulator; owner commits the new pair later)')
    p.add_argument('--skip-browser', action='store_true')
    p.add_argument('--browser-timeout', type=int, default=3600, help='browser reconstruction deadline in seconds')
    p.add_argument('--deploy', action='store_true', help='deploy to the configured server (off by default)')
    p.add_argument('--skip-online-check', action='store_true',
                   help='with --publish: publish even when the online referee package is of other battle code')
    p.add_argument('--skip-online-install', action='store_true',
                   help='with --publish: do not update the local online server (package, -allow-dev, min-version, restart)')
    p.add_argument('--publish', action='store_true', help='push tag and gh release create (off by default)')
    p.add_argument('--update-from', type=Path, metavar='DIR',
                   help='the previous release discs in DIR (<key>.bin, horizon-update.txt); a tagged cut defaults to '
                        'RELEASE_DISCS/<previous version> and fails at once when those discs are incomplete')
    p.add_argument('--release-discs', type=Path, metavar='CACHE',
                   help='disc cache: every tagged cut keeps its discs in CACHE/<version>/ (default $HORIZON_RELEASE_DISCS, '
                        'else release-discs/cache beside the main checkout)')
    p.add_argument('--allow-missing-update-edges', action='store_true',
                   help='do not fail the cut when the update edges gate finds missing edges (recorded in update-edges.json)')
    p.add_argument('--player-assets', type=Path, metavar='DIR',
                   help='with --update-from: DIR holds the program archives the release carries (the four names in '
                        'tools/update/make_update.py PLAYER_FILES); their `player` lines go in the manifest')
    p.add_argument('--remote', default='origin')
    p.add_argument('--engine-remote', help='fork that receives the engine branch (default: dw_decomp of --remote\'s owner)')
    p.add_argument('--notes-file', type=Path)
    p.add_argument('--jobs', type=int, default=4)
    reuse = p.add_mutually_exclusive_group()
    reuse.add_argument('--prepare-reuse', action='store_true',
                       help='seal an existing final proof before tagging (no builds)')
    reuse.add_argument('--reuse-from', type=Path, metavar='HANDOFF',
                       help='reuse a sealed final proof from exactly the same git tree')
    for name in ('package', 'outputs', 'build', 'engine', 'bases', 'sources'):
        p.add_argument('--reuse-' + name, type=Path,
                       help='prepare-reuse input (' + name + '; bases/sources are KEY:PATH JSON)')
    p.add_argument('--out', type=Path, default=ROOT / 'build/releases' / dt.datetime.now(
        dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    a = p.parse_args(argv)
    if min(a.jobs, a.base_jobs, a.worker_memory_mib, a.browser_timeout) < 1:
        p.error('jobs, worker memory and browser timeout must be positive')
    if not 1024 <= a.emu_port_base <= 65533:
        p.error('--emu-port-base must leave three ports between 1024 and 65535')
    if a.ending_card:
        a.ending_card = a.ending_card.expanduser().resolve()
        if not a.ending_card.is_file():
            p.error('--ending-card does not exist')
    a.derive_cache = None if a.no_derive_cache else a.derive_cache.expanduser().resolve()
    if a.prepare_reuse and any(getattr(a, 'reuse_' + name) is None for name in
                              ('package', 'outputs', 'build', 'engine', 'bases', 'sources')):
        p.error('--prepare-reuse requires --reuse-{package,outputs,build,engine,bases,sources}')
    if not a.prepare_reuse and any(getattr(a, 'reuse_' + name) is not None for name in
                                   ('package', 'outputs', 'build', 'engine', 'bases', 'sources')):
        p.error('--reuse-* inputs belong to --prepare-reuse')
    if a.reuse_from:
        a.reuse_from = a.reuse_from.expanduser().resolve()
    a.release_discs = (a.release_discs or release_discs.default_cache()).expanduser().resolve()
    if a.update_from:
        a.update_from = a.update_from.expanduser().resolve()
    elif a.tag and not a.dry_run and not a.resume and not a.prepare_reuse and not a.reuse_from:
        prev = release_discs.previous_version(a.tag.lstrip('v'), a.release_discs)
        if prev:
            problems = release_discs.check_cache(a.release_discs, prev)
            if not problems:
                a.update_from = a.release_discs / prev
            elif not a.allow_missing_update_edges:
                p.error(f'the discs of the previous release v{prev} are not complete in {a.release_discs}:\n  '
                        + '\n  '.join(problems) + '\n' + release_discs.rebuild_hint(a.release_discs, prev)
                        + '\n(or --allow-missing-update-edges, recorded)')
    if a.player_assets:
        if not a.update_from:
            p.error('--player-assets goes with --update-from')
        a.player_assets = a.player_assets.expanduser().resolve()
    if a.notes_file:
        a.notes_file = a.notes_file.expanduser().resolve()
    if a.publish and (not a.tag or not a.notes_file or not a.notes_file.is_file()):
        p.error('--publish requires tag and an existing --notes-file')
    if a.record_save:
        a.record_save = a.record_save.expanduser().resolve()
        if not a.record_save.is_file():
            p.error('--record-save seed does not exist')
    if a.keep_going or a.resume:
        a._provided=sorted({word.split('=',1)[0] for word in (sys.argv[1:] if argv is None else argv) if word.startswith('--')})
        if a.step_workers < 1:p.error('--step-workers must be positive')
        from release_recovery import driver
        return driver(a)
    r = Run(a.dry_run, a.out.expanduser().resolve())
    result = 'ok'
    try:
        pipeline(a, r)
    except (Exception, KeyboardInterrupt) as e:
        result = f'FAILED: {e}'
        print(result, file=sys.stderr)
    finally:
        r.summary(result)
    return 0 if result == 'ok' else 1


if __name__ == '__main__':
    sys.exit(main())
