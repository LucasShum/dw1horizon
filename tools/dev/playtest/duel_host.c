/* Card duels on the host: rule tests and computer-against-computer games. Driven by duel_host.py. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dw/duel.h>

#define MAX_CARDS 512
#define MAX_DECKS 64

static DuelCard cards[MAX_CARDS];
static int cardCount;
static uint16_t decks[MAX_DECKS][DUEL_DECK_SIZE];
static int deckSkill[MAX_DECKS];
static int deckQuirk[MAX_DECKS];
static int deckCount;

typedef struct Totals {
	long games, turns, draws, limit, firstWins, evolutions, buttons[3], supports, blind, levelKo[4], deckOut;
	long longest;
} Totals;

static int play(const uint16_t *a, const uint16_t *b, int skillA, int skillB, int quirkA, int quirkB, uint32_t seed,
		Totals *t)
{
	Duel d;
	int first, guard = 0;

	duelInit(&d, cards, cardCount, a, b, seed);
	d.side[0].quirk = (uint8_t)quirkA;
	d.side[1].quirk = (uint8_t)quirkB;
	first = d.turn;
	while (d.phase != DUEL_PHASE_OVER) {
		int p;

		assert(++guard < 20000);
		switch (d.phase) {
		case DUEL_PHASE_PLACE:
		case DUEL_PHASE_EVOLVE: {
			int before = d.side[d.turn].evolved, who = d.turn;

			duelAiAct(&d, who, who ? skillB : skillA);
			if (d.phase != DUEL_PHASE_OVER && d.turn == who && d.side[who].evolved && !before)
				t->evolutions++;
			break;
		}
		case DUEL_PHASE_ATTACK:
			for (p = 0; p < 2; p++)
				duelAiAct(&d, p, p ? skillB : skillA);
			t->buttons[d.side[0].button]++;
			t->buttons[d.side[1].button]++;
			break;
		case DUEL_PHASE_SUPPORT:
			p = duelSupportTurn(&d);
			duelAiAct(&d, p, p ? skillB : skillA);
			if (d.side[p].support != DUEL_SUPPORT_NONE)
				t->supports++;
			if (d.side[p].support == DUEL_SUPPORT_DECK)
				t->blind++;
			break;
		case DUEL_PHASE_RESOLVE: {
			DuelExchange x;
			int level[2];

			for (p = 0; p < 2; p++)
				level[p] = duelCard(&d, d.side[p].active)->level;
			duelResolve(&d, &x);
			for (p = 0; p < 2; p++) {
				assert(x.hpAfter[p] >= 0 && x.hpAfter[p] <= DUEL_HP_MAX);
				if (x.hpAfter[p] == 0)
					t->levelKo[level[p]]++;
			}
			break;
		}
		default:
			assert(0);
		}
	}
	t->games++;
	t->turns += d.turns;
	if (d.turns > t->longest)
		t->longest = d.turns;
	if (d.turns >= DUEL_TURN_LIMIT)
		t->limit++;
	else if (d.winner < 2 && d.side[d.winner].kos < DUEL_KOS_TO_WIN)
		t->deckOut++;
	if (d.winner == 2)
		t->draws++;
	else if (d.winner == first)
		t->firstWins++;
	return d.winner;
}

/* ---- rule tests on a hand-made table ---- */

static DuelCard mk(int level, int colour, int hp, int c, int tr, int x, int cost, int plus, int cross, int sup, int arg)
{
	DuelCard k = { (uint8_t)level, (uint8_t)colour, (uint8_t)(hp / 10), { (uint8_t)(c / 10), (uint8_t)(tr / 10),
		       (uint8_t)(x / 10) }, (uint8_t)(cost / 10), (uint8_t)(plus / 10), (uint8_t)cross, (uint8_t)sup,
		       (uint8_t)arg, DUEL_CARD_REAL };
	return k;
}

/* A duel with chosen fighters, hands and whose turn it is, ready to pick attacks. */
static void stage(Duel *d, const DuelCard *table, int n, int turn, int a, int b)
{
	uint16_t deck[DUEL_DECK_SIZE];
	int i, p;

	for (i = 0; i < DUEL_DECK_SIZE; i++)
		deck[i] = 1;
	duelInit(d, table, n, deck, deck, 7);
	d->turn = (uint8_t)turn;
	d->phase = DUEL_PHASE_ATTACK;
	for (p = 0; p < 2; p++) {
		d->side[p].active = (uint16_t)(p ? b : a);
		d->side[p].weak = 0;
		d->side[p].hp = (int16_t)(table[p ? b : a].hp * 10);
		d->side[p].button = DUEL_NO_BUTTON;
		d->side[p].supportSet = 0;
		d->side[p].support = DUEL_SUPPORT_NONE;
		d->side[p].supportCard = DUEL_CARD_NONE;
		for (i = 0; i < DUEL_HAND_SIZE; i++)
			d->side[p].hand[i] = DUEL_CARD_NONE;
	}
}

static void fight(Duel *d, int b0, int s0, int b1, int s1, DuelExchange *x)
{
	int second = d->turn ^ 1;

	assert(duelSetAttack(d, 0, b0) && duelSetAttack(d, 1, b1));
	assert(duelSupportTurn(d) == second);
	assert(!duelSetSupport(d, d->turn, DUEL_SUPPORT_NONE)); /* the first striker waits */
	assert(duelSetSupport(d, second, second ? s1 : s0));
	assert(duelSetSupport(d, d->turn, d->turn ? s1 : s0));
	assert(duelResolve(d, x));
}

static void tests(void)
{
	DuelCard t[16];
	DuelExchange x;
	Duel d;
	uint16_t deck[DUEL_DECK_SIZE];
	int i;

	memset(t, 0, sizeof t);
	t[1] = mk(DUEL_ROOKIE, DUEL_FIRE, 600, 300, 200, 0, 0, 20, DUEL_X_COUNTER_CIRCLE, DUEL_S_POWER, 20);
	t[2] = mk(DUEL_CHAMPION, DUEL_FIRE, 1000, 500, 300, 200, 30, 10, DUEL_X_DRAIN, DUEL_S_ZERO_CIRCLE, 0);
	t[3] = mk(DUEL_ROOKIE, DUEL_ICE, 600, 300, 200, 100, 0, 20, DUEL_X_TRIPLE_FIRE, DUEL_S_SILENCE, 0);
	t[4] = mk(DUEL_ROOKIE, DUEL_DARK, 500, 300, 200, 150, 0, 20, DUEL_X_JAM, DUEL_S_HEAL, 30);
	t[5] = mk(DUEL_ROOKIE, DUEL_NATURE, 500, 300, 200, 150, 0, 20, DUEL_X_FIRST, DUEL_S_FIRST, 0);
	t[6] = mk(DUEL_ROOKIE, DUEL_FIRE, 400, 300, 200, 0, 0, 20, DUEL_X_CRASH, DUEL_S_WEAKEN, 20);
	t[7] = mk(DUEL_CHAMPION, DUEL_ICE, 1000, 500, 300, 200, 30, 10, DUEL_X_ZERO_CIRCLE, DUEL_S_UNDERDOG, 0);

	/* plain exchange: the turn's owner strikes first, both land */
	stage(&d, t, 8, 0, 1, 3);
	fight(&d, DUEL_CIRCLE, DUEL_SUPPORT_NONE, DUEL_TRIANGLE, DUEL_SUPPORT_NONE, &x);
	assert(x.strike[0].by == 0 && x.strike[0].power == 300 && x.strike[1].power == 200);
	assert(d.side[0].hp == 400 && d.side[1].hp == 300 && d.turn == 1);

	/* a counter sends the circle back and takes nothing */
	stage(&d, t, 8, 0, 1, 3);
	fight(&d, DUEL_CROSS, DUEL_SUPPORT_NONE, DUEL_CIRCLE, DUEL_SUPPORT_NONE, &x);
	assert(d.side[0].hp == 600 && d.side[1].hp == 300);
	/* the counter misses a triangle */
	stage(&d, t, 8, 0, 1, 3);
	fight(&d, DUEL_CROSS, DUEL_SUPPORT_NONE, DUEL_TRIANGLE, DUEL_SUPPORT_NONE, &x);
	assert(d.side[0].hp == 400 && d.side[1].hp == 600);

	/* support: +200, and the rival's "circle to 0" */
	stage(&d, t, 8, 0, 1, 3);
	d.side[0].hand[0] = 1;
	d.side[1].hand[2] = 2;
	fight(&d, DUEL_CIRCLE, 0, DUEL_CIRCLE, 2, &x);
	assert(x.strike[0].power == 0 && d.side[1].hp == 600 && d.side[0].hp == 300);
	assert(d.side[0].hand[0] == DUEL_CARD_NONE); /* spent; the rival has already drawn for its turn */
	stage(&d, t, 8, 0, 1, 3);
	d.side[0].hand[0] = 1;
	fight(&d, DUEL_TRIANGLE, 0, DUEL_TRIANGLE, DUEL_SUPPORT_NONE, &x);
	assert(x.strike[0].power == 400);

	/* triple against the colour; silence stops it */
	stage(&d, t, 8, 0, 1, 3);
	fight(&d, DUEL_TRIANGLE, DUEL_SUPPORT_NONE, DUEL_CROSS, DUEL_SUPPORT_NONE, &x);
	assert(d.side[0].hp == 300);
	stage(&d, t, 8, 0, 1, 3);
	d.side[0].hand[1] = 3;
	fight(&d, DUEL_TRIANGLE, 1, DUEL_CROSS, DUEL_SUPPORT_NONE, &x);
	assert(d.side[0].hp == 500);

	/* jam stops the heal; without it the heal lands before the blow */
	stage(&d, t, 8, 0, 4, 4);
	d.side[1].hp = 100;
	d.side[1].hand[0] = 4;
	fight(&d, DUEL_CROSS, DUEL_SUPPORT_NONE, DUEL_CIRCLE, 0, &x);
	assert(x.strike[0].ko && !x.strike[1].happened && d.side[0].kos == 1 && d.side[1].active == DUEL_CARD_NONE);
	stage(&d, t, 8, 0, 4, 4);
	d.side[1].hp = 100;
	d.side[1].hand[0] = 4;
	fight(&d, DUEL_CIRCLE, DUEL_SUPPORT_NONE, DUEL_CIRCLE, 0, &x);
	assert(d.side[1].hp == 100 && d.side[0].hp == 200);

	/* first attack: the second striker goes first and its knock-out cancels the answer */
	stage(&d, t, 8, 0, 1, 5);
	d.side[0].hp = 100;
	fight(&d, DUEL_CIRCLE, DUEL_SUPPORT_NONE, DUEL_CROSS, DUEL_SUPPORT_NONE, &x);
	assert(x.strike[0].by == 1 && x.strike[0].ko && d.side[1].hp == 500 && d.side[1].kos == 1);

	/* crash: its HP as damage, left with 10 */
	stage(&d, t, 8, 0, 6, 2);
	fight(&d, DUEL_CROSS, DUEL_SUPPORT_NONE, DUEL_TRIANGLE, DUEL_SUPPORT_NONE, &x);
	assert(d.side[1].hp == 600 && d.side[0].active == DUEL_CARD_NONE && d.side[1].kos == 1);

	/* drain heals; underdog doubles against a higher level; weaken */
	stage(&d, t, 8, 0, 2, 1);
	d.side[0].hp = 500;
	d.side[1].hand[0] = 7;
	fight(&d, DUEL_CROSS, DUEL_SUPPORT_NONE, DUEL_CIRCLE, 0, &x);
	assert(d.side[0].hp == 700 - 600 && d.side[1].hp == 400);
	stage(&d, t, 8, 0, 2, 1);
	d.side[1].hand[0] = 6;
	fight(&d, DUEL_CIRCLE, DUEL_SUPPORT_NONE, DUEL_CIRCLE, 0, &x);
	assert(d.side[1].hp == 300 && d.side[0].hp == 700);

	/* three knock-outs win */
	stage(&d, t, 8, 0, 2, 4);
	d.side[0].kos = 2;
	fight(&d, DUEL_CIRCLE, DUEL_SUPPORT_NONE, DUEL_CIRCLE, DUEL_SUPPORT_NONE, &x);
	assert(d.phase == DUEL_PHASE_OVER && d.winner == 0);

	/* placing, feeding and evolving */
	for (i = 0; i < DUEL_DECK_SIZE; i++)
		deck[i] = (uint16_t)(i % 2 ? 1 : 2);
	assert(duelDeckLegal(t, 8, deck) == 0);
	t[8] = t[5];
	for (i = 0; i < DUEL_DECK_SIZE; i++)
		deck[i] = (uint16_t)(1 + i % 8);
	assert(duelDeckLegal(t, 9, deck));
	deck[6] = 1;
	assert(duelDeckLegal(t, 9, deck) == 0); /* five copies of 1 */
	deck[6] = 9;
	assert(duelDeckLegal(t, 9, deck) == 0); /* not a card */
	deck[6] = 7;
	duelInit(&d, t, 9, deck, deck, 99);
	i = d.turn;
	assert(d.phase == DUEL_PHASE_PLACE && duelHandCount(&d, 0) == 4 && duelHandCount(&d, 1) == 4);
	assert(!duelPlace(&d, i ^ 1, 0) && !duelFeed(&d, i, 0));
	d.side[i].hand[0] = 2;
	d.side[i].hand[1] = 1;
	d.side[i].hand[2] = 2;
	d.side[i].hand[3] = 7;
	assert(duelPlace(&d, i, 0)); /* a Champion placed directly: half of everything */
	assert(d.side[i].hp == 500 && duelActiveAttack(&d, i, DUEL_CIRCLE) == 250);
	d.side[i].active = 1;
	d.side[i].weak = 0;
	d.side[i].hp = 600;
	assert(!duelCanEvolve(&d, i, 2));
	assert(duelFeed(&d, i, 1) && !duelFeed(&d, i, 3) && d.side[i].points == 2);
	d.side[i].points = 3;
	assert(!duelCanEvolve(&d, i, 3)); /* another colour */
	assert(duelEvolve(&d, i, 2) && d.side[i].hp == 1000 && d.side[i].points == 0 && !duelCanMulligan(&d, i));
	assert(duelToBattle(&d) && d.turn == (i ^ 1) && d.phase == DUEL_PHASE_PLACE); /* no rival yet: turn passes */
	assert(duelCanMulligan(&d, i ^ 1) && duelMulligan(&d, i ^ 1) && !duelMulligan(&d, i ^ 1));
	assert(d.side[i ^ 1].deckCount == DUEL_DECK_SIZE - 8);
	puts("rule tests passed");
}

int main(int argc, char **argv)
{
	FILE *f;
	int games, i, j, g, n;
	Totals all;

	if (argc < 2 || !strcmp(argv[1], "test")) {
		tests();
		return 0;
	}
	/* table decks.txt games [skillA skillB]: every deck against every other;
	   table decks.txt games vs DECK SKILL: that deck, played at that skill with no habits, against every other deck
	   played with its own skill and habits ("vs j wins played") */
	f = fopen(argv[1], "rb");
	assert(f);
	cardCount = (int)(fread(cards, 1, sizeof cards, f) / sizeof(DuelCard));
	fclose(f);
	f = fopen(argv[2], "r");
	assert(f);
	while (deckCount < MAX_DECKS && fscanf(f, "%d %d", &deckSkill[deckCount], &deckQuirk[deckCount]) == 2) {
		for (i = 0; i < DUEL_DECK_SIZE; i++) {
			assert(fscanf(f, "%d", &n) == 1);
			decks[deckCount][i] = (uint16_t)n;
		}
		assert(duelDeckLegal(cards, cardCount, decks[deckCount]));
		deckCount++;
	}
	fclose(f);
	games = atoi(argv[3]);
	memset(&all, 0, sizeof all);
	if (argc > 6 && !strcmp(argv[4], "vs")) {
		int me = atoi(argv[5]), skill = atoi(argv[6]);

		for (j = 0; j < deckCount; j++) {
			long w = 0;

			if (j == me)
				continue;
			for (g = 0; g < games; g++)
				if (play(decks[me], decks[j], skill, deckSkill[j], 0, deckQuirk[j],
					 (uint32_t)(1 + g + 1000 * (me * MAX_DECKS + j)), &all) == 0)
					w++;
			printf("vs %d %ld %d\n", j, w, games);
		}
		return 0;
	}
	for (i = 0; i < deckCount; i++) {
		long wins = 0, played = 0;

		for (j = 0; j < deckCount; j++) {
			long w = 0;

			if (i == j && argc <= 4)
				continue;
			for (g = 0; g < games; g++) {
				int skillA = argc > 4 ? atoi(argv[4]) : deckSkill[i];
				int skillB = argc > 5 ? atoi(argv[5]) : deckSkill[j];

				if (play(decks[i], decks[j], skillA, skillB, deckQuirk[i], deckQuirk[j],
					 (uint32_t)(1 + g + 1000 * (i * MAX_DECKS + j)), &all) == 0)
					w++;
			}
			wins += w;
			played += games;
			printf("pair %d %d %ld\n", i, j, w);
		}
		printf("deck %d %ld %ld\n", i, wins, played);
	}
	printf("games %ld turns %.1f longest %ld draws %ld limit %ld deckout %ld first %.3f evolutions %.2f\n", all.games,
	       (double)all.turns / all.games, all.longest, all.draws, all.limit, all.deckOut,
	       (double)all.firstWins / (all.games - all.draws), (double)all.evolutions / all.games);
	printf("buttons %ld %ld %ld supports/game %.1f blind/game %.2f ko-level %ld %ld %ld %ld\n", all.buttons[0],
	       all.buttons[1], all.buttons[2], (double)all.supports / all.games, (double)all.blind / all.games,
	       all.levelKo[0], all.levelKo[1], all.levelKo[2], all.levelKo[3]);
	return 0;
}
