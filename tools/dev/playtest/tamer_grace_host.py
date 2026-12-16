#!/usr/bin/env python3
"""Compile the field's wall slide (collisionGrace) and check that it cannot push the Tamer into a Digimon's box.

Run: python3 tools/dev/playtest/tamer_grace_host.py build/decomp-dev

When the Tamer's step hits a wall, entityCheckCollision returns before it looks at the Digimon, and collisionGrace
tries the four straight headings and turns him at most 0x50 toward the first free one; the walk then takes that turned
heading. In the Green Gym, from (715,-2859) left of the wall above Koromon, DOWN+RIGHT (0xE00) turned him to 0xE50 and
the step ended at (745,-2899), inside Koromon's box (reproduced in the emulator on v0.0.12's executable). Checked here
with the game's own entityCheckCollision, collisionGrace and box tests, plus one step of root motion that honours the
axis locks (anim.c applyRootMomentum): the same case without the fix still enters the box, with it the step is
stopped; a slide with no Digimon near, the partner in the way and a step out of a box still move.
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def block(source, first, last):
    """from the definition that starts `first` up to (not including) the line that starts `last`; prototypes skipped"""
    start = source.index('\n' + first) + 1
    while source.index(';', start) < source.index('{', start):
        start = source.index('\n' + first, start) + 1
    return source[start:source.index('\n' + last, start) + 1]


HARNESS = r'''
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <math.h>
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
static int32_t STEP;
static int32_t isInvisible(Entity *e) { return e == NULL || e->isOnScreen == 0 || e->isOnMap == 0; }
/* TRAI00's wall above Koromon: blocked for x >= 800 and z >= -2900 (rows 77-78 from column 58). The real test looks
 * at the leading edge (side +-100, band +-50) by the step's signs; the stub does the same. */
static int32_t wallAt(int32_t x, int32_t z) { return x >= 800 && z >= -2900; }
static Entity *PROBED;
static int32_t checkMapCollision(Entity *e, int32_t dx, int32_t dz)
{
	int32_t x = e->posData->location.vx, z = e->posData->location.vz;
	(void)PROBED;
	if (dx > 0 && (wallAt(x + 100, z + 50) || wallAt(x + 100, z - 50))) return 1;
	if (dx < 0 && (wallAt(x - 100, z + 50) || wallAt(x - 100, z - 50))) return 1;
	if (dz > 0 && (wallAt(x - 50, z + 100) || wallAt(x + 50, z + 100))) return 1;
	if (dz < 0 && (wallAt(x - 50, z - 100) || wallAt(x + 50, z - 100))) return 1;
	return 0;
}
static int32_t entityCheckCombatArea(Entity *e, VECTOR *v, int32_t a, int32_t b) { (void)e; (void)v; (void)a; (void)b; return 0; }
static void heading(int16_t rot, int32_t step, int32_t *dx, int32_t *dz) /* 0 = -z, 0x400 = -x, 0x800 = +z */
{
	double a = rot * 2.0 * M_PI / 4096.0;
	*dx = (int32_t)lround(-step * sin(a));
	*dz = (int32_t)lround(-step * cos(a));
}
static void entityMoveForward(Entity *e) /* the probe: one step along the rotation from the anim's position */
{
	int32_t dx, dz;
	heading(e->posData->rotation.vy, STEP, &dx, &dz);
	e->posData->location.vx = (e->anim.locX >> 15) + dx;
	e->posData->location.vy = 0;
	e->posData->location.vz = (e->anim.locZ >> 15) + dz;
}
int32_t isRectInRect(RECT *rect, int32_t left, int32_t top, int32_t right, int32_t bottom);
int32_t entityIsInEntity(Entity *entityA, Entity *entityB);
'''

TESTS = r'''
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

static int inside(Entity *e)
{
	return abs(e->posData->location.vx - 919) <= 200 && abs(e->posData->location.vz + 3008) <= 200;
}

/* one field tick: checkMapInteraction's collision + grace, then applyRootMomentum's step with the stop bit and locks */
static void tick(int16_t rot)
{
	int16_t hit;
	int32_t dx, dz;
	uint8_t f;

	tamer.posData->rotation.vy = rot;
	tamer.anim.animFlag = 1;
	hit = entityCheckCollision(&partner, &tamer, 0, 0);
	if (hit >= 2 && hit < 10) {
		tamer.anim.animFlag |= 2;
	} else if (hit == 10) {
		collisionGrace(NULL, &tamer, 0, 0);
	}
	f = tamer.anim.animFlag;
	if (f & 2) {
		return;
	}
	heading(tamer.posData->rotation.vy, STEP, &dx, &dz);
	if ((f & 8) && dz < 0) dz = 0;
	if ((f & 0x10) && dx < 0) dx = 0;
	if ((f & 0x20) && dz > 0) dz = 0;
	if ((f & 0x40) && dx > 0) dx = 0;
	place(&tamer, tamer.posData->location.vx + dx, tamer.posData->location.vz + dz);
}

static void expect(const char *what, int ok)
{
	cases++;
	if (!ok) {
		failed++;
		printf("FAIL %s: Tamer at (%d,%d) rot 0x%x flag 0x%x\n", what, tamer.posData->location.vx,
		       tamer.posData->location.vz, tamer.posData->rotation.vy, tamer.anim.animFlag);
	}
}

int main(void)
{
	int32_t x, z, n, entered;
	int16_t d;

	tamer.type = 0;
	tamer.posData = &pos[0];
	partner.type = 1;
	partner.posData = &pos[1];
	npc.entity.type = 2; /* Koromon, radius 100 */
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

	/* the emulator case: DOWN+RIGHT against the wall corner left of Koromon */
	STEP = 50;
	place(&tamer, 715, -2859);
	tick(0xE00);
	expect(FIXED ? "Green Gym slide is stopped outside Koromon" : "Green Gym slide enters Koromon (no fix)",
	       FIXED ? !inside(&tamer) : inside(&tamer));
	if (!FIXED) {
		printf("%d cases, %d failures (without the fix)\n", cases, failed);
		return failed != 0;
	}

	/* every start near Koromon, every heading, walk/run/R1 run, five ticks: never enters the box */
	entered = 0;
	for (STEP = 20; STEP <= 70; STEP += (STEP == 20 ? 30 : 20)) {
		for (x = 919 - 400; x <= 919 + 400; x += 7) {
			for (z = -3008 - 400; z <= -3008 + 400; z += 7) {
				if (abs(x - 919) <= 200 && abs(z + 3008) <= 200) continue;
				if (wallAt(x, z)) continue;
				for (d = 0; d < 8; d++) {
					place(&tamer, x, z);
					for (n = 0; n < 5; n++) {
						tick((int16_t)(d * 0x200));
					}
					if (inside(&tamer)) {
						if (entered++ < 5) printf("entered from (%d,%d) heading 0x%x step %d\n", x, z, d * 0x200, STEP);
					}
				}
			}
		}
	}
	expect("no start enters Koromon", entered == 0);

	/* a slide along the wall with no Digimon near still moves */
	STEP = 50;
	place(&npc.entity, 3000, 3000);
	place(&tamer, 715, -2859);
	tick(0xE00);
	expect("slide with no Digimon moves", tamer.posData->location.vx != 715 || tamer.posData->location.vz != -2859);
	/* the partner in the way of the turned step does not stop it (skipped, as in a normal step) */
	place(&partner, 760, -2900);
	place(&tamer, 715, -2859);
	tick(0xE00);
	expect("partner does not stop the slide", tamer.posData->location.vx != 715 || tamer.posData->location.vz != -2859);
	place(&partner, 0, 0);
	place(&npc.entity, 919, -3008);
	/* already inside (an old save): a slide that takes him out still moves */
	place(&tamer, 745, -2899);
	tick(0x400 + 0x200); /* UP+LEFT into the wall: grace turns him left, away from Koromon */
	expect("inside, slide out still moves", tamer.posData->location.vx < 745);

	printf("%d cases, %d failures\n", cases, failed);
	return failed != 0;
}
'''


def build(source, fixed):
    if not fixed:  # the same code with the new check taken out: the bug must still show in this harness
        source = source.replace('(modGraceStepHitsDigimon(entity, flags) != 0)', '0')
    table = re.search(r'int16_t COLLISION_GRACE_ROTATION\[8\]\[4\] = \{.*?\n\};\n', source, re.S).group(0)
    check = block(source, 'static int32_t modTamerStepsOut(', 'void collisionGrace(')
    grace = block(source, 'void collisionGrace(', 'void tickTamerWaypoints(')
    boxes = block(source, 'int32_t entityCheckEntityCollision(', 'int32_t entityIsOffScreen(')
    return (HARNESS + '#define FIXED %d\nstatic ' % fixed + table + boxes + check + grace + TESTS)


def run(code, work, name):
    src = Path(work) / (name + '.c')
    src.write_text(code)
    exe = Path(work) / name
    subprocess.run(['cc', '-std=gnu99', '-O2', '-Wno-deprecated-non-prototype', '-fsanitize=undefined',
                    '-fno-sanitize-recover=all', str(src), '-o', str(exe), '-lm'], check=True)
    return subprocess.run([str(exe)]).returncode


def main():
    tree = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/decomp-dev')
    source = (tree / 'src/main/map.c').read_text()
    if 'modGraceStepHitsDigimon' not in source:
        print('FAIL: map.c has no modGraceStepHitsDigimon (the wall-slide patch is not applied)')
        return 1
    with tempfile.TemporaryDirectory(prefix='tamer-grace-') as work:
        if run(build(source, 0), work, 'before') != 0:
            print('FAIL: the harness no longer reproduces the slide into Koromon without the fix')
            return 1
        if run(build(source, 1), work, 'after') != 0:
            return 1
    print('PASS: a wall slide cannot put the Tamer inside a Digimon; slides elsewhere still move')
    return 0


if __name__ == '__main__':
    sys.exit(main())
