#!/usr/bin/env python3
"""Compile WALK AS ROOKIE's choice of form (model.c walkRookieOf) and check it follows the partner's own line.

Run: python3 tools/dev/playtest/walk_rookie_line_host.py build/decomp-int

A partner past Rookie walks the field as the newest Rookie of its own line (MOD_PARTNER_LINE, the forms the egg went
through, newest first, entry 0 the partner itself); only when the line holds no Rookie (an old save without the record,
a line that does not end at the partner) does it walk as the static table's Rookie (tools/walk_rookie.py, NEW DIGIMON
on). A report: a SaberLeomon raised from Gabumon walked as Patamon, the table's first parent. The punishment forms keep
their own model and a Rookie walks as itself. Compiled with the tree's own walk code, line struct and generated table;
the species data (level, bones) comes from content/species, the model checks are stubbed to fit.
"""
from pathlib import Path
import glob
import json
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LEVELS = {'fresh': 1, 'in-training': 2, 'rookie': 3, 'champion': 4, 'ultimate': 5, 'mega': 6}


def block(source, first, last):
    """from the definition that starts `first` up to (not including) the line that starts `last`"""
    start = source.index('\n' + first) + 1
    return source[start:source.index('\n' + last, start) + 1]


def main():
    tree = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/decomp-int')
    model = (tree / 'src/main/model.c').read_text()
    if 'walkLineRookie' not in model:
        print('FAIL: model.c has no walkLineRookie (the line patch is not applied)')
        return 1
    qol = (tree / 'include/dw/mod_qol.h').read_text()
    line_types = qol[qol.index('#define MOD_LINE_MAX'):qol.index('#define MOD_LINE_ENTRY_BYTES')]
    own = re.search(r'^static const uint8_t WALK_OWN\[\] = .*$', model, re.M).group(0)
    walk = block(model, 'static int32_t walkOwn(', '/* the partner stays where it stood')
    sig = block(model, 'static int32_t walkLineSig(', '/* async: the field runs')
    table = (tree / 'src/main/walk_rookie.inc').read_text()
    para = {}
    for path in glob.glob(str(ROOT / 'content/species/*.json')):
        d = json.load(open(path))
        para[d['id']] = LEVELS.get(d.get('level'), 0)
    n = max(para) + 1
    levels = ', '.join(str(para.get(i, 0)) for i in range(n))
    valid = ', '.join('1' if i in para else '0' for i in range(n))
    code = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define LEVEL_ROOKIE 3
#define NUM_EVOLVING_DIGIMON 63
#define NSPECIES %d
static const uint8_t LEVEL[NSPECIES] = { %s };
static const uint8_t VALID[NSPECIES] = { %s };
typedef struct { uint8_t level; uint8_t boneCount; } DigimonPara;
static DigimonPara PARA;
static DigimonPara *digimonPara(int32_t t) { PARA.level = (t >= 0 && t < NSPECIES) ? LEVEL[t] : 0; PARA.boneCount = t == 999 ? 40 : 20; return &PARA; }
#define DIGI_PARA(t) (*digimonPara(t))
static int32_t isValidDigimonType(int32_t t) { return t > 0 && t < NSPECIES && VALID[t]; }
static int32_t FIT_REFUSED;
static int32_t isPartnerModelFit(int32_t t) { return t != FIT_REFUSED; }
static struct { int16_t from[5]; } EVOLUTION_PATHS[NUM_EVOLVING_DIGIMON]; /* NEW DIGIMON off: the original rows, here none */
static int32_t MOD_OPT_WALK_ROOKIE = 1, MOD_OPT_NEW_DIGIMON = 1;
%s
static ModPartnerLine MOD_PARTNER_LINE;
%s
%s
%s
%s
static int failed, cases;

static void line(int32_t n, int32_t a, int32_t b, int32_t c, int32_t d, int32_t e)
{
	int32_t v[5] = { a, b, c, d, e };
	int32_t i;

	memset(&MOD_PARTNER_LINE, 0, sizeof(MOD_PARTNER_LINE));
	MOD_PARTNER_LINE.count = n;
	for (i = 0; i < 5; i++) {
		MOD_PARTNER_LINE.entry[i].species = v[i];
	}
}

static void expect(const char *what, int32_t type, int32_t want)
{
	int32_t got = walkRookieOf(type);

	cases++;
	if (got != want) {
		failed++;
		printf("FAIL %%s: species %%d walks as %%d, expected %%d\n", what, type, got, want);
	}
}

int main(void)
{
	int32_t a, b;

	/* the report: SaberLeomon 258 raised Gabumon 17 > Garurumon 22 > WereGarurumon 62; the table says Patamon 31 */
	line(4, 258, 62, 22, 17, 0);
	expect("SaberLeomon whose line went through Gabumon", 258, 17);
	a = walkLineSig();
	line(4, 258, 62, 20, 31, 0);
	expect("SaberLeomon whose line had Patamon", 258, 31);
	b = walkLineSig();
	cases++;
	if (a == b) {
		failed++;
		printf("FAIL: two lines of one species give the same key (the cached answer would stay)\n");
	}
	line(5, 258, 62, 22, 17, 2);
	expect("a whole line from In-training, Rookie still held", 258, 17);
	line(4, 191, 62, 22, 17, 0);
	expect("MetalGarurumon through Gabumon", 191, 17);
	line(3, 62, 22, 17, 0, 0);
	expect("WereGarurumon through Gabumon", 62, 17);
	line(5, 258, 62, 22, 17, 31);
	expect("two Rookies in the line (a Rookie remodel): the newest", 258, 17);
	/* the static table when the line holds no Rookie */
	line(0, 0, 0, 0, 0, 0);
	expect("old save, no line: the table", 258, 31);
	line(2, 62, 22, 17, 0, 0);
	expect("a line that does not end at the partner: the table", 258, 31);
	line(5, 258, 258, 62, 62, 22);
	expect("a line with no Rookie left in it: the table", 258, 31);
	line(4, 258, 62, 22, 17, 0);
	FIT_REFUSED = 17;
	expect("the line's Rookie does not fit: the table", 258, 31);
	FIT_REFUSED = 0;
	/* the exceptions and the forms that walk as themselves */
	line(2, 17, 31, 0, 0, 0);
	expect("a Rookie walks as itself, even with an older Rookie in its line", 17, 0);
	line(3, 14, 11, 17, 0, 0);
	expect("Monzaemon keeps its own model", 14, 0);
	line(2, 11, 17, 0, 0, 0);
	expect("Numemon keeps its own model", 11, 0);
	MOD_OPT_WALK_ROOKIE = 0;
	line(4, 258, 62, 22, 17, 0);
	expect("option off", 258, 0);
	MOD_OPT_WALK_ROOKIE = 1;
	/* NEW DIGIMON off: the line too, the original rows only when it has no Rookie */
	MOD_OPT_NEW_DIGIMON = 0;
	line(2, 22, 17, 0, 0, 0);
	expect("NEW DIGIMON off: Garurumon through Gabumon", 22, 17);
	line(0, 0, 0, 0, 0, 0);
	expect("NEW DIGIMON off, no line: the original rows (none here)", 22, 0);
	MOD_OPT_NEW_DIGIMON = 1;

	printf("%%d walk-form cases, %%d failures\n", cases, failed);
	return failed != 0;
}
''' % (n, levels, valid, line_types, table, own, walk, sig)
    with tempfile.TemporaryDirectory(prefix='walk-rookie-line-') as work:
        src = Path(work) / 'test.c'
        src.write_text(code)
        exe = Path(work) / 'test'
        subprocess.run(['cc', '-std=gnu99', '-O2', '-Wno-unused-function', '-fsanitize=undefined',
                        '-fno-sanitize-recover=all', str(src), '-o', str(exe)], check=True)
        if subprocess.run([str(exe)]).returncode != 0:
            return 1
    print('PASS: WALK AS ROOKIE walks as the Rookie of the partner\'s own line, the table only without one')
    return 0


if __name__ == '__main__':
    sys.exit(main())
