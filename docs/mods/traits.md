# Traits

Every raisable Digimon from Rookie to Mega has one passive trait, and the partner keeps the traits of the forms it has
been: two partners of the same species that came by different roads play differently. The design and its reasons are
in [the proposal](../proposals/traits.md); this page says what is built and where.

## Rules

- One trait per species, 19 in all. `content/species/*.json` names it: `"trait": "<name>"`.
- Rookies have a **raising** trait. It works while the partner is a Rookie or a Champion and stops at Ultimate.
- Champions, Ultimates and Megas have a **battle** trait. The partner keeps each one for the rest of its life.
- A trait is on or off. A species never has the trait of a form it evolves from, so a line does not carry one twice.
- Only the partner has traits. Wild Digimon, tournament opponents and bosses have none.
- A new egg starts with none. Going back a form drops the trait of the form that is left.
- The third tab of the Digimon page lists the traits in force, each with the form it comes from.

## The catalogue

| id | Trait | Effect |
|---|---|---|
| 1 | Light Eater | food fills 30 % more |
| 2 | Tireless | training tires it 25 % less |
| 3 | Hardy | half the chance to fall sick (the daily roll and spoiled food) or to be injured after a battle |
| 4 | Night Owl | goes to sleep 1 hour later (it wakes at the same hour) |
| 5 | Quick Learner | +15 points to the roll that learns a technique in battle |
| 6 | Tidy | the toilet need comes about 30 % slower |
| 7 | Cheerful | the care events that lower happiness lower it by half |
| 8 | Guts | +30 % damage below a quarter of its HP |
| 9 | First Strike | +75 % damage until its first technique of the battle hits (every target of that hit gets it; Counter and finishers neither get nor spend it) |
| 10 | Sharp Eye | critical hits 20 % of the time (10 %) |
| 11 | Afflicter | the stun, confusion and flatten chances of its techniques x1.25; poison is not touched |
| 12 | Brawler | melee techniques +20 % |
| 13 | Marksman | ranged techniques +12 % |
| 14 | Sweeper | area techniques +12 % |
| 15 | Thick Hide | takes 10 % less damage |
| 16 | Steady | stun and flatten last half as long |
| 17 | Pure | cannot be poisoned or confused |
| 18 | Frugal | the partner's techniques cost 20 % less MP |
| 19 | Nimble | the enemy's accuracy against it is 10 points lower |

The damage rises add up (Guts and Brawler together are +50 %, not +56 %) and apply before the damage floor and cap.
Finishers and Counter are never changed by a trait.

## Where a trait does not work

- **VS battles**: each fighter has only the trait of the form it was registered as. A registered Digimon's record has
  no room for its line. VS has no critical hits, so Sharp Eye does nothing there.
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

One patch, `Traits-a-passive-per-species-inherited-along-the-lin.patch`.

- `include/dw/traits.h`: the ids and the battle arithmetic (`modTraitDamage`, `modTraitStatusChance`, ...), shared by
  the three battle engines and VS.
- `MOD_TRAITS` (`mod_qol.c`) is a mask of the traits in force. It is not saved: `modTraitsRefresh` builds it from the
  current form and the saved line when the partner evolves, hatches, goes back a form or a save is loaded.
- Raising hooks: `addEnergy` (Light Eater), the two training overlays (Tireless), sickness and injury rolls (Hardy),
  `sleepyHourOf` (Night Owl), `battleMoveLearning` (Quick Learner), the toilet timer (Tidy), `careAmt` (Cheerful).
- The tab's text (19 names, 19 descriptions) and the functions that draw it are in the MENU overlay, read when the
  tab is entered; the executable keeps only the tab itself.

The patch adds 772 bytes to the executable (English build, measured on `main_BSS_END`).
