# Medals

The original game has fifteen medals. Horizon keeps them as the **classic** medals, which ask only for what the original
game had, and adds **Horizon** medals that ask for everything the mod adds on top, next to Curling Legend, the
medal of the rink's hardest cup ([curling](curling.md)). The rules are data:
`content/tables/medals.json` (keys in its `_comment`), encoded by `tools/balance.py` into `MOD_MEDALS`.

| Id | Medal | Earned by |
|---|---|---|
| 0-3 | Grade, Version, Type, Special Cups | winning every cup of the group |
| 4 | 100 Wins | 100 matches won in tournaments (not cups won); awarded as soon as the count is reached |
| 5 | Classic Techniques | the 57 techniques of the original game learned |
| 6 | Classic Master | raising the 61 original Digimon |
| 7 | Classic Peak | HP and MP 9999, the other four stats 999, on one Digimon |
| 8 | Perfect Curling | a perfect curling score |
| 9 | 100 Fish | 100 fish caught |
| 10 | Game Clear | beating the last boss |
| 11 | Classic City | the 50 residents of the original game all recruited |
| 12 | Classic Collection | every card of the original game (card ids below 66) |
| 13 | Bits Maxed | 999999 bits |
| 14 | 10th Anniversary | year 10 |
| 15 | Curling Legend | winning the Legend Cup at the rink |
| 16 | Horizon Master | raising every Digimon of the partner list (NEW DIGIMON on) |
| 17 | Limit Breaker | HP and MP 12000, the other four stats 1200 (a Mega at the [partner's ceiling](../reference/partner.md#the-partners-ceiling)), on one Digimon |
| 18 | Horizon City | every resident recruited (EXTENDED STORY on) |
| 19 | Full Collection | every card (NEW CARDS on) |
| 20 | Technique Master | the 57 original techniques and every technique of the new rows (kind `everyMove`) |
| 21 | New Beginning | starting a [New Game+](new-game-plus.md) (set by the reset, no row) |
| 22 | Second Journey | saving the island again in a New Game+ run (the story gives it, no row) |
| 23 | Master Tamer | tamer level 10 (kind `tamerLevel`; a save already there earns it at once) |
| 24 | Field Cups | winning all eight Field cups (kind `allCups`) |
| 25 | Specialty Cups | winning the seven attribute cups and the Dark, Holy, Aqua, Blade and Gaia cups (kind `allCups`) |
| 26 | Hard Clear | beating Machinedramon on HARD (the battle gives it, no row) |
| 27 | Chaos Breaker | beating NeoCrimson on the summit (the story gives it; its row only hides it: NEW DIGIMON and EXTENDED STORY on) |
| 28 | Last Farewell | beating the spirit of a [departed partner](departed-partner.md) in Overdell Cemetery (the story gives it, no row) |
| 29 | Card Master | beating every [card duel](card-duels.md) rival, in any order, each by talking to it where it stands (the story gives it, no row; the rivals offer only with EXTENDED STORY on) |

- A classic medal does not change with the options: Classic Collection counts only the original cards even with NEW CARDS on.
- Horizon Master, Horizon City, Full Collection and Chaos Breaker wait for their option (Chaos Breaker for two: the
  fight needs NEW DIGIMON and EXTENDED STORY, so its row lists both in `needs`). While it is off the medal is not shown in the
  Medals view, is not counted on the Player page and cannot be earned. A medal already earned is kept.
- The Field cups and the Dark, Holy, Aqua, Blade and Gaia cups count from the version that added their win triggers
  (`modCupWonTrigger`, [ids](../reference/ids.md)): a win from before left no record.
- Hard Clear asks for HARD from the first frame of the fight to the last, and an online battle never counts. It covers
  the final fight and any later fight whose first enemy is Machinedramon. With NEW DIGIMON on, the rematch places hold
  other bosses, which do not count.
- Chaos Breaker is given by the summit's scene (`arcs/postgame/chaos-lord.py`) after the NeoCrimson fight is won, on
  any difficulty, with the base's medal line; the scene can be played again in the Analogman cycle and gives it once.
  A save that beat NeoCrimson before the medal existed does not get it: the win leaves no record of its own (it only
  closes the summit's door and restarts Analogman's clock), so it needs one more win. Its description ("Defeat the
  Chaos Lord") names no boss, since the Medals view shows it before it is earned; each language uses the scene's own
  word for the Chaos Lord.
- Card Master is given by the card duel's script (`zones/libraries/s219`, section 52) right after the last card
  rival is beaten (21 seats, the farm's shared by Palmon and Vegiemon, two only after the ending), in whatever order,
  with the base's medal line. The rivals offer their duels only with EXTENDED STORY on ([card-duels.md](card-duels.md)). It
  gives no stats or bits; the dispenser's own training games count for nothing.
- Classic City is checked every tick from the recruit flags. Jijimon's scene at 100 prosperity still raises the tamer
  level and brings Tsunomon, and no longer gives the medal.

Medals 0-19 are the triggers `0x16C + medal`; medal 20 is trigger 641, medals 21-26 are triggers 643-648 and medals 27 to
29 are triggers 637 to 639 (`MEDAL_TRIGGER`, ids.h), because `0x180` is the shop stock, 642 is New Game+ and 649 Myotismon's raised flag.
637-639 are `0x200 +` 125-127, species with no raised flag of their own. They are all taken: a
medal past 29 needs another free block of triggers. New Game+ keeps every medal trigger (`NG_PLUS_KEPT`).

## The Medals view

Five medals a row, three rows on screen, scrolling by rows; the classic medals first. The panel under the grid shows the
selected medal's name, two lines of description and its state: earned, a count such as `37 / 61`, or not earned yet.

Each medal is a drawn picture, one file in `content/medals/` (`00.txt`, `01.txt`, ...) holding its fifteen colours, a 24x24 grid (`small`, the list) and a
48x48 grid (`large`, the selected medal). A medal not earned yet is the same picture in dark metal; that palette is
computed by `tools/species.py medal_block`, which packs the art into `DIGI.DAT`. The view keeps fifteen small pictures in video memory, over
the old coin stamps: the three rows on screen. When the list scrolls it loads the rows that came into view
(`medalLoadRows`, one disc sector per five medals), and the large one when the cursor moves, so the art costs no memory
and the number of medals is not limited by video memory.
The spinning coin of the original view is gone, and with it its 2 KB mesh buffer. The cursor stays on the medal last
looked at; when an option was switched off and that medal is no longer listed, it returns to the first.

## Telling the original from what Horizon adds

The Digimon chart, the City page and the card album draw a small gold corner, top right, on the box of every entry
the original game did not have: a species past the original 61, a resident past the original 50, a card id from 66
up. The classic medals count the boxes without the corner.
