"""What the build is doing right now, for the player's patcher (tools/derive/README.md, "Progress").

A slow computer can spend many minutes in one step; without news the patcher's window cannot tell slow from stuck. With
DERIVE_PROGRESS=1 (dwpatch sets it for the derive it starts) every say() becomes one line on the build's real
standard output:

    progress: cards › cards 3/16 › card 37/240 Agumon › palette

the enclosing sections (the step, the unit, a loop's item), then the text. Without it every call is a no-op: a
developer's build, the release recording and the browser print nothing more and do the same work.

    section(label)            a with-block: label joins the context of every line said inside it (said on entry)
    items(seq, what, name=)   iterate seq, each item a section "what i/n name(item)"
    say(text)                 one line (at most one every INTERVAL seconds: a line said sooner waits, and goes out
                              INTERVAL after the previous one unless a newer line replaced it)

Lines go out through the sink: this process's standard output, or (set_sink) a unit worker's pipe to the build
(runner.py), so the parallel workers' news reaches the patcher too. Nothing here touches a derived byte: no file is
written, no output of a step depends on it.
"""
import contextlib
import os
import sys
import threading
import time

PREFIX = 'progress: '
INTERVAL = 0.25          # seconds between two lines at most (a tight loop says much more than a window can show)
SEP = ' \u203a '         # ' › '

_on = os.environ.get('DERIVE_PROGRESS') == '1'
_sink = None             # None: this process's standard output; else a callable(text)
_context = []
_last = 0.0
_held = None             # a line said too soon after the previous one: the flusher sends it when its time comes
_lock = threading.Lock()
_flusher = None          # (the process that started it: a forked worker starts its own)


def enabled():
    return _on


def set_sink(fn, context=()):
    """A worker's lines go to fn(text) (the full line, without PREFIX) under `context` (the unit's labels)."""
    global _sink, _context, _last, _held
    with _lock:
        _sink, _context, _last, _held = fn, list(context), 0.0, None


def detach():
    """A worker's unit is over: a line still waiting is dropped, nothing more goes to its pipe (its result goes next)."""
    global _sink, _held
    with _lock:
        _sink, _held = (lambda text: None), None


def _after_fork():
    global _lock
    _lock = threading.Lock()     # (a fork while the parent's flusher held it would leave it held for good)


if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_after_fork)


def _emit(text):
    global _last, _held
    _last, _held = time.monotonic(), None
    if _sink is not None:
        try:
            _sink(text)
        except Exception:        # (news must never fail a build)
            pass
        return
    out = sys.__stdout__
    if out is None:
        return
    try:
        out.write(PREFIX + text.replace('\n', ' ') + '\n')
        out.flush()
    except (OSError, ValueError):
        pass


def _flush_loop():
    while True:
        time.sleep(INTERVAL / 2)
        with _lock:
            if _held is not None and time.monotonic() - _last >= INTERVAL:
                _emit(_held)


def _hold(line):
    global _held, _flusher
    _held = line
    if _flusher != os.getpid():
        _flusher = os.getpid()
        threading.Thread(target=_flush_loop, name='derive-progress', daemon=True).start()


def _line(text):
    return SEP.join([*_context, text] if text else _context)


def say(text=''):
    """One line: the context and text, now, or (said less than INTERVAL after the previous line) a little later."""
    if not _on:
        return
    with _lock:
        line = _line(text)
        if time.monotonic() - _last >= INTERVAL:
            _emit(line)
        else:
            _hold(line)


@contextlib.contextmanager
def section(label):
    """Everything said inside carries `label`; entering it is said (a long silent piece names itself)."""
    if not _on:
        yield
        return
    with _lock:
        _context.append(str(label))
    try:
        say()
        yield
    finally:
        with _lock:
            _context.pop()


def items(seq, what, name=None):
    """seq's items, each inside section('what i/n name'). name(item) -> its words (None: none)."""
    if not _on:
        yield from seq
        return
    seq = list(seq)
    n = len(seq)
    for i, item in enumerate(seq, 1):
        words = name(item) if name else None
        with section(f'{what} {i}/{n}' + (f' {words}' if words else '')):
            yield item
