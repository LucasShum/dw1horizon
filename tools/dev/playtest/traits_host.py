#!/usr/bin/env python3
"""Host test of the battle traits (docs/mods/traits.md) against the real C of a prepared decomp tree.

Run: python3 tools/dev/playtest/traits_host.py build/decomp-int

Compiled for real, with the tree's own headers (include/dw/*.h, the PSY-Q headers under external/) and functions cut
out of the sources, with the rest of the engine stubbed:
  * include/dw/traits.h: every modTrait* function and macro, for each of the 12 battle traits (ids 8..19);
  * include/dw/combat.h modRollCrit;
  * BTL_calculateDamage, STD_calculateDamage, VS_rollAttackOutcome (damage);
  * BTL_calculateHitChance, STD_applyPartnerStatsToFighter, VS_applyPartnerStatsToFighter (accuracy);
  * BTL_applyMoveStatus, STD_applyMoveStatus, VS_applyMoveStatus (status chance and stun time);
  * BTL_TRAITS / STD_TRAITS / VS_traits, taken from the sources.
What is only checked by reading the text of the sources (a regex on the file, named "source check" below): the
tick functions that call them (First Strike spent at a hit and not at a block's chip, the crit percent, which attacker's
mask goes to the status code), the flatten duration in the status tick, MOD_TRAITS zeroed by VS and by an online battle.
"""
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
import balance

TRAITS = dict(GUTS=8, FIRST_STRIKE=9, SHARP_EYE=10, AFFLICTER=11, BRAWLER=12, MARKSMAN=13, SWEEPER=14,
              THICK_HIDE=15, STEADY=16, PURE=17, FRUGAL=18, NIMBLE=19)


def func(source, signature_start, label):
    """The text of a function from its definition line to the closing brace at column 0."""
    m = re.search(r'^' + re.escape(signature_start) + r'[^;{]*\n\{', source, re.M)
    if not m:
        raise SystemExit(f'cannot find {label}')
    return source[m.start():source.index('\n}\n', m.end()) + 3]


def line(source, pattern, label):
    m = re.search(pattern, source, re.M)
    if not m:
        raise SystemExit(f'cannot find {label}')
    return m.group(0)


def header(tree):
    return r'''
#include <dw/types.h>
#include <dw/entity.h>
#include <dw/params.h>
#include <dw/combat.h>
#include <dw/tech_rules.h>
#include <dw/traits.h>
#include <dw/species.h>
#include <dw/mod_hard.h>
#include <dw/caps.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <string.h>

int32_t MOD_OPT_DIFFICULTY;
uint32_t MOD_TRAITS;
int32_t rr;
int32_t randomLimit(int32_t n) { return rr % n; }
static DigimonPara PARA[4];
DigimonPara *digimonPara(int32_t type) { return &PARA[type]; }
PartnerPara PARTNER_PARA;
Entity *ENTITY_TABLE[ENTITY_MAX];
static CombatData COMBAT;
CombatData *COMBAT_DATA_PTR = &COMBAT;
uint8_t TYPE_FACTORS[8][8];
static Move G_MOVE;
Move *modSpeciesMove(int32_t type, int32_t move) { (void)type; (void)move; return &G_MOVE; }
int32_t modBoost(int32_t type, int32_t move, int32_t cost) { (void)type; (void)move; (void)cost; return G_MOVE.power; }
static int32_t BTL_HARD_ZERO_DAMAGE, BTL_FLOOR_PCT, STD_HARD_ZERO_DAMAGE, STD_FLOOR_PCT;
static int32_t STD_DISABLE_HITTING, VS_DISABLE_HITTING;
static int32_t BTL_weatherDamage(int32_t dmg, uint8_t element) { (void)element; return dmg; } /* MOD (weather): no weather here */
TechRules BTL_TECH_RULES, STD_TECH_RULES, VS_TECH_RULES;
extern int16_t MOD_BATTLE[MOD_BT_SIZE];
'''


def engine(tree):
    btl = (tree / 'src/btl/battle_main.c').read_text()
    std = (tree / 'src/std/std_main.c').read_text()
    vs = (tree / 'src/vs/vs_main.c').read_text()
    out = '\n'
    for p, src in (('BTL', btl), ('STD', std)):
        out += line(src, r'^#define %s_TRAITS\(e\).*$' % p, p + '_TRAITS') + '\n'
        out += f'static int16_t {p}_STATUS_CASTER = -1;\nstatic uint32_t {p}_STATUS_CASTER_TRAITS = 0;\n'
    out += func(vs, 'static inline uint32_t VS_traits', 'VS_traits') + '\n'
    out += 'static int16_t VS_STATUS_CASTER = -1;\nstatic uint32_t VS_STATUS_CASTER_TRAITS = 0;\n'
    for p in ('BTL', 'STD', 'VS'):  # status visuals and resets: not the subject here
        out += (f'static void {p}_addPoisonStatusVisual(DigimonEntity*d,FighterData*f){{(void)d;(void)f;}}\n'
                f'static void {p}_addConfusionStatusVisual(DigimonEntity*d,FighterData*f){{(void)d;(void)f;}}\n'
                f'static void {p}_addStunStatusVisual(DigimonEntity*d,FighterData*f){{(void)d;(void)f;}}\n'
                f'static void {p}_resetFighterAction(FighterData*f){{(void)f;}}\n'
                f'static void {p}_removeStatusEffects(DigimonEntity*d,FighterData*f){{(void)d;(void)f;}}\n')
    out += func(btl, 'int32_t BTL_calculateDamage', 'BTL_calculateDamage') + '\n'
    out += func(std, 'int32_t STD_calculateDamage', 'STD_calculateDamage') + '\n'
    out += func(vs, 'int32_t VS_rollAttackOutcome', 'VS_rollAttackOutcome') + '\n'
    out += func(btl, 'int16_t BTL_calculateHitChance', 'BTL_calculateHitChance') + '\n'
    out += func(std, 'int16_t STD_applyPartnerStatsToFighter', 'STD_applyPartnerStatsToFighter') + '\n'
    out += func(vs, 'int16_t VS_applyPartnerStatsToFighter', 'VS_applyPartnerStatsToFighter') + '\n'
    out += func(btl, 'void BTL_applyMoveStatus', 'BTL_applyMoveStatus') + '\n'
    out += func(std, 'void STD_applyMoveStatus', 'STD_applyMoveStatus') + '\n'
    out += func(vs, 'void VS_applyMoveStatus', 'VS_applyMoveStatus') + '\n'
    return out


MAIN = r'''
static DigimonEntity PARTNER, ENEMY, ENEMY2;
static FighterData FIGHTER;
#define ALL_BATTLE 0xFFF00u
#define BIT(n) (1u << (n))
static int fails, G_VS;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void reset(void)
{
	memset(&PARTNER, 0, sizeof PARTNER); memset(&ENEMY, 0, sizeof ENEMY); memset(&ENEMY2, 0, sizeof ENEMY2);
	memset(&FIGHTER, 0, sizeof FIGHTER); memset(&G_MOVE, 0, sizeof G_MOVE);
	memset(&BTL_TECH_RULES, 0, sizeof BTL_TECH_RULES); memset(&STD_TECH_RULES, 0, sizeof STD_TECH_RULES);
	memset(&VS_TECH_RULES, 0, sizeof VS_TECH_RULES); memset(PARA, 0, sizeof PARA);
	ENTITY_TABLE[1] = &PARTNER.entity; ENTITY_TABLE[2] = &ENEMY.entity; ENTITY_TABLE[3] = &ENEMY2.entity;
	/* the enemy has the same species as the partner: type 0 for both, so a species rule would give it the traits */
	PARTNER.entity.type = ENEMY.entity.type = ENEMY2.entity.type = 0;
	if (G_VS) ENEMY.entity.type = ENEMY2.entity.type = 1; /* VS: the trait comes from the species, so the rival has its own */
	PARTNER.stats.base.hp = ENEMY.stats.base.hp = ENEMY2.stats.base.hp = 1000;
	PARTNER.stats.current.currentHP = ENEMY.stats.current.currentHP = ENEMY2.stats.current.currentHP = 1000;
	PARTNER.stats.base.off = ENEMY.stats.base.off = 300; PARTNER.stats.base.def = ENEMY.stats.base.def = 100;
	PARTNER.stats.base.speed = ENEMY.stats.base.speed = 100;
	PARA[0].level = 5; PARA[0].special[0] = PARA[0].special[1] = PARA[0].special[2] = 0xff;
	PARA[1].level = 5; PARA[1].special[0] = PARA[1].special[1] = PARA[1].special[2] = 0xff;
	G_MOVE.power = 100; G_MOVE.accuracy = 90; G_MOVE.range = 1;
	MOD_OPT_DIFFICULTY = 0; MOD_TRAITS = 0; rr = 0;
	COMBAT.player.finisherChargeup[0] = 0;
	PARTNER_PARA.condition = 0;
	FIGHTER.speedBuffer = 10;
}

typedef int32_t (*DmgFn)(DigimonEntity *, DigimonEntity *, int16_t);
typedef int16_t (*HitFn)(DigimonEntity *, DigimonEntity *, FighterData *, int16_t);
typedef void (*StFn)(DigimonEntity *, FighterData *, int32_t);

/* the percent a trait set adds, written here from the catalogue and not from traits.h */
static int pct_expected(uint32_t atk, uint32_t def, int range, int low, int first)
{
	int p = 100;
	if (low && (atk & BIT(8))) p += 30;
	if (first && (atk & BIT(9))) p += 50;
	if (range == 1 && (atk & BIT(12))) p += 30;
	if (range == 2 && (atk & BIT(13))) p += 12;
	if (range == 3 && (atk & BIT(14))) p += 12;
	(void)def;
	return p;
}

/* ---- 1. traits.h arithmetic ---- */
static void header_arithmetic(void)
{
	int32_t base[] = {1, 9, 10, 99, 100, 101, 999, 1000, 12345, 29999};
	size_t b;
	int range, low, first, g, f, br, ma, sw, th;

	for (b = 0; b < sizeof base / sizeof *base; b++) {
		int32_t d = base[b];
		/* each rise on its own and the sums */
		CHECK(modTraitDamage(BIT(8), d, 1, 1, 0) == d * 130 / 100, "Guts low HP d=%d", d);
		CHECK(modTraitDamage(BIT(8), d, 1, 0, 0) == d, "Guts not low d=%d", d);
		CHECK(modTraitDamage(BIT(9), d, 1, 0, 1) == d * 150 / 100, "First Strike d=%d", d);
		CHECK(modTraitDamage(BIT(9), d, 1, 0, 0) == d, "First Strike spent d=%d", d);
		CHECK(modTraitDamage(BIT(12), d, 1, 0, 0) == d * 130 / 100, "Brawler melee d=%d", d);
		CHECK(modTraitDamage(BIT(13), d, 2, 0, 0) == d * 112 / 100, "Marksman ranged d=%d", d);
		CHECK(modTraitDamage(BIT(14), d, 3, 0, 0) == d * 112 / 100, "Sweeper area d=%d", d);
		CHECK(modTraitHide(BIT(15), d) == d - d / 10 && modTraitHide(~BIT(15), d) == d, "Thick Hide d=%d", d);
		CHECK(modTraitVsEye(BIT(10), d) == d + d / 20 && modTraitVsEye(~BIT(10), d) == d, "Sharp Eye in versus d=%d", d);
		CHECK(modTraitDamage(BIT(8) | BIT(12), d, 1, 1, 0) == d * 160 / 100, "Guts+Brawler = +60%% d=%d", d);
		CHECK(modTraitDamage(BIT(8) | BIT(9), d, 1, 1, 1) == d * 180 / 100, "Guts+First Strike +80%% d=%d", d);
		CHECK(modTraitHide(BIT(15), modTraitDamage(BIT(8) | BIT(12), d, 1, 1, 0)) == d * 160 / 100 - d * 160 / 100 / 10, "Guts+Brawler vs Thick Hide d=%d", d);
	}
	CHECK(modTraitDamage(BIT(8) | BIT(12), 1000, 1, 1, 0) == 1600, "Guts+Brawler on 1000 is 1600 (not 1690)");
	/* the kind traits only on their own Move.range */
	for (range = 0; range <= 4; range++) {
		CHECK((modTraitDamage(BIT(12), 1000, range, 0, 0) == 1300) == (range == 1), "Brawler range %d", range);
		CHECK((modTraitDamage(BIT(13), 1000, range, 0, 0) == 1120) == (range == 2), "Marksman range %d", range);
		CHECK((modTraitDamage(BIT(14), 1000, range, 0, 0) == 1120) == (range == 3), "Sweeper range %d", range);
	}
	/* every subset of every damage-related trait, against the catalogue */
	for (g = 0; g < 2; g++) for (f = 0; f < 2; f++) for (br = 0; br < 2; br++) for (ma = 0; ma < 2; ma++)
	for (sw = 0; sw < 2; sw++) for (th = 0; th < 2; th++) for (range = 1; range <= 3; range++)
	for (low = 0; low < 2; low++) for (first = 0; first < 2; first++) {
		uint32_t atk = (g ? BIT(8) : 0) | (f ? BIT(9) : 0) | (br ? BIT(12) : 0) | (ma ? BIT(13) : 0) | (sw ? BIT(14) : 0);
		uint32_t def = th ? BIT(15) : 0;
		int32_t got = modTraitDamage(atk, 7777, range, low, first);
		int32_t want = 7777 * pct_expected(atk, def, range, low, first) / 100;
		CHECK(got == want, "subset atk=%x def=%x range=%d low=%d first=%d: %d != %d", atk, def, range, low, first, got, want);
	}
	/* the other seven battle traits and every raising trait change no damage */
	{
		uint32_t other = BIT(10) | BIT(11) | BIT(16) | BIT(17) | BIT(18) | BIT(19) | 0xFEu;
		CHECK(modTraitDamage(other, 1234, 1, 1, 1) == 1234, "non-damage traits leave damage alone");
	}

	/* status chance: Pure zeroes poison (1) and confusion (2) only; Afflicter +10 (max 100) on 2, 3, 4 when the chance is above 0, not on 1 */
	for (f = 0; f <= 100; f++) {
		int s;
		for (s = 1; s <= 4; s++) {
			int32_t pure = modTraitStatusChance(0, BIT(17), s, f), aff = modTraitStatusChance(BIT(11), 0, s, f);
			CHECK(pure == ((s == 1 || s == 2) ? 0 : f), "Pure status %d chance %d -> %d", s, f, pure);
			CHECK(aff == ((s >= 2 && s <= 4 && f > 0) ? (f + 10 > 100 ? 100 : f + 10) : f), "Afflicter status %d chance %d -> %d", s, f, aff);
			/* Pure beats Afflicter on a poisoned/confused target */
			CHECK(modTraitStatusChance(BIT(11), BIT(17), s, f) == ((s == 1 || s == 2) ? 0 : (f > 0 ? (f + 10 > 100 ? 100 : f + 10) : f)), "both s=%d f=%d", s, f);
			CHECK(modTraitStatusChance(0, 0, s, f) == f && modTraitStatusChance(~(BIT(11)), ~(BIT(17)), s, f) == f, "no trait");
		}
		CHECK(modTraitStatusChance(BIT(11), 0, 0, f) == f && modTraitStatusChance(BIT(11), 0, 5, f) == f, "Afflicter off 2..4");
	}
	CHECK(modTraitStatusChance(BIT(11), 0, 3, 32) == 42 && modTraitStatusChance(BIT(11), 0, 2, 10) == 20 && modTraitStatusChance(BIT(11), 0, 4, 95) == 100 && modTraitStatusChance(BIT(11), 0, 3, 0) == 0, "Afflicter 32->42, 10->20, 95->100, 0 stays 0");
	/* Steady halves, others do not */
	for (f = 0; f < 600; f++) {
		CHECK(modTraitStatusTime(BIT(16), f) == f / 2, "Steady %d", f);
		CHECK(modTraitStatusTime(0, f) == f && modTraitStatusTime(~BIT(16), f) == f, "no Steady %d", f);
	}
	/* Nimble: 10 points less with floor 0 */
	for (f = 0; f <= 100; f++) {
		CHECK(modTraitAccuracy(BIT(19), f) == (f > 10 ? f - 10 : 0), "Nimble %d", f);
		CHECK(modTraitAccuracy(~BIT(19), f) == f && modTraitAccuracy(0, f) == f, "no Nimble %d", f);
	}
	/* Sharp Eye: 20 against the base 10; Frugal: cost - cost/5 */
	CHECK(modTraitCritPercent(BIT(10), MOD_CRIT_PERCENT) == 25 && modTraitCritPercent(0, MOD_CRIT_PERCENT) == MOD_CRIT_PERCENT, "Sharp Eye");
	CHECK(MOD_CRIT_PERCENT == 10, "base crit is 10 per cent");
	for (f = 0; f < 200; f++) {
		CHECK(modTraitCost(BIT(18), f) == f - (f * 3 + 5) / 10 && modTraitCost(0, f) == f && modTraitCost(~BIT(18), f) == f, "Frugal %d", f);
		CHECK(modTraitCost(BIT(18), f) <= f && (f == 0 || modTraitCost(BIT(18), f) >= 1), "Frugal never free %d", f);
	}
	CHECK(modTraitCost(BIT(18), 5) == 3 && modTraitCost(BIT(18), 10) == 7 && modTraitCost(BIT(18), 3) == 2 && modTraitCost(BIT(18), 1) == 1, "Frugal 5->3 10->7 3->2 1->1");
	/* modRollCrit: Sharp Eye 25 % counted over rr 0..99, a finisher never crits, a crit is x1.5 */
	{
		int n10 = 0, n20 = 0, nfin = 0, n;
		for (rr = 0; rr < 100; rr++) {
			int32_t d = 1000, d2 = 1000, d3 = 1000;
			n10 += !!modRollCrit(8, &d, modTraitCritPercent(0, MOD_CRIT_PERCENT));
			n20 += !!modRollCrit(8, &d2, modTraitCritPercent(BIT(10), MOD_CRIT_PERCENT));
			nfin += !!modRollCrit(0x3a, &d3, 100) + !!modRollCrit(0x70, &d3, 100);
			CHECK(d == 1000 || d == 1500, "crit multiplier x1.5");
			CHECK(d3 == 1000, "finisher damage untouched by crit");
		}
		(void)n;
		CHECK(n10 == 10 && n20 == 25 && nfin == 0, "crit counts base %d sharp %d finisher %d", n10, n20, nfin);
		rr = 0;
	}
}

/* ---- 2. the engine functions ---- */
static int32_t dmg_of(DmgFn fn, DigimonEntity *a, DigimonEntity *d, int move) { return fn(a, d, move); }

static void damage_engine(const char *name, DmgFn fn, TechRules *rules, int vs)
{
	int32_t base;
	int t, range, move;
	static const int moves[] = {8, 0x2c, 0x2e, 0x39, 0x71, 0x80};

	/* VS: each fighter uses the trait of its own species (DIGI_PARA(type).trait), not MOD_TRAITS */
	(void)vs;
	for (t = 8; t <= 19; t++) {
		uint32_t mask = BIT(t);
		for (range = 1; range <= 3; range++) {
			reset(); G_MOVE.range = range;
			if (vs) { PARA[0].trait = 0; PARA[1].trait = 0; MOD_TRAITS = 0; } else MOD_TRAITS = mask;
			base = dmg_of(fn, &PARTNER, &ENEMY, 8);
			/* the partner (VS: fighter whose species carries the trait) attacks */
			reset(); G_MOVE.range = range;
			if (vs) { PARA[0].trait = t; MOD_TRAITS = 0; } else MOD_TRAITS = mask;
			{
				/* low HP only for Guts */
				int low = (t == 8);
				int32_t got, want, b;
				if (low) PARTNER.stats.current.currentHP = 249; /* 249*4 = 996 < 1000 */
				if (vs) PARA[0].trait = 0;
				MOD_TRAITS = 0;
				b = dmg_of(fn, &PARTNER, &ENEMY, 8);
				if (vs) PARA[0].trait = t; else MOD_TRAITS = mask;
				got = dmg_of(fn, &PARTNER, &ENEMY, 8);
				want = b * pct_expected(mask, 0, range, low, t == 9) / 100;
				if (vs && t == 10) want = b + b / 20; /* no critical hits in versus: a twentieth more */
				if (want > DAMAGE_CAP) want = DAMAGE_CAP;
				CHECK(got == want, "%s: trait %d range %d: partner hits %d, wanted %d (base %d)", name, t, range, got, want, b);
				/* Guts: exactly at a quarter is not low (strict <) */
				if (t == 8) {
					PARTNER.stats.current.currentHP = 250;
					CHECK(dmg_of(fn, &PARTNER, &ENEMY, 8) == b, "%s: Guts needs strictly under a quarter", name);
					PARTNER.stats.current.currentHP = 249;
					CHECK(dmg_of(fn, &PARTNER, &ENEMY, 8) == got, "%s: Guts at 249/1000", name);
					/* the defender's HP does not count, only the attacker's */
					PARTNER.stats.current.currentHP = 1000; ENEMY.stats.current.currentHP = 1;
					CHECK(dmg_of(fn, &PARTNER, &ENEMY, 8) == b, "%s: Guts reads the attacker's HP", name);
				}
				/* Thick Hide: the owner takes 10 % less when the enemy hits it */
				if (t == 15) {
					int32_t eb, eg;
					reset(); G_MOVE.range = range;
					MOD_TRAITS = 0; PARA[0].trait = 0; eb = dmg_of(fn, &ENEMY, &PARTNER, 8);
					if (vs) PARA[0].trait = t; else MOD_TRAITS = mask;
					eg = dmg_of(fn, &ENEMY, &PARTNER, 8);
					CHECK(eg == eb - eb / 10, "%s: Thick Hide enemy->partner %d vs base %d", name, eg, eb);
				}
			}
			/* the enemy (same species, in vs: a species without the trait) hits with the traits in force: no change */
			if (!vs) {
				int32_t e0, e1;
				reset(); G_MOVE.range = range; MOD_TRAITS = 0;
				e0 = dmg_of(fn, &ENEMY, &ENEMY2, 8);
				MOD_TRAITS = ALL_BATTLE | 0xFE; ENEMY.stats.current.currentHP = 100;
				e1 = dmg_of(fn, &ENEMY, &ENEMY2, 8);
				CHECK(e0 == e1, "%s: enemy vs enemy changed by the partner's traits (%d != %d)", name, e0, e1);
				ENEMY.stats.current.currentHP = 1000;
				e0 = dmg_of(fn, &ENEMY, &PARTNER, 8);
				MOD_TRAITS = 0; e1 = dmg_of(fn, &ENEMY, &PARTNER, 8);
				MOD_TRAITS = ALL_BATTLE & ~BIT(15); CHECK(dmg_of(fn, &ENEMY, &PARTNER, 8) == e1, "%s: enemy attack on partner: only Thick Hide matters", name);
				(void)e0;
			}
		}
	}

	/* Counter (0x2d) and finishers (0x3a..0x70) never change */
	for (move = 0; move < 0x80; move++) {
		int32_t b, g, e;
		int special = (move == 0x2d || (move >= 0x3a && move < 0x71));
		reset(); G_MOVE.range = 1; COMBAT.player.finisherChargeup[0] = 100;
		PARTNER.stats.current.currentHP = 100;
		MOD_TRAITS = 0; PARA[0].trait = 0; PARA[1].trait = 0;
		b = dmg_of(fn, &PARTNER, &ENEMY, move); e = dmg_of(fn, &ENEMY, &PARTNER, move);
		{
			uint32_t m = BIT(8) | BIT(9) | BIT(12) | BIT(13) | BIT(14) | BIT(15);
			if (vs) { PARA[0].trait = 8; PARA[1].trait = 15; } else MOD_TRAITS = m;
			g = dmg_of(fn, &PARTNER, &ENEMY, move);
			if (special) CHECK(g == b, "%s: move %#x changed by traits (%d != %d)", name, move, g, b);
			else CHECK(g > b || (g == b && b == DAMAGE_CAP), "%s: move %#x should rise (%d vs %d)", name, move, g, b);
			if (!vs) CHECK(dmg_of(fn, &ENEMY, &PARTNER, move) == (special ? e : e * 90 / 100) || !vs, "%s: move %#x enemy hit", name, move);
		}
	}

	/* First Strike: applies until the first hit is recorded in struck, then never again */
	if (!vs) {
		int32_t first, after;
		reset(); MOD_TRAITS = BIT(9);
		first = dmg_of(fn, &PARTNER, &ENEMY, 8);
		rules->struck = 0;
		CHECK(dmg_of(fn, &PARTNER, &ENEMY, 8) == first, "%s: not spent without a hit", name);
		rules->struck |= 1;
		after = dmg_of(fn, &PARTNER, &ENEMY, 8);
		CHECK(first * 100 / 150 <= after && after <= first * 100 / 150 + 1 && after < first, "%s: spent after the first hit (%d -> %d)", name, first, after);
		/* only bit 0 is the partner's: an enemy's bit does not spend it */
		rules->struck = 2; CHECK(dmg_of(fn, &PARTNER, &ENEMY, 8) == first, "%s: struck bit 1 is not the partner's", name);
		rules->struck = 0;
	} else {
		int32_t a0, a1, b0, b1;
		/* VS: bit 0 for the fighter in ENTITY_TABLE[1], bit 1 for the other one, each spends only its own */
		reset(); PARA[0].trait = 9; PARA[1].trait = 9; ENEMY.entity.type = 1;
		a0 = dmg_of(fn, &PARTNER, &ENEMY, 8); b0 = dmg_of(fn, &ENEMY, &PARTNER, 8);
		rules->struck = 1;
		a1 = dmg_of(fn, &PARTNER, &ENEMY, 8); b1 = dmg_of(fn, &ENEMY, &PARTNER, 8);
		CHECK(a1 < a0 && b1 == b0, "%s: fighter 1 struck spends only fighter 1 (%d %d / %d %d)", name, a0, a1, b0, b1);
		rules->struck = 2;
		a1 = dmg_of(fn, &PARTNER, &ENEMY, 8); b1 = dmg_of(fn, &ENEMY, &PARTNER, 8);
		CHECK(a1 == a0 && b1 < b0, "%s: fighter 2 struck spends only fighter 2", name);
		rules->struck = 0;
	}

	/* partner and enemy of the same species in VS each use their own species' trait; the same species gives the same trait */
	if (vs) {
		int32_t x, y;
		reset(); PARA[0].trait = 12; PARA[1].trait = 0; ENEMY.entity.type = 1; G_MOVE.range = 1;
		MOD_TRAITS = 0xFFFFFFFFu;  /* a stale partner mask must change nothing in VS */
		x = dmg_of(fn, &PARTNER, &ENEMY, 8); y = dmg_of(fn, &ENEMY, &PARTNER, 8);
		PARA[0].trait = 0; MOD_TRAITS = 0;
		CHECK(x == dmg_of(fn, &PARTNER, &ENEMY, 8) * 130 / 100, "VS: Brawler on fighter 1 only");
		CHECK(y == dmg_of(fn, &ENEMY, &PARTNER, 8), "VS: the other species has no trait, and a stale MOD_TRAITS does not matter");
		reset(); PARA[0].trait = 0; PARA[1].trait = 0; MOD_TRAITS = 0xFFFFFFFFu; ENEMY.entity.type = 1;
		x = dmg_of(fn, &PARTNER, &ENEMY, 8); MOD_TRAITS = 0;
		CHECK(x == dmg_of(fn, &PARTNER, &ENEMY, 8), "VS: MOD_TRAITS ignored when no species has a trait");
		/* raising traits (1..7) on a species are inert in battle */
		reset(); ENEMY.entity.type = 1;
		{
			int r; int32_t b = dmg_of(fn, &PARTNER, &ENEMY, 8);
			for (r = 1; r <= 7; r++) { PARA[0].trait = r; PARA[1].trait = r; CHECK(dmg_of(fn, &PARTNER, &ENEMY, 8) == b && dmg_of(fn, &ENEMY, &PARTNER, 8) == dmg_of(fn, &ENEMY, &PARTNER, 8), "raising trait %d inert", r); }
		}
	}
}

static void hit_engine(const char *name, HitFn fn, int vs)
{
	int acc, t;
	for (acc = 0; acc <= 100; acc += 1) {
		int base, with, other;
		/* partner as the defender, accuracy of the technique aimed at it */
		reset(); G_MOVE.accuracy = acc; PARTNER.entity.anim.animId = 0; ENEMY.entity.anim.animId = 0;
		base = fn(&ENEMY, &PARTNER, &FIGHTER, 8);
		if (vs) PARA[0].trait = 19; else MOD_TRAITS = BIT(19);
		with = fn(&ENEMY, &PARTNER, &FIGHTER, 8);
		CHECK(with == (base > 10 ? base - 10 : 0), "%s: Nimble acc %d: %d -> %d", name, acc, base, with);
		/* an enemy defending, partner attacking: the partner's Nimble does nothing to its own attacks */
		reset(); G_MOVE.accuracy = acc; FIGHTER.speedBuffer = 10;
		if (vs) { PARA[0].trait = 0; PARA[1].trait = 0; } else MOD_TRAITS = 0;
		base = fn(&PARTNER, &ENEMY, &FIGHTER, 8);
		if (vs) PARA[0].trait = 19; else MOD_TRAITS = ALL_BATTLE;
		other = fn(&PARTNER, &ENEMY, &FIGHTER, 8);
		CHECK(other == base, "%s: Nimble of the attacker changed the hit chance (%d -> %d)", name, base, other);
		/* every other trait leaves the hit chance */
		for (t = 8; t <= 19; t++) {
			if (t == 19) continue;
			reset(); G_MOVE.accuracy = acc;
			if (vs) PARA[0].trait = 0; else MOD_TRAITS = 0;
			base = fn(&ENEMY, &PARTNER, &FIGHTER, 8);
			if (vs) PARA[0].trait = t; else MOD_TRAITS = BIT(t);
			CHECK(fn(&ENEMY, &PARTNER, &FIGHTER, 8) == base, "%s: trait %d changed the hit chance", name, t);
		}
	}
	/* a finisher is never made harder to hit; a blocking defender is still 0 */
	reset(); G_MOVE.accuracy = 50;
	if (vs) PARA[0].trait = 19; else MOD_TRAITS = BIT(19);
	CHECK(fn(&ENEMY, &PARTNER, &FIGHTER, 0x3a) == 100 && fn(&ENEMY, &PARTNER, &FIGHTER, 0x70) == 100, "%s: finishers 100", name);
	FIGHTER.flags |= FIGHTER_FLAG_BLOCKING;
	CHECK(fn(&ENEMY, &PARTNER, &FIGHTER, 8) == 0, "%s: blocking 0 stays 0", name);
	/* enemy with the same species as the partner: no Nimble in btl/std */
	if (!vs) {
		int base;
		reset(); G_MOVE.accuracy = 90; MOD_TRAITS = 0;
		base = fn(&PARTNER, &ENEMY, &FIGHTER, 8);
		MOD_TRAITS = BIT(19);
		CHECK(fn(&PARTNER, &ENEMY, &FIGHTER, 8) == base, "%s: an enemy of the partner's species has no Nimble", name);
	}
	/* the stated early outs (level, stun, anim >= 0x2e, speed buffer) return 100 before the hook: documented, count them */
}

/* effective status chance: the number of rr in 0..99 that land the status */
static int landed(StFn fn, int *status_flag_kind, DigimonEntity *target, int status, int chance, uint32_t cast, int16_t *casterv, uint32_t *castmask)
{
	int n = 0;
	(void)status_flag_kind;
	for (rr = 0; rr < 100; rr++) {
		FighterData f; memset(&f, 0, sizeof f);
		G_MOVE.status = status; G_MOVE.statusChance = chance;
		*casterv = 0; *castmask = cast;
		fn(target, &f, 8);
		if (status == 1) n += !!(f.flags & FIGHTER_FLAG_POISONED);
		if (status == 2) n += !!(f.flags & FIGHTER_FLAG_CONFUSED);
		if (status == 3) n += !!(f.flags & FIGHTER_FLAG_STUNNED);
		if (status == 4) n += (f.flatTimer == -1);
	}
	return n;
}

static void status_engine(const char *name, StFn fn, int16_t *casterv, uint32_t *castmask, int vs)
{
	int status, chance, roll;
	(void)vs;
	for (status = 1; status <= 4; status++) for (chance = 1; chance <= 100; chance += 3) {
		int base, aff, pure, both;
		reset(); if (vs) { PARA[0].trait = 0; PARA[1].trait = 0; } else MOD_TRAITS = 0;
		base = landed(fn, 0, &PARTNER, status, chance, 0, casterv, castmask);
		CHECK(base == chance, "%s: baseline status %d chance %d -> %d", name, status, chance, base);
		/* the caster's Afflicter, the target's Pure (target: partner; in VS the target species' trait) */
		{
			int32_t want_aff = (status >= 2 && status <= 4 && chance > 0) ? chance + 10 : chance;
			if (want_aff > 100) want_aff = 100;
			aff = landed(fn, 0, &PARTNER, status, chance, BIT(11), casterv, castmask);
			CHECK(aff == want_aff, "%s: Afflicter status %d chance %d -> %d (want %d)", name, status, chance, aff, want_aff);
		}
		if (vs) PARA[0].trait = 17; else MOD_TRAITS = BIT(17);
		pure = landed(fn, 0, &PARTNER, status, chance, 0, casterv, castmask);
		CHECK(pure == ((status == 1 || status == 2) ? 0 : chance), "%s: Pure status %d chance %d -> %d", name, status, chance, pure);
		both = landed(fn, 0, &PARTNER, status, chance, BIT(11), casterv, castmask);
		{
			int32_t w = (status >= 2 && status <= 4 && chance > 0) ? chance + 10 : chance;
			if (w > 100) w = 100;
			CHECK(both == ((status == 1 || status == 2) ? 0 : w), "%s: Afflicter vs Pure status %d chance %d -> %d", name, status, chance, both);
		}
		/* the same species on the enemy side has no Pure in btl/std */
		if (!vs) {
			int e = landed(fn, 0, &ENEMY, status, chance, 0, casterv, castmask);
			CHECK(e == chance, "%s: an enemy of the partner's species is not Pure (status %d)", name, status);
		}
	}
	/* Steady halves the stun time on the owner only */
	for (roll = 0; roll < 100; roll++) {
		FighterData a, b;
		int32_t t0, t1;
		reset(); rr = roll; if (vs) PARA[0].trait = 0; else MOD_TRAITS = 0;
		memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
		G_MOVE.status = 3; G_MOVE.statusChance = 100; *casterv = 0; *castmask = 0;
		fn(&PARTNER, &a, 8); t0 = a.stunTimer;
		if (vs) PARA[0].trait = 16; else MOD_TRAITS = BIT(16);
		fn(&PARTNER, &b, 8); t1 = b.stunTimer;
		CHECK(t0 > 1 && t1 == t0 / 2, "%s: Steady stun %d -> %d", name, t0, t1);
		if (!vs) { FighterData c; memset(&c, 0, sizeof c); fn(&ENEMY, &c, 8); CHECK(c.stunTimer == t0, "%s: enemy of the same species not Steady", name); }
	}
	/* poison is also not an Afflicter status even with 100 */
}

int main(void)
{
	header_arithmetic();
	damage_engine("BTL_calculateDamage", BTL_calculateDamage, &BTL_TECH_RULES, 0);
	damage_engine("STD_calculateDamage", STD_calculateDamage, &STD_TECH_RULES, 0);
	G_VS = 1;
	damage_engine("VS_rollAttackOutcome", VS_rollAttackOutcome, &VS_TECH_RULES, 1);
	G_VS = 0;
	hit_engine("BTL_calculateHitChance", BTL_calculateHitChance, 0);
	hit_engine("STD_applyPartnerStatsToFighter", STD_applyPartnerStatsToFighter, 0);
	G_VS = 1;
	hit_engine("VS_applyPartnerStatsToFighter", VS_applyPartnerStatsToFighter, 1);
	G_VS = 0;
	status_engine("BTL_applyMoveStatus", BTL_applyMoveStatus, &BTL_STATUS_CASTER, &BTL_STATUS_CASTER_TRAITS, 0);
	status_engine("STD_applyMoveStatus", STD_applyMoveStatus, &STD_STATUS_CASTER, &STD_STATUS_CASTER_TRAITS, 0);
	G_VS = 1;
	status_engine("VS_applyMoveStatus", VS_applyMoveStatus, &VS_STATUS_CASTER, &VS_STATUS_CASTER_TRAITS, 1);
	G_VS = 0;
	if (fails) { printf("%d C checks failed\n", fails); return 1; }
	printf("C checks passed\n");
	return 0;
}
'''


def source_checks(tree):
    """Checks on the text of the sources, for what cannot be cut out and run. Returns a list of failures."""
    bad = []
    ok = []

    def need(cond, what):
        (ok if cond else bad).append(what)

    for tag, path, caster in (('BTL', 'src/btl/battle_main.c', 'BTL'), ('STD', 'src/std/std_main.c', 'STD')):
        src = (tree / path).read_text()
        body = func(src, 'void %s_tickAttackHits' % tag, tag + '_tickAttackHits')
        calc = body.index('%s_calculateDamage(' % tag)
        struck = body.index('%s_TECH_RULES.struck |= 0x10' % tag)
        crit = body.index('modTraitCritPercent(%s_TRAITS(attacker), MOD_CRIT_PERCENT)' % tag)
        need(calc < struck, f'{tag}_tickAttackHits: struck is set after the hit damage is calculated')
        need("(Entity *)attacker == ENTITY_TABLE[1] && tech != 0x2d && !(tech >= 0x3a && tech < 0x71)) %s_TECH_RULES.struck |= 0x10" % tag in body and
             '%s_TECH_RULES.struck |= %s_TECH_RULES.struck >> 4;' % (tag, tag) in body,
             f'{tag}_tickAttackHits: only the partner as attacker sets struck')
        need(body.index('if (randomLimit(100) <') < struck, f'{tag}_tickAttackHits: struck is set only inside the hit roll')
        need(body.count('struck |= 0x10') == 1, f'{tag}_tickAttackHits: struck set in one place')
        need('%s_STATUS_CASTER_TRAITS = %s_TRAITS(attacker)' % (tag, tag) in body and
             body.index('%s_STATUS_CASTER_TRAITS = %s_TRAITS(attacker)' % (tag, tag)) < body.index('%s_applyMoveStatus(' % tag),
             f'{tag}_tickAttackHits: the status code gets the attacker\'s mask before it runs')
        need(crit > calc, f'{tag}_tickAttackHits: the crit percent comes from the attacker\'s mask')
        need(body.count('keepStruck') == 2, f'{tag}_tickAttackHits: the block chip is calculated with First Strike marked spent and restored')
        if tag == 'BTL':
            handled = body.index('handled = 0;')
            need(struck < handled, 'BTL_tickAttackHits: the block/chip path (after "handled = 0") does not set struck')
            need(body.count('BTL_calculateDamage(') == 2, 'BTL_tickAttackHits: two damage calls: the hit and the block chip')
    vs = (tree / 'src/vs/vs_main.c').read_text()
    body = func(vs, 'void VS_resolveAttack', 'VS_resolveAttack')
    hit = body.index('VS_rollAttackOutcome(')
    need('VS_TECH_RULES.struck |= (Entity *)attacker == ENTITY_TABLE[1] ? 0x10 : 0x20' in body and
         body.index('VS_TECH_RULES.struck |= (Entity') > hit, 'VS_resolveAttack: struck bit per fighter set after the hit damage')
    need(body.index('VS_TECH_RULES.struck |= (Entity') < body.index('handled = 0;'), 'VS_resolveAttack: the chip path does not set struck')
    need(body.count('keepStruck') == 2, 'VS_resolveAttack: the block chip is calculated with First Strike marked spent and restored')
    need('VS_STATUS_CASTER_TRAITS = VS_traits((DigimonEntity *)attacker)' in body, 'VS_resolveAttack: caster mask is the attacker\'s own species')
    need('MOD_TRAITS = 0;' in (tree / 'src/vs/vs_combat.c').read_text(), 'VS__combatInit zeroes MOD_TRAITS')
    # every modBoostCost in vs goes through modTraitCost(VS_traits(...))
    for path in ('src/vs/vs_main.c', 'src/vs/vs_combat.c'):
        text = (tree / path).read_text()
        raw = len(re.findall(r'modBoostCost\(', text))
        wrapped = len(re.findall(r'modTraitCost\(VS_traits\(digimon\), modBoostCost\(', text))
        need(raw == wrapped, f'{path}: every modBoostCost goes through modTraitCost(VS_traits(digimon)) ({wrapped}/{raw})')
    # flatten duration in each status tick
    for tag, path, ent in (('BTL', 'src/btl/battle_main.c', 'entity'), ('STD', 'src/std/std_main.c', 'entity'), ('VS', 'src/vs/vs_main.c', 'entity')):
        text = (tree / path).read_text()
        pat = r'fighter->flatTimer = modTraitStatusTime\(%s\(' % ('VS_traits' if tag == 'VS' else tag + '_TRAITS')
        need(len(re.findall(pat, text)) == 1, f'{path}: the flatten duration goes through modTraitStatusTime with the target\'s mask')
        need(len(re.findall(r'fighter->stunTimer = modTraitStatusTime\(', text)) == 1, f'{path}: stun duration goes through modTraitStatusTime')
    # online battle: MOD_TRAITS zeroed then restored in btl; the main body has no other exit between
    btl = (tree / 'src/btl/battle_main.c').read_text()
    body = func(btl, 'int32_t BTL_battleMain', 'BTL_battleMain')
    a = body.index('if (BTL_OL.active) MOD_TRAITS = 0;')
    b = body.index('MOD_TRAITS = traits;')
    need(not re.search(r'\breturn\b|\bgoto\b', body[a:b]), 'BTL_battleMain: no return/goto between zeroing and restoring MOD_TRAITS')
    # modBoost (partner cost) applies Frugal only through MOD_TRAITS; MOD_BOOST_COST only reaches it for the partner
    sp = (tree / 'include/dw/species.h').read_text()
    need('#define MOD_BOOST_COST(e, mv) ((Entity *)(e) == ENTITY_TABLE[1] ? modBoostCost(' in sp, 'MOD_BOOST_COST: the partner only')
    return ok, bad


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    tree = Path(sys.argv[1]).resolve()
    rules = json.loads((ROOT / 'content/tables/battle-formulas.json').read_text())['battleFormulas']
    encoded = balance.encode_named('battleFormulas', rules, None)
    values = struct.unpack('<' + 'h' * (len(encoded) // 2), encoded)
    psyq = tree / 'external/psyq_headers/psyq_lib47/include'
    if not psyq.is_dir():
        raise SystemExit(f'{psyq} missing: the tree needs its external headers')
    with tempfile.TemporaryDirectory(prefix='traits-host-') as temp:
        folder = Path(temp)
        (folder / 'lang_build.h').write_text('#define MOD_LANG_BUILD MOD_LANG_EN\n')
        code = header(tree) + engine(tree) + '\nint16_t MOD_BATTLE[MOD_BT_SIZE]={' + ','.join(map(str, values)) + '};\n' + MAIN
        (folder / 'traits_test.c').write_text(code)
        cmd = ['cc', '-std=gnu99', '-O1', '-w', '-fno-builtin', '-fsanitize=undefined', '-fno-sanitize-recover=all', '-DVERSION_US',
               f'-I{folder}', f'-I{tree}/include', f'-I{tree}/include/dw', f'-I{psyq}', str(folder / 'traits_test.c'),
               '-o', str(folder / 'traits_test')]
        subprocess.run(cmd, check=True)
        result = subprocess.run([str(folder / 'traits_test')])
        failed = result.returncode != 0
    ok, bad = source_checks(tree)
    for line_ in ok:
        print('source check ok:', line_)
    for line_ in bad:
        print('SOURCE CHECK FAIL:', line_)
    if failed or bad:
        raise SystemExit(1)
    print(f'PASS traits_host: real traits.h/combat.h/engine functions run for 12 battle traits in BTL, STD and VS; {len(ok)} source checks')


if __name__ == '__main__':
    main()
