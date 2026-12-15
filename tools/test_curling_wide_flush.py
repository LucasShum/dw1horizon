#!/usr/bin/env python3
"""Check curling's per-render tile flush reads nothing in Horizon Play's wide picture.

In the wide picture the map load puts every tile in video memory and nothing
streams, so `KAR_flushTiles` (called on every render pass of a match) must not
upload a tile. Before the fix it re-read the window's twelve tiles from the CD
on every pass and the match ran at about 4 ticks a second. In the console's
picture a window whose cells all match `TFS_CELL` must not upload either.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''
#include <stdint.h>
#include <stdio.h>
typedef struct { int16_t x, y, w, h; } RECT;
typedef struct { int16_t tileId; int16_t texU; int16_t texV; } MapTileData;
struct { MapTileData *tiles; int32_t width; int32_t height; } MAP_TILE_DATA;
int16_t MOD_WIDE_W;
int8_t MAP_TILE_X, MAP_TILE_Y, PREV_TILE_Y;
int8_t TFS_CELL[12];
static int uploads;
void tfsClearTile(RECT *r) { (void)r; uploads++; }
void tfsLoadTile(RECT *r, int32_t tile) { (void)r; (void)tile; uploads++; }
int DrawSync(int mode) { (void)mode; uploads++; return 0; }
@FUNCTION@
int main(void)
{
	static MapTileData tiles[8 * 8];
	int i, row, col, slot;
	for (i = 0; i < 64; i++) { tiles[i].tileId = (int16_t)i; tiles[i].texU = 576; tiles[i].texV = 512; }
	MAP_TILE_DATA.tiles = tiles; MAP_TILE_DATA.width = 8; MAP_TILE_DATA.height = 8;
	MAP_TILE_X = 2; MAP_TILE_Y = 3;
	for (i = 0; i < 12; i++) TFS_CELL[i] = -1;
	/* wide: tiles sit in their own slots, TFS_CELL never records them */
	MOD_WIDE_W = 426; uploads = 0;
	for (i = 0; i < 10; i++) KAR_flushTiles();
	if (uploads || PREV_TILE_Y != 3) { printf("wide uploads %d prev %d\n", uploads, PREV_TILE_Y); return 1; }
	/* console picture, every window cell already in the ring */
	MOD_WIDE_W = 0; PREV_TILE_Y = 0;
	for (row = 0; row < 3; row++) for (col = 0; col < 4; col++) {
		i = MAP_TILE_X + (MAP_TILE_Y + row) * 8 + col; slot = row * 4 + col;
		tiles[i].texU = (int16_t)(768 + (slot & 3) * 64); tiles[i].texV = (int16_t)((slot >> 2) * 128);
		TFS_CELL[slot] = i;
	}
	uploads = 0;
	KAR_flushTiles();
	if (uploads || PREV_TILE_Y != 3) { printf("matching uploads %d\n", uploads); return 1; }
	/* console picture, one stale cell: one load and one sync */
	TFS_CELL[5] = -7; uploads = 0;
	KAR_flushTiles();
	if (uploads != 2) { printf("stale uploads %d\n", uploads); return 1; }
	return 0;
}
'''


class CurlingWideFlush(unittest.TestCase):
    def test_no_tile_reads_in_wide_picture(self):
        def patched(tree):
            kar = tree/'src/kar/kar.c'
            return kar.exists() and 'void KAR_flushTiles(void)' in kar.read_text()
        if 'DW_CURLING_TREE' in os.environ:
            tree = Path(os.environ['DW_CURLING_TREE'])
        else:
            tree = next((t for t in (ROOT/'build/decomp-dev', ROOT/'build/decomp-int') if patched(t)),
                        ROOT/'build/decomp-dev')
        if not patched(tree) or not shutil.which('cc'):
            self.skipTest('needs prepared patched tree and host C compiler')
        source = (tree/'src/kar/kar.c').read_text()
        start = source.index('\nvoid KAR_flushTiles(void)\n{') + 1
        end = source.index('{', start) + 1
        depth = 1
        while depth:
            depth += (source[end] == '{') - (source[end] == '}')
            end += 1
        code = HARNESS.replace('@FUNCTION@', source[start:end])
        with tempfile.TemporaryDirectory() as folder:
            c = Path(folder)/'flush.c'
            binary = Path(folder)/'flush'
            c.write_text(code)
            subprocess.run(['cc', '-std=c99', '-O2', '-fwrapv', str(c), '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
