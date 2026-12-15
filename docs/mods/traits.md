# Traits

Every raisable Digimon from Rookie to Mega has one passive trait, and the partner keeps the traits of the forms it has
been: two partners of the same species that came by different roads play differently. The design and its reasons are
in [the proposal](../proposals/traits.md); this page says what is built and where.

## Rules

- One trait per species, 19 in all. `content/species/*.json` names it: `"trait": "<name>"`.
- Rookies have a **raising** trait, Champions, Ultimates and Megas a **battle** trait.
- Traits add up: the partner keeps the trait of every form it has been for the rest of its life, the Rookie's raising
  trait included (it works at Ultimate and Mega too; until 2026-12-15 it stopped at Ultimate). A Mega raised along the
  usual road has four: its Rookie's raising trait and three battle traits.
- A trait is on or off. A species never has the trait of a form it evolves from, so a line does not carry one twice.
- Only the partner has traits. Wild Digimon, tournament opponents and bosses have none.
- A new egg starts with none. Going back a form drops the trait of the form that is left.
- The third tab of the Digimon page lists the traits in force, each with the form it comes from. It has room for five
  rows; the longest road from a Rookie has four forms.

## The catalogue

| id | Trait | Effect |
|---|---|---|
| 1 | Light Eater | food fills 30 % more |
| 2 | Tireless | training tires it an eighth less (8 points become 7) |
| 3 | Hardy | cannot fall sick (the daily roll and spoiled food) or be injured after a battle |
| 4 | Night Owl | goes to sleep 2 hours later (it wakes at the same hour) |
| 5 | Quick Learner | +10 points to the roll that learns a technique in battle, on the techniques it has a chance to learn at all |
| 6 | Tidy | the toilet need comes about 30 % slower |
| 7 | Cheerful | the care events that lower happiness lower it by half |
| 8 | Guts | +30 % damage below a quarter of its HP |
| 9 | First Strike | +50 % damage until its first technique of the battle hits (every target of that hit gets it; Counter and finishers neither get nor spend it) |
| 10 | Sharp Eye | critical hits 25 % of the time (10 %); in the versus mode, which has no critical hits, +5 % damage |
| 11 | Afflicter | +10 points on the stun, confusion and flatten chances of its techniques that already have one (max 100 %); poison is not touched |
| 12 | Brawler | melee techniques +30 % |
| 13 | Marksman | ranged techniques +12 % |
| 14 | Sweeper | area techniques +12 % |
| 15 | Thick Hide | takes 10 % less damage, taken off after the damage floor of the hard modes |
| 16 | Steady | stun and flatten last half as long |
| 17 | Pure | cannot be poisoned or confused |
| 18 | Frugal | the partner's techniques cost 30 % less MP (rounded, never below 1) |
| 19 | Nimble | the enemy's accuracy against it is 10 points lower |

The damage rises add up (Guts and Brawler together are +60 %, not +69 %) and apply before the damage floor and cap.
Finishers and Counter are never changed by a trait.

## Where a trait does not work

- **VS battles**: each fighter has only the trait of the form it was registered as. A registered Digimon's record has
  no room for its line. VS has no critical hits, so Sharp Eye is +5 % damage there.
- **Online battles**: none. The referee builds the fighters from the match data and does not know their lines.
- **Technique learning in training** has no roll (it goes by stat thresholds), so Quick Learner is a battle trait in
  effect, although it is given to Rookies.

## Data and checks

`tools/species.py` holds the catalogue (`RAISING_TRAITS`, `BATTLE_TRAITS`) and checks every species (`lint_traits`):

- a raisable Rookie has a raising trait, a Champion or later a battle trait, anything else none;
- Brawler, Marksman and Sweeper need the species' boosted technique to be of that kind;
- Afflicter needs two techniques that stun, confuse or flatten;
- no species has the trait of a form it evolves from.

The trait's id is a byte of the species' parameter row (`DigimonPara.trait`, taken from the upper half of the bone
count, which never needed it), so the table costs the executable nothing.

## Code

Two patches: `Traits-a-passive-per-species-inherited-along-the-lin.patch`, and
`Traits-add-up-for-life-the-Rookie-s-raising-trait-ke.patch`, which keeps the raising trait past Champion.

- `include/dw/traits.h`: the ids and the battle arithmetic (`modTraitDamage`, `modTraitStatusChance`, ...), shared by
  the three battle engines and VS.
- `MOD_TRAITS` (`mod_qol.c`) is a mask of the traits in force. It is not saved: `modTraitsRefresh` builds it from the
  current form and the saved line when the partner evolves, hatches, goes back a form or a save is loaded. The line
  keeps five forms (`MOD_LINE_MAX`), so the Rookie stays in it up to Mega; only a run of Sukamon detours could push
  an old form out.
- Raising hooks: `addEnergy` (Light Eater), the two training overlays (Tireless), sickness and injury rolls (Hardy),
  `sleepyHourOf` (Night Owl), `battleMoveLearning` (Quick Learner), the toilet timer (Tidy), `careAmt` (Cheerful).
- The tab's text (19 names, 19 descriptions) and the functions that draw it are in the MENU overlay, read when the
  tab is entered; the executable keeps only the tab itself.

The patch adds 772 bytes to the executable (English build, measured on `main_BSS_END`).
