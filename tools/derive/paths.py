"""Paths in the files a step writes: relative to the tree (the repository, or the patcher's tree), with forward slashes.

rule: a list or a definition a step writes (balance's files.txt, storycopies' plan.txt, plan's disc.txt and
newfiles.txt, the species' model and texture files) names a file of the tree by portable(): its bytes are then the same
in every tree and on every system, so the release's SHA-1 of it holds on the player's computer and the patcher can keep
the step between runs (stepstore.py). A reader takes it back with local(); a path outside the tree stays as it was.
build-full.sh and build-disc.py read disc.txt from the repository's root, where these paths are the same files."""
import os


def portable(root, p):
    """An absolute p under root: relative to it, with '/'. A relative p is already the tree's (EXTRA_FILES); a path
    outside the tree (another drive too) stays as it is."""
    if not os.path.isabs(p):
        return p.replace(os.sep, '/')
    a, r = os.path.normpath(p), os.path.normpath(os.path.abspath(root))
    try:
        inside = os.path.commonpath([os.path.normcase(a), os.path.normcase(r)]) == os.path.normcase(r)
    except ValueError:
        inside = False
    return os.path.relpath(a, r).replace(os.sep, '/') if inside else p


def local(root, p):
    """The file a path of portable() names: root joined to it (an absolute path stays as it is)."""
    return p if os.path.isabs(p) else os.path.join(root, *p.split('/'))
