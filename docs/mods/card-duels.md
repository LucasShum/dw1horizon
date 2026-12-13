# Card duels

A duel played with the collectible cards, in the manner of Digimon Digital Card Battle: each of the 304
cards is a Digimon with HP, three attacks and a support effect. Work in progress: the rules and the card
values exist and are tested on the host, and the duel screen plays a whole duel against the computer; the
deck editor and the opponents come next.

## Files

| What | Where |
| --- | --- |
| Rules and the computer's player (plain C, no console code) | `include/dw/duel.h`, `src/duel/duel_rules.c` (patch `Card-duels-the-rules-and-the-computer-s-player.patch`) |
| The duel screen (overlay `DUEL_REL.BIN`, Digimon routine 20 `card_duel`) | `src/duel/duel.c`, `include/dw/duel_game.h`, `text/duel/duel.yaml` (patch `Card-duels-the-duel-screen.patch`) |
| The table the screen reads from the disc (`CARD/DUELTAB.BIN`: card rows, then the decks) | `tools/card_duel.py encode`, written by the build's cards step |
| What each card is worth in a duel | `content/cards/duel.json` |
| Decks (starter, opponents) | `content/cards/duel-decks.json` |
| First values for new cards, checks, the game's table | `tools/card_duel.py generate`, `check`, `encode` |
| Rule tests and computer-against-computer games | `tools/dev/playtest/duel_host.py build/decomp-int` |

## Rules

- A deck has 30 cards, at most 4 copies of one. The hand holds 4. The first to knock out 3 Digimon wins.
- A turn:
  1. **Draw** up to 4 cards. Once a turn, before feeding or evolving, the whole hand may be thrown
     away for a new one.
  2. **Place** a Digimon when there is none fighting. A Rookie comes in whole; a Digimon placed above
     Rookie fights at half its HP and attacks for each level skipped (Champion half, Ultimate a quarter,
     Mega an eighth).
  3. **Evolve**: one hand card may be fed for its points (`plus`), and the fighter may evolve once into
     a hand card one level above it, of its colour, whose cost the points reach. The new Digimon comes
     with all its HP and the points go back to zero. Points survive a knock-out.
  4. **Battle**: both choose circle, triangle or cross in secret. Then the support cards: whoever
     strikes second chooses first, and whoever strikes first chooses seeing that card. A support is a
     hand card, the unseen top card of the deck, or nothing; it is spent. The turn's owner strikes
     first; a Digimon knocked out does not strike back.
- A player with no fighter and no card to place loses. After 80 turns the most knock-outs win, then
  the larger share of HP left.

### Cross effects

| Effect | What it does |
| --- | --- |
| `counter-circle`, `-triangle`, `-cross` | When the rival chose that button, its attack does nothing and comes back at it. Otherwise a plain cross |
| `zero-circle`, `-triangle`, `-cross` | When the rival chose that button, its attack does nothing |
| `first` | Strikes first whoever's turn it is |
| `drain` | Heals what it deals |
| `crash` | Deals its own HP and is left with 10 |
| `jam` | The rival's support card does nothing |
| `triple-<colour>` | Three times the damage against that colour |

### Support effects

`power` (+amount), `power-circle`, `power-triangle`, `power-cross` (+amount on that button), `weaken`
(the rival's attack −amount), `heal` (+amount HP, before the blows), `zero-circle`, `zero-triangle`,
`zero-cross` (the rival's attack on that button does nothing), `first`, `double-low` (×2 at half HP or
less), `hand` (+amount for each card left in the hand), `silence` (the rival's cross effect does
nothing), `double-vs` (×2 against a colour), `underdog` (×2 against a higher level), `points`
(+amount evolution points), `same-colour` (+amount when the card and the fighter share a colour).

Order inside an exchange: jam, silence, additions, multiplications, what the rival takes away, counters,
then the blows.

## Card values

- **Level**: the species' level; Fresh and In-Training cards are weak Rookies that give 30 points when
  fed and carry the best supports.
- **Colour** (fire, ice, nature, dark, rare): the species' first specialty (Fire → fire;
  Ice, Water → ice; Nature, Air, Earth → nature; Dark, Filth → dark; Mech, Light, Weapon → rare;
  Battle → its next specialty, or fire); where a colour would be short of cards at a level, cards whose other specialties allow it move over.
- **HP and attacks** come from the level's range, leaning to attack or to body with the species' wild
  offence and defence; a rarer card gets a little more.
- A row of `duel.json` is the source once written: tune a card there. `generate` only adds rows for
  new cards (`--all` rewrites everything, hand tuning included).

Rewards are cards, never bits or stats: a win gives one card rolled with the packs' rarity marks, the
rarest of one roll against an easy deck, two against a normal one and three against a hard one
(`duelPrize`). The table names it on the result line.

## The screen

- A script sets pstat 138 to the rival's deck (its place in `duel-decks.json`; 0 picks any; 255 opens the deck
  editor instead), calls routine `card_duel` and reads pstat 139: 1 won, 2 lost, 3 draw.
- The world's clock stands still while the table or the editor is up.
- Controls: left and right move through the hand, up goes to the choices above it (Battle!, New hand, Top of
  deck, No support), confirm plays the card: it enters, evolves the fighter when the points allow, or is fed
  for points. The attack is chosen with its own button (circle, triangle, cross).
- Card art comes from the album's picture of the card (`CARD/Cnnn.TIM`), shrunk to 75x90 for the fighters and
  37x45 for the hand into one 16-bit page of video memory at (576,256).
- The table, top to bottom: the two fighters' panels (the player's at the left with a blue edge, the rival's at
  the right with a red one; each has the name on a strip of the card's colour, lamps for its level, the card, the HP
  bar, the evolution points, three lamps for the knock-outs scored and the cards left in the deck), one line that
  says what just happened and then what the player is to do, the fighter's three attacks as plates (they glow while
  one is to be chosen; the chosen one stays lit), and the tray in the frame of the game's menus: the choices over
  the hand at the left, the six lines about the card under the cursor at the right. A white line goes around the
  card the six lines describe when it is not the cursor's.
- The editor: the title with the deck's thirty places as a gauge, the list in the menus' frame (a tab of the card's
  colour, the copies in the deck over the copies that may go in, and a lamp for each), the card's picture, its six
  lines, the deck's cards counted by colour as five bars, and what START and SELECT do at the foot.
- Drawing: everything but the texts and the menus' frame is one chain of packets (`duelBegin` ... `duelEnd`:
  flat tiles, shaded boxes, the card sprites) linked in the order it is painted, hung from one place of the ordering
  table; the first box is the table's cloth, which covers the map. The shaded boxes are dithered. Nothing else may
  take packets from the work area (`GsSortBoxFill`, `drawLine2P`, `renderString`, `renderUIBoxBorder`) while the
  chain is open: one packet would be linked twice and the console hangs on the drawing list.
- A text cell (`DuelCellDef`) may centre its text or push it to the right (`CELL_CENTRE`, `CELL_RIGHT` in its
  width); a text too wide for its cell is drawn tighter where the font can.
- The routine returns at once and the duel runs from the tick, so the script waits with `await entity(213);`
  right after `call_digimon_routine(20);`. Without it the script goes on under the table and its next box is lost.
- The talk box that was open when the routine ran is closed by the duel (`closeBox(0)`); closing it wipes rows
  of the text area, so the table waits a few frames before it writes its text, and again if a box shows up later.

## The player's deck

- Deck 0 of `duel-decks.json` is the starter deck. The editor ("My deck" at the dispenser) lists every card that
  may go in: the copies owned plus the starter deck's own, which the dispenser lends, four of one at most. Left and
  right change the copies, L1 and R1 turn the page, START keeps a deck of 30, SELECT leaves it as it was.
- A duel plays the saved deck while every card of it may still go in (cards sold since, NEW CARDS off), else the
  starter deck.
- The deck is 18 variables (pstat 144-161) holding one number: the inline save records had 2 bytes left and 30
  ids of 9 bits are 34. The cards in order of id, each plus its place in that order, are 30 different numbers
  below 335; the number is the place of that choice among all (the sum of C(number, place + 1), under 2^143).
  `duelDeckWrite` and `duelDeckRead` do the arithmetic in the overlay. A save keeps the 18 bytes after its version
  word (payload 0x4E9-0x4FA, zero in every save from before), so a save without a deck plays the starter deck
  and an older build ignores them. A new game plus keeps the deck.

## Where to play

The card dispenser at the item shop (`story/base/zones/libraries/s219/script.py`, section 51) offers
"Play a duel" with three levels; each picks one of five rival decks at random (1-5 easy, 6-10 normal,
11-15 hard), and "My deck".

The screen's words are `duel.DUEL_STR_*` rows of `text/<language>/names.json`.
