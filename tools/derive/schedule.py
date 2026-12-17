"""How derive build makes its steps: one after another in this process, or side by side (tools/derive/README.md,
"Steps side by side").

    step(a, ctx, mod)         one step here: its log, -> (its manifest entry, its plan)
    concurrent(a, ctx, mods)  whether this build makes its steps side by side
    run(a, ctx, mods, m)      makes them side by side, their entries put in m in build order

rule: one process, the steps in build order (graph.order), is the reference. With --jobs above 1 (and no --strict, no
--record, no build cache: those stay in one process) a step starts as soon as the steps it reads (AFTER) are done,
each in a process of its own (a fork of this one, where fork is safe: runner.start_method; else spawned), so a step
that keeps one core busy (species, sound, plan) or the last units of a step do not leave the other cores idle. Every
process of the build shares one budget of --jobs tokens (runner._budget): a step's process holds one, which its first
unit worker uses, and every further worker takes one more, so no more than --jobs processes work at once.

What makes the bytes the same: AFTER names every step whose files a step reads or writes, and WAITS the ones only a
check of its reads (graph.py; an audit of every file each step opened, listed, removed or wrote found the ones it
missed). The steps with the longest chain of steps waiting on them (_depth) start first, and a
free token goes to them when they wait for one (runner.take_token). Each step writes its own log as in one
process; each hashes its files when it ends, before any step that reads them starts (manifest.entry), and the build
puts the entries in the manifest in build order (manifest.put), so the manifest has the same keys in the same order.
Only the "derive STEP: ..." lines come in the order the steps end (the patcher reads them as such).
"""
import os
import signal
import sys
import time

from . import graph, manifest, progress, runner

ROOT = runner.ROOT
# the folders a step may read when the input recorder is on (the bundle's roots and the player's extracted files)
READ_ROOTS = ('tools', 'content', 'story', 'mods', 'extracted', 'decomp/config', 'text/ours', 'text/es', 'text/en.json',
              'text/es.json', 'docs/data')
POLL = 0.05        # seconds between two looks at the budget while a step could start and no token is free


def step(a, ctx, mod, usa=(), record_cached=False):
    """Makes one step here, writes its log -> (its manifest entry (manifest.entry: its files hashed now), (its "plan",)
    or ()). A step's failure stops the build (SystemExit)."""
    ctx.lines, ctx.inputs = [], set()
    if getattr(a, 'keep', None):
        from . import stepstore
        stepstore.forget_run(ctx.out, mod.NAME)      # (a step stopped half way: none of what it left is used)
    t0 = time.perf_counter()
    try:
        with ctx.calling(), progress.section(mod.NAME):   # (with --record: what the step's own code opens, besides its scripts and units)
            if record_cached:
                # Instrumentation is not a dependency of the player's replay.
                from .cache import record_step
                record_step(ctx, mod, os.environ['DW_RECORD_CACHE'])
            elif os.environ.get('DW_BUILD_CACHE') and not a.strict:
                from .cache import build_step
                build_step(ctx, mod)
            else:
                mod.build(ctx)
        if a.checks and hasattr(mod, 'check'):
            mod.check(ctx)
    except runner.StepError as e:
        raise SystemExit(f'derive: step {mod.NAME} failed: {e}')
    finally:
        with open(ctx.path('derived', 'logs', f'{mod.NAME}.log'), 'w') as f:
            f.write('\n'.join(ctx.lines) + '\n')
    secs = time.perf_counter() - t0
    inputs = None
    if a.record:
        inputs = sorted(os.path.relpath(p, ROOT) if p.startswith(ROOT + os.sep) else p for p in ctx.inputs)
        outside = [p for p in inputs if os.path.isabs(p) or not p.startswith(READ_ROOTS)]
        if outside:
            print(f'note: step {mod.NAME} read {len(outside)} files outside the bundle roots: {", ".join(outside[:5])}')
        # rule: no derived byte may come from a file only the USA disc has (the package serves every release)
        bad = [p for p in inputs if p.startswith('extracted/') and p[len('extracted/'):] in usa]
        if bad:
            raise SystemExit(f'derive: step {mod.NAME} read {", ".join(bad)}: needs-usa files (mods/base-discs), '
                             'which no other release has')
    outputs = mod.outputs(ctx)
    hashed = None
    if getattr(a, 'hashes', False) or getattr(a, 'keep', None):
        # (stepstore.py: every output's SHA-1 as the step leaves it, here, before a step after it can edit one; --keep:
        # copied into the store for a later run to reuse; a store that cannot take them costs that reuse, not the build)
        from . import stepstore
        hashed = stepstore.hashes(ctx.out, [rel for rel, _ in outputs])
        if getattr(a, 'keep', None) and stepstore.worth_keeping(a, mod.NAME, hashed):
            try:
                stepstore.keep(a.keep, ctx.out, hashed)
                stepstore.record_run(ctx.out, mod.NAME, hashed)
            except OSError as err:
                print(f'note: step {mod.NAME}: its files were not kept for a later run ({err})', flush=True)
    e = manifest.entry(ctx.out, mod, outputs, secs, inputs, hashed)
    return e, ((mod.manifest_plan(ctx),) if hasattr(mod, 'manifest_plan') else ())


def concurrent(a, ctx, mods):
    """Steps side by side: more than one job and one step, and none of what keeps one process (--strict: the browser has
    no processes; --record: the audit hook sees only this process; the developer's build caches; DERIVE_STEPS=serial)."""
    return (ctx.jobs > 1 and len(mods) > 1 and not a.strict and not a.record and not runner.strict()
            and not os.environ.get('DW_BUILD_CACHE') and not os.environ.get('DW_RECORD_CACHE')
            and os.environ.get('DERIVE_STEPS', '') != 'serial')


def _child(conn, a, ctx, module, budget, want, rank, me, spawned):
    """A step's process: makes the step of `module` (step()) and sends ('ok', entry, plan) or ('fail', message,
    traceback); its progress lines go to the build through the same pipe, before the result."""
    if spawned:
        runner._spawned()
    if os.name == 'posix':           # (stopped after another step failed: its unit workers are stopped too, run_units)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    runner._budget, runner._want, runner._rank, runner._me = budget, want, rank, me
    if progress.enabled():
        progress.set_sink(lambda text: conn.send(('progress', text)))
    import importlib
    mod = importlib.import_module(module)
    name = mod.NAME
    try:
        res = ('ok',) + step(a, ctx, mod)
    except SystemExit as e:
        res = ('fail', e.code if isinstance(e.code, str) else f'derive: step {name} failed: exit {e.code}', '')
    except BaseException as e:        # noqa: B902
        import traceback
        res = ('fail', f'derive: step {name} failed: {type(e).__name__}: {e}', traceback.format_exc())
    if progress.enabled():
        progress.detach()
    sys.stdout.flush(); sys.stderr.flush()
    conn.send(res)
    conn.close()


def _depth(name, after):
    """How many steps the longest chain of steps waiting on `name` has, itself included: of the steps ready at once, the
    one with the longest chain behind it starts first (imports, whose chain ends the build)."""
    return 1 + max((_depth(n, after) for n, a in after.items() if name in a), default=0)


def run(a, ctx, mods, m, quiet=False):
    """Makes mods (in build order) side by side, each when the steps it reads are done, and puts their manifest entries
    in m in build order. A failed step stops the others and the build (SystemExit with its message)."""
    import multiprocessing
    from multiprocessing.connection import wait
    method = runner.start_method()
    mp = multiprocessing.get_context(method)
    budget = mp.Semaphore(ctx.jobs)
    names = [mod.NAME for mod in mods]
    module = {mod.NAME: mod.__name__ for mod in mods}
    after = {mod.NAME: [x for x in tuple(mod.AFTER) + tuple(graph.waits(mod)) if x in names] for mod in mods}
    entries, plans = {}, {}
    rank = [_depth(n, after) for n in names]
    want = mp.RawArray('b', len(names))   # (runner.take_token: a step that waits for a token, steps not started too)
    todo = sorted(names, key=lambda n: -rank[names.index(n)])     # (stable: build order among the same rank)
    running = {}                      # connection -> (process, name)
    try:
        while todo or running:
            starved = False
            for name in [n for n in todo if all(x in entries for x in after[n])]:
                if not runner.take_token(want, rank, names.index(name), budget):
                    starved = True
                    break
                todo.remove(name)
                sys.stdout.flush(); sys.stderr.flush()     # (a forked step would print this process's buffer again)
                c, theirs = mp.Pipe(duplex=False)
                p = mp.Process(target=_child, args=(theirs, a, ctx, module[name], budget, want, rank,
                                                       names.index(name), method != 'fork'),
                               name=f'derive {name}')
                p.start()
                theirs.close()
                running[c] = (p, name)
            for c in wait(list(running), POLL if starved else None):
                p, name = running[c]
                try:
                    res = c.recv()
                except (EOFError, OSError):
                    p.join(5)
                    raise SystemExit(f'derive: step {name}: its process stopped without a result (exit code '
                                     f'{p.exitcode})') from None
                if res[0] == 'progress':
                    progress.say(res[1])
                    continue
                del running[c]
                c.close(); p.join()
                budget.release()
                if res[0] == 'fail':
                    if res[2]:
                        sys.stderr.write(res[2])
                    raise SystemExit(res[1])
                e, plan = res[1], res[2]
                entries[name], plans[name] = e, plan
                if not quiet:
                    print(f'derive {name}: {len(e[2]["outputs"])} files, {e[2]["seconds"]:.2f} s', flush=True)
    finally:
        for c, (p, _) in running.items():     # (after a failure: the steps still running are stopped)
            if p.is_alive():
                p.terminate()
        for c, (p, _) in running.items():
            p.join(10)
            if p.is_alive():
                p.kill(); p.join()
    for name in names:
        manifest.put(m, entries[name])
        if plans[name]:
            m['plan'] = plans[name][0]
