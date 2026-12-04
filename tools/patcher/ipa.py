"""Put the player's patched disc inside Horizon Play for iPhone and iPad (docs/player.md, "iPhone and iPad"): one IPA
that starts the game with nothing to choose. The disc never leaves the player's computer: the patcher writes this IPA
next to the disc it built.

    python3 tools/patcher/ipa.py TEMPLATE.ipa DISC.cue OUT.ipa

The template is Horizon Play's own IPA (tools/player/ios/build_ipa.py). Its entries are copied as they are, and the
disc is added inside the app as "Digimon World Horizon.bin" and ".cue" (the player looks for that cue beside itself
when it is started with no disc, as the macOS app does). The result is NOT signed, and cannot be here: an iPhone only
runs an app signed for it, and the player does that on their own device with AltStore, SideStore or Sideloadly (a free
Apple ID is enough; the app then has to be refreshed every 7 days). The same bundle id keeps the saves across a
refresh. Standard library only, so it is frozen into the desktop patcher like apk.py and mac_app.py.
"""
import os
import sys
import zipfile

try:
    from . import setup_exe
except ImportError:
    import setup_exe

NAME = setup_exe.DISC_NAME
CHUNK = 1 << 20


class IpaError(Exception):
    pass


def build(template, cue, out, progress=lambda n: None):
    """OUT = a copy of the TEMPLATE IPA with the disc of CUE inside the app."""
    text, image = setup_exe.read_cue(cue)
    with zipfile.ZipFile(template) as zin:
        apps = sorted({n.split('/')[1] for n in zin.namelist()
                       if n.startswith('Payload/') and n.split('/')[1].endswith('.app')})
        if len(apps) != 1:
            raise IpaError(f'{template}: not a Horizon Play IPA (expected one Payload/*.app)')
        base = f'Payload/{apps[0]}/'
        tmp = out + '.part'
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                if info.filename.startswith(base + '_CodeSignature/'):
                    continue   # the player's tool signs it again
                zout.writestr(info, zin.read(info.filename), compress_type=info.compress_type)
            cue_info = zipfile.ZipInfo(base + NAME + '.cue', date_time=(2024, 1, 1, 0, 0, 0))
            cue_info.external_attr = 0o644 << 16
            zout.writestr(cue_info, text.encode('utf-8'), compress_type=zipfile.ZIP_DEFLATED)
            bin_info = zipfile.ZipInfo(base + NAME + '.bin', date_time=(2024, 1, 1, 0, 0, 0))
            bin_info.external_attr = 0o644 << 16
            bin_info.compress_type = zipfile.ZIP_STORED   # a disc image does not compress, and the phone reads it in place
            with open(image, 'rb') as src, zout.open(bin_info, 'w', force_zip64=True) as dst:
                while True:
                    block = src.read(CHUNK)
                    if not block:
                        break
                    dst.write(block)
                    progress(len(block))
    os.replace(tmp, out)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3:
        raise SystemExit(__doc__)
    build(*argv)
    print(argv[2])


if __name__ == '__main__':
    main()
