# Card duels

A duel played with the collectible cards, in the manner of Digimon Digital Card Battle: each of the 304
cards is a Digimon with HP, three attacks and a support effect. Work in progress: the rules and the card
values exist and are tested on the host, and the duel screen plays a whole duel against the computer; the
deck editor and the opponents come next.

## Files

| What | Where |
| --- | --- |
| Rules and the computer's player (plain C, no console code) | `include/dw/duel.h`, `src/duel/duel_rules.c` (patch `Card-duels-the-rules-and-the-computer-s-player.patch`; the rivals' habits came later, in the screen's patch) |
| The duel screen (overlay `DUEL_REL.BIN`, Digimon routine 21 `card_duel`) | `src/duel/duel.c`, `include/dw/duel_game.h`, `text/duel/duel.yaml` (patch `Card-duels-the-duel-screen.patch`) |
| The table the screen reads from the disc (`CARD/DUELTAB.BIN`: card rows, then the decks) | `tools/card_duel.py encode`, written by the build's cards step |
| What each card is worth in a duel | `content/cards/duel.json` |
| Decks (starter, opponents, the named rivals) | `content/cards/duel-decks.json`, the rivals from `RIVALS` in `tools/card_duel.py rivals` |
| First values for new cards, checks, the game's table | `tools/card_duel.py generate`, `check`, `encode` |
| Rule tests and computer-against-computer games | `tools/dev/playtest/duel_host.py build/decomp-int` (`--rivals`: the player's wins against each rival) |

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
rarest of one roll against a deck of skill 0, two against skill 1 and three against skill 2
(`duelPrize`). The table names it on the result line. The first win against each named rival also gives that
rival's own card (below).

## The screen

- A script sets pstat 138 to the rival's deck (its place in `duel-decks.json`; 0 picks any; 255 opens the deck
  editor instead), calls routine `card_duel` and reads pstat 139: 1 won, 2 lost, 3 draw.
- The world's clock stands still while the table or the editor is up, and the map and the Digimon under the cloth
  are not drawn: `duelWorldShown` takes the renderer away from every world object that draws with `renderMap` or
  `renderDigimon` and gives it back at the end to the same objects (their ticks go on). All of it is in the
  overlay. Measured with the frame counters of `main.c` (scanlines per tick, table up, my turn): drawing went from
  about 270 to about 70 and the whole tick from about 397 to about 303.
- Size: the overlay is 45,740 bytes of the 51,200 its place allows, the same in every language. The main
  executable pays 80 bytes for the duel (128 bytes of heap after rounding: 225,856 against 225,984 for the same
  tree built without the two duel patches, all eleven languages; `tools/heapcheck.py`), and its file is the same
  size.
- Controls: left and right move through the hand, down goes to the choices under it (Battle!, New hand, Top of
  deck, No support) and up comes back, confirm plays the card: it enters, evolves the fighter when the points allow,
  or is fed for points. The attack is chosen with its own button (circle, triangle, cross).
- Card art comes from the album's picture of the card (`CARD/Cnnn.TIM`): a window inside the picture's frame (134x140
  at (5,5): it leaves out the frame's emblem and its stepped corner) is cropped to the place's shape and averaged
  down into one 16-bit page of video memory, 128x256 at (576,256). On the table: the two fighters 80x87 at (0,0)
  and (0,87), the hand 40x52 at (80,0), (80,52), (80,104) and (80,176), the two support cards 60x64 at (0,176) and
  (60,176); the hand's fourth card and the rival's support card share a place, the two are never up together. The
  page also holds what the overlay draws itself: the large digits with V and S (8x12 each, at (120,0)), the cloth's
  16x16 pattern, repeated with a texture window, and at the foot of the page the small sprites: a 5x7 digit set
  with + - / x and the letters H P L R, the three pad buttons at 11x11 and 9x9 (a dark round button with a light
  rim and the symbol in its pad colour), a deck mark and a spark.
- Small data is drawn with those sprites, not with the game font: the sheet's powers, HP and feed value, the
  evolution points, the decks' cards left, the editor's counts, and the tags HP, L1 and R1. Words stay in the game
  font, so every language works. A button a text names (`DUEL_STR_BTN_*` inside an effect's words) is left out of
  the text, a gap in its place, and drawn there as the 9x9 sprite (`duelText` records where, `duelTextIcons` draws).
- The table, top to bottom: a bar (You, three round lamps for the knock-outs scored, gold when lit, the deck mark
  with the cards left; the turn on a pill; the rival's the other way round), the two fighters as large framed
  cards in the card's colour with the level as pips and the name on a strip at the foot (the rival's place is a
  card's back while it has no fighter, mine a card-shaped outline), between them the HP tag and the HP in large
  digits over its bar (red at a quarter), VS, the three attacks as rows (my power, the button, the rival's power;
  the rows to choose from and the chosen ones turn pale gold), the evolution points as gems with their number
  beside them and under them the fighter's cross effect; a ribbon across the screen that says what just happened
  and then what the player is to do; the hand as four cards (the cursor's is raised, with a gold edge; an empty
  place is an outline on the cloth) over its two choices; the card's sheet in a gold-edged panel at the right. A
  gold edge goes around the fighter the sheet describes when it is not the hand's card, and the panel's own line
  takes that fighter's player's colour (blue mine, red the rival's). SQUARE held shows the rival's fighter's sheet
  (nothing changes while the rival has none). "Top of deck" is not offered once the deck is empty.
- A name too long for its strip even in the narrow letters stands on two lines (`duelFootName`: cut at the capital
  nearest the middle, or before the last six letters; a name in two-byte letters is cut at the letter nearest the
  middle, never before a long-vowel dash or a small kana); the strip is then that much higher over the picture's
  end.
  On the sheet such a name takes the level pips' place.
- During the exchange the hand gives way to the two support cards, large, and a panel for each that says what the
  card did; the rival's place is a card's back when it played none.
- The sheet of a card (`duelSheet` writes it, `duelDrawSheet` draws what lies under): the name on a strip of the
  card's colour with the level pips, a line with the level and the type (a tile of its colour), then three rows:
  each attack's button and power at the left; at the right the HP, what evolving costs as gems with what feeding
  gives, and the cross attack's effect in gold on the cross row (only the cross attack has one); and the support
  effect in a box of its own at the foot, a spark before it, one or two lines: the sheet's height follows the
  lines. Every card is a Digimon; there are no option cards.
- The end: the result large on a wide ribbon (the text cell drawn at twice its size; gold for a win, red for a
  loss), read from the duel's winner itself, and the duel's account: a row for each player with the knock-outs as
  lamps and the cards left in the deck, and the turn it ended in. On a win the account stands between the card it
  paid, large, and that card's sheet, under the card's name; on a loss or a draw it has a panel of its own in the
  middle (with a KO tag before the lamps), over a darker cloth after a loss. The menus' confirm button, glowing at
  the account's bottom right like a talk's arrow, closes the table.
- A picture on its way shows a plate in the card's colour with a diamond; the name on the strip and the sheet do
  not wait for it. A card that goes from the hand to the table is shown at once with the hand's picture made
  larger until its own is read, and a card the hand already holds in another place is copied inside video memory
  (`MoveImage`) instead of read again. The hand's cards keep their places, so an exchange reloads none of them.
- The editor: the title with the deck's thirty places as a gauge (red below thirty), a grid of fifteen small cards,
  five across, each with a lamp for every copy that may go in (lit for the ones in the deck; a card with none in
  the deck is dimmed to about half), a scroll mark, the card under the cursor large with its sheet beside the
  grid, the deck's cards counted by colour, what the buttons do as picture and word (the menus' confirm adds a
  copy, their cancel takes one out, following the game's confirm-button option; L1 R1 turn the page), and what
  START and SELECT do at the foot (the warning in red takes START's place while the deck is short). Its page of
  video memory: the large card 92x95 at (0,0) and seventeen small ones 30x38, one at (92,0) and sixteen from
  (0,96), four across; the small sprites stand beside the large card.
- The grid's pictures are read from the disc one at a time, only while the pad is at rest, so the cursor never
  waits for them; a page of fifteen fills in about 2.7 seconds (about nine fields a picture), a place shows the
  card's colour and a diamond until its picture is there, and the seventeen places keep the pictures last seen, so
  moving one row loads five.
- Drawing: everything but the texts is one chain of packets (`duelBegin` ... `duelEnd`: flat tiles, shaded boxes,
  the card sprites, the draw modes that set the page and the texture window) linked in the order it is painted,
  hung from one place of the ordering table; the first box is the table's cloth, which covers the map. The shaded
  boxes are dithered. Nothing else may take packets from the work area (`GsSortBoxFill`, `drawLine2P`,
  `renderString`, `renderUIBoxBorder`) while the chain is open: one packet would be linked twice and the console
  hangs on the drawing list.
- A text cell (`DuelCellDef`) may centre its text or push it to the right (`CELL_CENTRE`, `CELL_RIGHT` in its
  width) and may be shown in more than one place (`duelView`). A text too wide for its cell is drawn with tight
  gaps, then in the narrow letters. A letter goes to the text area as a block wider than its ink, so after a text is
  drawn the cells to its right in the same row are drawn again. Dark text on a pale plate has no shadow.
- The routine returns at once and the duel runs from the tick, so the script waits with `await entity(213);`
  right after `call_digimon_routine(21);`. Without it the script goes on under the table and its next box is lost.
- The talk box that was open when the routine ran is closed by the duel (`closeBox(0)`); closing it wipes rows
  of the text area, so the table waits a few frames before it writes its text, and again if a box shows up later.

## Cards kept for later

`KEPT` in `tools/card_duel.py` names the cards the story keeps for later. Their row carries flag bit 1
(`DUEL_CARD_KEPT`): no rival deck is built with them and no duel gives one as its prize. A player who owns one may
still put it in the deck.

## The player's deck

- Deck 0 of `duel-decks.json` is the starter deck. The editor ("My deck" at the dispenser) lists every card that
  may go in: the copies owned plus the starter deck's own, which the dispenser lends, four of one at most. The pad
  moves through the grid, confirm adds a copy and cancel takes one out, L1 and R1 turn the page, START keeps a deck
  of 30, SELECT leaves it as it was.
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
"Play a duel": "Find a rival", "My deck" and "How to play".

### The practice duel

The first time "Play a duel" is opened, the Tamer offers a practice duel ("Practice duel" or "No need");
"How to play" plays it again at any time. The rival is deck 24, a very easy fixed deck whose spare byte has
`DUEL_Q_LESSON`: the win pays no prize and the script counts no progress. While the player's turn runs, the
ribbon across the table shows a hint for the phase instead of the phase's name (`duelHint` in `src/duel/duel.c`):
choosing a Rookie to send in; feeding a spare card for points and evolving with a Champion of its colour, which take
turns every two seconds; the three attacks and holding □ for the rival's card, also in turns; what a support card
does. On the rival's turn it shows the □ hint. At the end a last line under the account sends the player to the
rivals. The hints are the `DUEL_STR_H_*` rows. Each must fit the ribbon in both fonts (font a for CLASSIC, b for
NEW): a text wider than 252 pixels is drawn tight through the font's 176-pixel strip and loses its end, and a glyph
that starts at 244 or later is not drawn. `card_duel.py check` measures them. Having seen the offer is the tutorial's saved flag:
`card_duel_progress` becomes 1 at that moment whichever answer is given.

### The rivals

Eight city residents play at the dispenser, easiest first: Palmon, Penguinmon, Meramon, Bakemon, Leomon,
Myotismon, Andromon and Monzaemon (decks 16-23; the old easy, normal and hard decks 1-15 stay in the table, unused
by the script). The list shows them two to a page with "More players" (a talk box has three rows). The first is open from the start; each
of the others opens once the one before it is beaten, and a closed one answers with a line. A rival speaks
through the narrator's box with its name in front: a line before the duel, one when it loses and one when it
wins. The first win against a rival gives its own card (`give_card` in the script) on top of the usual prize, then
opens the next; later wins give the prize alone. Beating the eighth, Monzaemon, gives medal 29, Card Master
([medals.md](medals.md)), with the base's medal line; a save that had beaten all eight before the medal existed gets
it on its next win against any rival.

How far the player is lives in variable 162 (`card_duel_progress`): 0 the duels never opened, 1 after the first
look, 1 + n with n rivals beaten. A save keeps it in payload byte 0x4FB, the last free byte after the deck (the
script trigger flags and the saved script variables have no free place left); a new game plus keeps it.

Each rival is a row of `RIVALS` in `tools/card_duel.py`: its colour, how strong its cards are (`build_deck`
strength 0-3), its own cards, the computer's skill (0-2), the card its first win pays, and its habits, which go in
the deck's spare byte (`DUEL_Q_*` in `include/dw/duel.h`): a favourite attack button and how often it takes it,
how readily it spends support cards (reckoned, freely, saved, hoarded), and whether it feeds a card for points
whenever it can. A deck with 0 there plays as before. `card_duel.py check` keeps the rivals' order, their cards
and their prizes free of the kept cards.

The order comes from `duel_host.py --rivals --games 1000`: the share of wins of a player deck with no habits,
the starter deck and the mean of the five normal decks, at computer skill 1 and 2:

| Rival | Skill | Starter, 1 | Starter, 2 | Normal, 1 | Normal, 2 |
| --- | --- | --- | --- | --- | --- |
| Palmon | 0 | 82.3% | 80.5% | 86.5% | 87.2% |
| Penguinmon | 0 | 81.4% | 77.7% | 88.9% | 87.5% |
| Meramon | 0 | 74.5% | 70.9% | 81.0% | 78.3% |
| Bakemon | 1 | 52.8% | 57.9% | 65.1% | 67.2% |
| Leomon | 1 | 48.7% | 40.4% | 59.6% | 58.4% |
| Myotismon | 1 | 29.2% | 32.5% | 36.3% | 39.2% |
| Andromon | 2 | 19.5% | 26.4% | 32.2% | 38.7% |
| Monzaemon | 2 | 20.9% | 26.2% | 23.8% | 26.8% |

The computer's skill is the step that counts most; within one skill, a rival's cards and habits move it a few points.

The screen's words are `duel.DUEL_STR_*` rows of `text/<language>/names.json`.
