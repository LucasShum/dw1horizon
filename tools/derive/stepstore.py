"""Each step's files as the step left them: what lets the patcher skip, on a later run, a step whose files it already
has (docs/patcher.md, "Steps kept between runs"). derive build --hashes puts them in the manifest; --keep DIR also
copies them into DIR.

  hashes(out, outputs)       {output: SHA-1} of a step's outputs (a folder: each file in it, "folder/name"), the
                             names with "/" whatever the system
  keep(store, out, hashes)   copies each file into the store as objects/<2 digits>/<SHA-1> (written whole under a
                             temporary name, then renamed: a file there is complete); one already there is not copied
  restore(store, out, rel, sha)  the object back to out/rel, its SHA-1 checked while it is copied; False when the store
                             does not have it or it is not that SHA-1 (nothing is left at out/rel then)

rule: a step's files are hashed and kept in the step's own process as it ends, before a step after it can edit one in
place (plan's partner headroom on the models, retouch and the story on the maps): the store holds each step's files
as that step left them, which is what the release's checksums of the step are (tools/patcher/dwpatch.py
step_tables).
"""
import hashlib
import json
import os
import tempfile

CHUNK = 1 << 20
# the steps that read the source discs' files (build/NAME/source-games; tools/patcher/variantreuse.py SOURCE_STEPS):
# when every one is kept, derive build does not read the source discs
SOURCE_READERS = ('imports', 'record_originals', 'species')


def _walk(path):
    """The files of a folder output, sorted, relative to it with "/"."""
    out = []
    for dp, dns, fns in os.walk(path):
        dns.sort()
        for f in sorted(fns):
            out.append(os.path.relpath(os.path.join(dp, f), path).replace(os.sep, '/'))
    return out


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(CHUNK), b''):
            h.update(b)
    return h.hexdigest()


def hashes(out, outputs):
    """{output name: SHA-1}: outputs (manifest names, relative to out) as they are now; a folder gives one name per
    file in it. A declared output that is not there is left out (the step's own checks say whether it must be)."""
    res = {}
    for rel in outputs:
        p = os.path.join(out, rel)
        key = rel.replace(os.sep, '/')
        if os.path.isdir(p):
            for sub in _walk(p):
                res[key.rstrip('/') + '/' + sub] = sha1(os.path.join(p, *sub.split('/')))
        elif os.path.isfile(p):
            res[key] = sha1(p)
    return res


RUNS = os.path.join('derived', 'kept')


def run_record(out, name):
    return os.path.join(out, RUNS, name + '.json')


def forget_run(out, name):
    """A step about to run: its record goes first, so a step stopped half way is never taken for made."""
    try:
        os.remove(run_record(out, name))
    except FileNotFoundError:
        pass


def record_run(out, name, hashes):
    """A step that ended, its files kept: {output: SHA-1} in derived/kept/NAME.json (written whole, then renamed). Its
    files besides its outputs (reports, logs, lists a later step reads) are those of this run, in this tree."""
    path = run_record(out, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w') as f:
        json.dump(hashes, f, sort_keys=True)
    os.replace(path + '.tmp', path)


def last_run(out, name):
    try:
        with open(run_record(out, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def worth_keeping(a, name, hashes):
    """Whether a step's files go into the --keep store: always without --reuse; with it (the patcher's), only when
    they are the files the release names for the step (a step whose files name this build's folders never are: kept,
    it could not be used, and plan's alone are 400 MB)."""
    if not getattr(a, 'reuse', None):
        return True
    with open(a.reuse) as f:
        return json.load(f).get(name) == hashes


def object_path(store, sha):
    return os.path.join(store, 'objects', sha[:2], sha)


def keep(store, out, hashes):
    """Copies each file of hashes {name: SHA-1} (relative to out) into the store; -> bytes written."""
    written = 0
    for rel, sha in hashes.items():
        dst = object_path(store, sha)
        if os.path.isfile(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=sha + '.', suffix='.tmp', dir=os.path.dirname(dst))
        try:
            h = hashlib.sha1()
            with os.fdopen(fd, 'wb') as w, open(os.path.join(out, *rel.split('/')), 'rb') as r:
                for b in iter(lambda: r.read(CHUNK), b''):
                    h.update(b)
                    w.write(b)
            if h.hexdigest() != sha:            # (the file changed since it was hashed: keep nothing of it)
                os.remove(tmp)
                continue
            os.replace(tmp, dst)
            written += os.path.getsize(dst)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    return written


def restore(store, out, rel, sha):
    """The store's object sha to out/rel (made whole under a temporary name, then renamed) -> True; False when the
    store has no such object or its bytes are not that SHA-1."""
    src = object_path(store, sha)
    dst = os.path.join(out, *rel.split('/'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + '.restoring'
    try:
        h = hashlib.sha1()
        with open(src, 'rb') as r, open(tmp, 'wb') as w:
            for b in iter(lambda: r.read(CHUNK), b''):
                h.update(b)
                w.write(b)
    except FileNotFoundError:
        if os.path.exists(tmp):
            os.remove(tmp)
        return False
    if h.hexdigest() != sha:                    # (a damaged object: it goes, the step is made again)
        os.remove(tmp)
        try:
            os.remove(src)
        except OSError:
            pass
        return False
    os.replace(tmp, dst)
    return True


def ancestors(mods):
    """{step: every step it reads, through AFTER, transitively} of mods (graph.order's)."""
    after = {m.NAME: tuple(m.AFTER) for m in mods}
    out = {}

    def up(n):
        if n not in out:
            out[n] = set()
            for a in after.get(n, ()):
                out[n] |= {a} | up(a)
        return out[n]

    for n in after:
        up(n)
    return out


def choose(mods, table, store, out):
    """The steps of mods (build order) that are taken from the store: those the table has whose every file the store
    has and whose last run in this tree (out: record_run) made those very files, less those this rule sends back to be
    made.

    rule: a step is kept only where it last ran with the files the release names: the files it leaves besides its
    outputs (the overlays' reports, the story's per-language passes ...), which later steps may read, are then that
    run's, in this folder (the patcher keeps its build folder between runs: dwpatch.py StepStore).

    rule: a file several steps write (plan's partner headroom on the models, retouch and the story on the maps) is
    restored as the last kept writer left it, before any step runs. So a writer other than the first is made again
    when a step it comes after (AFTER, transitively) is made again: that step reads or writes the file as the earlier
    writers left it (README "Steps side by side": AFTER names every step whose files a step reads or writes)."""
    names = [m.NAME for m in mods]
    up = ancestors(mods)
    kept = [n for n in names if isinstance(table.get(n), dict) and last_run(out, n) == table[n]
            and all(os.path.isfile(object_path(store, s)) for s in table[n].values())]
    writers = {}
    for n in names:
        for rel in (table.get(n) or {}):
            writers.setdefault(rel, []).append(n)
    later = {w for ws in writers.values() if len(ws) > 1 for w in ws[1:]}
    kept = set(kept)
    while True:
        made = set(names) - kept
        back = {n for n in kept & later if up[n] & made}
        if not back:
            return [n for n in names if n in kept]
        kept -= back


def reuse(ctx, mods, table, store, kept=None):
    """Puts the files of the steps choose() keeps in place, in build order -> {step: (manifest entry, its plan or ())}.
    A file the store does not give back whole stops the build (SystemExit): the patcher then builds without the store.
    """
    from . import manifest
    kept = choose(mods, table, store, ctx.out) if kept is None else kept
    by = {m.NAME: m for m in mods}
    # (the build folder, its maps, and build/partner-headroom: the partner models species writes there, named by
    # their checksum, which plan puts on the disc: tools/models/partner_headroom.py)
    roots = tuple(os.path.join(os.path.abspath(p), '') for p in (ctx.out, ctx.out.rstrip(os.sep) + '-maps',
                                                                 os.path.join(ctx.root, 'build', 'partner-headroom')))
    for n in kept:
        for rel, sha in table[n].items():
            if not os.path.abspath(os.path.join(ctx.out, *rel.split('/'))).startswith(roots):
                raise SystemExit(f'derive: step {n}: a kept file outside the build folders: {rel}')
            if not restore(store, ctx.out, rel, sha):
                raise SystemExit(f'derive: step {n}: the kept file {rel} is missing or damaged')
    out = {}
    for n in kept:
        mod = by[n]
        outputs = mod.outputs(ctx)
        if set(hashes_names(ctx.out, [rel for rel, _ in outputs])) != set(table[n]):
            raise SystemExit(f'derive: step {n}: its kept files are not the files it makes')
        e = manifest.entry(ctx.out, mod, outputs, 0, None, dict(table[n]))
        e[2]['kept'] = True
        log = ctx.path('derived', 'logs', f'{n}.log')
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, 'w') as f:
            f.write('kept from an earlier run: every file the SHA-1 the release has\n')
        out[n] = (e, (mod.manifest_plan(ctx),) if hasattr(mod, 'manifest_plan') else ())
    return out


def hashes_names(out, outputs):
    """The names hashes() would give outputs, without reading them."""
    res = []
    for rel in outputs:
        p = os.path.join(out, rel)
        key = rel.replace(os.sep, '/')
        if os.path.isdir(p):
            res += [key.rstrip('/') + '/' + sub for sub in _walk(p)]
        elif os.path.isfile(p):
            res.append(key)
    return res
