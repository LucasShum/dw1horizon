# Card duels

A duel played with the collectible cards, in the manner of Digimon Digital Card Battle: each of the 304
cards is a Digimon with HP, three attacks and a support effect. Work in progress: the rules and the card
values exist and are tested on the host; the duel screen, the deck editor and the opponents come next.

## Files

| What | Where |
| --- | --- |
| Rules and the computer's player (plain C, no console code) | `include/dw/duel.h`, `src/duel/duel_rules.c` (patch `Card-duels-the-rules-and-the-computer-s-player.patch`) |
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

Rewards are cards, never bits or stats.
