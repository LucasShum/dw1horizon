"""Regional title inputs must reach derive and receive their own release hashes."""
import hashlib
import json
from pathlib import Path
import struct
import unittest
from unittest import mock

from tools import title_stamp
from tools.patcher.dwpatch import regional_derive


def title_tim(ink):
    """an 8-bit 320x256 TIM like TITLE256: transparent (255) but the pixels of ink, {(x, y): index}"""
    w, h = 320, 256
    pix = bytearray([255]) * (w * h)
    for (x, y), v in ink.items():
        pix[y * w + x] = v
    clut = struct.pack('<IHHHH', 12 + 512, 0, 480, 256, 1) + bytes(512)
    return bytearray(struct.pack('<II', 0x10, 9) + clut + struct.pack('<IHHHH', 12 + len(pix), 768, 0, w // 2, h) + pix)


class RegionalTitles(unittest.TestCase):
    def test_only_consumed_regional_inputs_require_replay(self):
        files = {'MOVIE/OP1.STR': {'how': 'own'}, 'ETCNA/TITLE256.TIM': {'how': 'own'}}
        mapping = {'files': files}
        self.assertFalse(regional_derive(None, files))
        self.assertFalse(regional_derive(mapping, ['MAP/MAP0/GCITY00.MAP']))
        self.assertTrue(regional_derive(mapping, ['ETCNA/TITLE256.TIM']))
        self.assertTrue(regional_derive(dict(files={}, localize_tool='fromjp.py'), []))

    def test_all_european_mappings_keep_title_without_canonical_pixel_ops(self):
        root = Path(__file__).resolve().parents[1]
        for region in ('eu', 'fr', 'de', 'es', 'it'):
            with self.subTest(region=region):
                mapping = json.loads((root / f'mods/base-discs/dw1-{region}.json').read_text())
                title = mapping['files']['ETCNA/TITLE256.TIM']
                self.assertEqual(title['how'], 'own')
                self.assertEqual(title['source'], 'ETCNA/TITLE256.TIM')
                self.assertNotIn('ops', title)
                self.assertTrue(regional_derive(mapping, ['ETCNA/TITLE256.TIM']))
                self.assertEqual(mapping['files']['ETCNA/TITLE2.TIM']['how'], 'same')

    def test_a_narrower_press_start_line_is_centred_alone_in_the_quad(self):
        # the European line: "Press Start Button" in columns 0-114, its language list ("English...") from column 115
        line = {(x, 245): 0 for x in (0, 114)}
        line.update({(x, y): 0 for x in range(115, 121) for y in (241, 245, 249)})
        data = title_tim(line)
        pix = len(data) - 320 * 256
        with mock.patch.dict(title_stamp.RELEASE_PRESS_START, {hashlib.sha1(data).hexdigest(): 115}):
            out = title_stamp.press_start_fit(bytearray(data))
        u, v, w, h = title_stamp.PRESS_START
        shown = {(x, y) for y in range(v, v + h) for x in range(u, u + w) if out[pix + y * 320 + x] != 255}
        self.assertEqual(shown, {(3, 245), (117, 245)})   # moved by (121 - 115) // 2, the E gone
        self.assertEqual(out[:pix], data[:pix])            # header and CLUT as they were

    def test_other_titles_are_left_alone(self):
        data = title_tim({(x, 245): 0 for x in range(0, 121)})
        self.assertEqual(title_stamp.press_start_fit(bytearray(data)), data)

    def test_press_start_colours_are_looked_up_in_the_discs_own_palette(self):
        # the Japanese TITLE256 has the USA colours in another order: white at 71, clear at 8 (the Press Start line our
        # recipes draw in other languages was green with a grey box there)
        usa = title_tim({})
        struct.pack_into('<4H', usa, 20, *[title_stamp.USA_COLOURS[i] for i in (0, 91, 181, 192)])
        struct.pack_into('<H', usa, 20 + 2 * 255, title_stamp.USA_COLOURS[255])
        self.assertEqual([title_stamp.disc_index(usa, i) for i in (0, 255)], [0, 255])
        jp = title_tim({})
        for i, v in zip((71, 220, 214, 228, 8), (0x7FFF, 0x56B5, 0x2529, 0x2108, 0x8000)):
            struct.pack_into('<H', jp, 20 + 2 * i, v)
        self.assertEqual([title_stamp.disc_index(jp, i) for i in (0, 91, 181, 192, 255)], [71, 220, 214, 228, 8])
        with self.assertRaises(SystemExit):
            title_stamp.disc_index(title_tim({}), 0)     # a palette without the colour

    def test_start_picture_keeps_the_line_palette_and_never_draws_clear(self):
        # a Japanese-like palette (white at 71) and a line of ink in rows 241-250: after the picture goes in,
        # those entries and rows are as they were and no pixel of the picture uses a clear colour
        tim = title_tim({(x, 241 + y): 71 if (x + y) % 3 else 220 for x in range(120) for y in range(10)})
        for i in range(256):
            struct.pack_into('<H', tim, 20 + 2 * i, (i * 37 + 1) & 0x7FFF)
        for i, v in ((71, 0x7FFF), (220, 0x56B5), (255, 0x8000)):
            struct.pack_into('<H', tim, 20 + 2 * i, v)
        px0 = 8 + 524 + 12
        out = title_stamp.start_background(bytearray(tim), 'ETCNA/TITLE256.TIM')
        self.assertEqual(len(out), len(tim))
        self.assertEqual(out[px0 + 240 * 320:], tim[px0 + 240 * 320:])           # the line's rows
        for i in (71, 220, 255):
            self.assertEqual(out[20 + 2 * i:22 + 2 * i], tim[20 + 2 * i:22 + 2 * i])
        used = set(out[px0:px0 + 240 * 320])
        clut = struct.unpack_from('<256H', out, 20)
        self.assertFalse([i for i in used if clut[i] in (0, 0x8000)])
        self.assertEqual(sum(1 for v in clut if v == 0x7FFF), 1)                  # disc_index still finds white
        self.assertNotEqual(out[px0:px0 + 240 * 320], tim[px0:px0 + 240 * 320])

    def test_side_strips_are_a_tim_of_their_own_at_the_free_vram_place(self):
        centre = title_tim({})
        for i in range(256):
            struct.pack_into('<H', centre, 20 + 2 * i, (i * 37 + 1) & 0x7FFF)
        struct.pack_into('<H', centre, 20 + 2 * 255, 0x8000)
        for name, (png, _, _) in title_stamp.SIDES.items():
            data = title_stamp.sides_tim(png, centre)
            self.assertEqual(struct.unpack_from('<II', data, 0), (0x10, 9))
            self.assertEqual(struct.unpack_from('<HHHH', data, 12), (*title_stamp.SIDES_CLUT, 256, 1))
            self.assertEqual(struct.unpack_from('<HHHH', data, 8 + 12 + 512 + 4), (*title_stamp.SIDES_XY, 112, 240))
            self.assertEqual(len(data), 8 + 12 + 512 + 12 + 112 * 2 * 240, name)
            self.assertFalse(any(struct.unpack_from('<H', data, 20 + 2 * i)[0] == 0 for i in range(256)))


if __name__ == '__main__':
    unittest.main()
