#!/usr/bin/env python3
"""Compile the field's entity collision and check that a Tamer inside a Digimon's box can step out of it.

Run: python3 tools/dev/playtest/tamer_step_out_host.py build/decomp-dev

The Tamer's box blocks him on any overlap with a visible Digimon (free field control), so a Tamer left inside one
could never move again (a player stuck inside the Green Gym Koromon, v0.0.12). Checked here with the game's own
entityCheckCollision, entityCheckEntityCollision and entityIsInEntity: walking into a Digimon is still blocked, standing
still against it still reports it (talk), and from inside a step away is free while a step deeper is not. The step
itself (entityMoveForward, GTE maths) and the map collision are stubbed.
"""
from pathlib import Path
import subprocess
import sys
import tempfile


def block(source, first, last):
    """from the definition that starts `first` up to (not including) the line that starts `last`; prototypes skipped"""
    start = source.index('\n' + first) + 1
    while source.index(';', start) < source.index('{', start):
        start = source.index('\n' + first, start) + 1
    return source[start:source.index('\n' + last, start) + 1]


def main():
    tree = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/decomp-dev')
    source = (tree / 'src/main/map.c').read_text()
    if 'modTamerStepsOut' not in source:
        print('FAIL: map.c has no modTamerStepsOut (the step-out patch is not applied)')
        return 1
    check = block(source, 'static int32_t modTamerStepsOut(', 'void collisionGrace(')
    boxes = block(source, 'int32_t entityCheckEntityCollision(', 'int32_t entityIsOffScreen(')
    code = r'''
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
typedef struct { int16_t vx, vy, vz, pad; } SVECTOR;
typedef struct { int32_t vx, vy, vz, pad; } VECTOR;
typedef struct { int16_t x, y, w, h; } RECT;
#define setRECT(r, X, Y, W, H) ((r)->x = (X), (r)->y = (Y), (r)->w = (W), (r)->h = (H))
typedef struct { SVECTOR rotation; VECTOR location; } PositionData;
typedef struct { int32_t locX, locY, locZ; uint8_t animId; uint8_t animFlag; } EntityAnim;
typedef struct { int32_t type; PositionData *posData; EntityAnim anim; int8_t isOnMap; int8_t isOnScreen; } Entity;
typedef struct { Entity entity; struct { struct { int16_t currentHP; } current; } stats; } DigimonEntity;
static struct { int16_t radius; } PARA[4] = { { 100 }, { 133 }, { 100 }, { 60 } };
#define DIGI_PARA(t) (PARA[(t)])
static int32_t GAME_STATE;
static uint32_t POLLED_INPUT, POLLED_INPUT_PREVIOUS;
#define CONFIRM_BUTTON 0x20
static Entity *ENTITY_TABLE[10];
static int32_t STEP_X, STEP_Z;
static int32_t isInvisible(Entity *e) { return e == NULL || e->isOnScreen == 0 || e->isOnMap == 0; }
static int32_t checkMapCollision(Entity *e, int32_t a, int32_t b) { (void)e; (void)a; (void)b; return 0; }
static int32_t entityCheckCombatArea(Entity *e, VECTOR *v, int32_t a, int32_t b) { (void)e; (void)v; (void)a; (void)b; return 0; }
static void entityMoveForward(Entity *e) /* the probe: one step from the anim's position (map.c) */
{
	e->posData->location.vx = (e->anim.locX >> 15) + STEP_X;
	e->posData->location.vy = 0;
	e->posData->location.vz = (e->anim.locZ >> 15) + STEP_Z;
}
int32_t isRectInRect(RECT *rect, int32_t left, int32_t top, int32_t right, int32_t bottom);
int32_t entityIsInEntity(Entity *entityA, Entity *entityB);
''' + boxes + check + r'''
static PositionData pos[3];
static DigimonEntity npc;
static Entity tamer, partner;
static int failed, cases;

static void place(Entity *e, int32_t x, int32_t z)
{
	e->posData->location.vx = x;
	e->posData->location.vz = z;
	e->anim.locX = x * 32768;
	e->anim.locZ = z * 32768;
}

static void expect(const char *what, Entity *who, int32_t x, int32_t z, int32_t sx, int32_t sz, int16_t want)
{
	int16_t got;

	place(who, x, z);
	STEP_X = sx;
	STEP_Z = sz;
	who->posData->rotation.vy = 0x200; /* no axis of the step is dropped (map.c zeroes one for the four straight headings) */
	got = entityCheckCollision(who == &tamer ? &partner : &tamer, who, 0, 0);
	cases++;
	if (got != want) {
		failed++;
		printf("FAIL %s: at (%d,%d) step (%d,%d) gave %d, expected %d\n", what, x, z, sx, sz, got, want);
	}
	if (who->posData->location.vx != x || who->posData->location.vz != z) {
		failed++;
		printf("FAIL %s: the probe did not put the location back\n", what);
	}
}

int main(void)
{
	tamer.type = 0;
	tamer.posData = &pos[0];
	partner.type = 1;
	partner.posData = &pos[1];
	npc.entity.type = 2; /* Koromon, radius 100: the boxes touch at 200 */
	npc.entity.posData = &pos[2];
	npc.stats.current.currentHP = 1;
	tamer.isOnMap = tamer.isOnScreen = 1;
	partner.isOnMap = partner.isOnScreen = 1;
	npc.entity.isOnMap = npc.entity.isOnScreen = 1;
	ENTITY_TABLE[0] = &tamer;
	ENTITY_TABLE[1] = &partner;
	ENTITY_TABLE[2] = &npc.entity;
	place(&npc.entity, 919, -3008);
	place(&partner, 0, 0);
	GAME_STATE = 0;

	/* outside: as before */
	expect("walk into it from the side", &tamer, 919 + 250, -3008, -50, 0, 2);
	expect("walk along it, clear", &tamer, 919 + 250, -3008, 0, 50, -1);
	expect("walk away from it", &tamer, 919 + 250, -3008, 50, 0, -1);
	expect("run into it diagonally", &tamer, 919 + 240, -3008 + 240, -50, -50, 2);
	/* inside (the report): a step away is free, a step deeper or standing still is not */
	expect("inside, step out to the right", &tamer, 919 + 100, -3008, 50, 0, -1);
	expect("inside, step out up", &tamer, 919 + 100, -3008, 0, 50, -1);
	expect("inside, step deeper", &tamer, 919 + 100, -3008, -50, 0, 2);
	expect("inside, stand still (talk still sees it)", &tamer, 919 + 100, -3008, 0, 0, 2);
	expect("on its centre, any step leaves", &tamer, 919, -3008, 0, -50, -1);
	expect("on its edge, step out", &tamer, 919 + 200, -3008, 50, 0, -1);
	/* the partner keeps its own rule (leading edges only) */
	expect("partner inside steps out", &partner, 919 + 100, -3008, 50, 0, -1);
	expect("partner walks into it", &partner, 919 + 280, -3008, -60, 0, 2);
	/* a hidden Digimon never blocks */
	npc.entity.isOnScreen = 0;
	expect("hidden Digimon", &tamer, 919 + 100, -3008, -50, 0, -1);
	npc.entity.isOnScreen = 1;
	/* outside free field control (battles) the Tamer has the leading-edge rule as before */
	GAME_STATE = 1;
	expect("battle: inside, step out", &tamer, 919 + 100, -3008, 50, 0, -1);
	GAME_STATE = 0;

	printf("%d collision cases, %d failures\n", cases, failed);
	return failed != 0;
}
'''
    with tempfile.TemporaryDirectory(prefix='tamer-step-out-') as work:
        src = Path(work) / 'test.c'
        src.write_text(code)
        exe = Path(work) / 'test'
        subprocess.run(['cc', '-std=gnu99', '-O2', '-Wno-deprecated-non-prototype', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', str(src), '-o', str(exe)], check=True)
        if subprocess.run([str(exe)]).returncode != 0:
            return 1
    print('PASS: a Tamer inside a Digimon steps out; walking into one is still blocked')
    return 0


if __name__ == '__main__':
    sys.exit(main())
