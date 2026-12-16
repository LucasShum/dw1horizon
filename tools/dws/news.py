"""The build's progress news (tools/derive/progress.py) for the compiler: a lone `tools/dws.py` run has no `tools` package
to import it from, and then every call does nothing."""
import contextlib

try:
    from tools.derive import progress
except ImportError:
    class progress:
        @staticmethod
        def say(text=''):
            pass

        @staticmethod
        @contextlib.contextmanager
        def section(label):
            yield

        @staticmethod
        def items(seq, what, name=None):
            return seq
