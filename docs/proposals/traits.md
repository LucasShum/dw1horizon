# Traits: a passive per species, inherited along the line

Status: built as described in [docs/mods/traits.md](../mods/traits.md), which also lists where the build differs
(VS, online, Quick Learner). The numbers are first values to tune in play.

## The idea

Every raisable Digimon from Rookie to Mega has one passive trait. The partner keeps the traits of the forms it has
been, so two partners of the same species that came by different roads play differently.

## Rules

1. **One trait per species**, from a catalogue of 19 ([the table](traits.csv), 278 species).
2. **Rookies have a raising trait.** It works while the partner is a Rookie or a Champion, the stretch of a life
   where raising decides the most, and stops at Ultimate. *(Superseded 2026-12-15: traits add up for life, the raising
   trait keeps working at Ultimate and Mega; see [the built rules](../mods/traits.md).)*
3. **Champions, Ultimates and Megas have a battle trait.** The partner keeps each one for the rest of its life: a
   Mega fights with three.
4. **No levels.** A trait is on or off. The table never gives a Digimon the trait of one of its parents, nor a Mega
   the trait of a Champion it can come from, so no line carries a trait twice.
5. **No flat stat rises.** The partner's ceiling (999 / 9999, 1200 / 12000 as a Mega) and the fixed fights tuned
   against it stay as they are.
6. **Only the partner has them**, and both fighters in VS and online. Wild Digimon, tournament opponents and bosses
   do not, like the boosted technique. Finishers and Counter are never changed by a trait.
7. **A new egg starts with none.** Going back a form with the save machine drops the trait of the form that is left.
8. **No OPTIONS row.** A third tab on the Digimon page lists them, each with the form it comes from.

## Catalogue

Raising traits (Rookies):

| Trait | Effect |
|---|---|
| Light Eater | a meal fills 30 % more |
| Tireless | training tires it an eighth less |
| Hardy | cannot fall sick or be injured |
| Night Owl | goes to sleep 2 hours later |
| Quick Learner | +10 points to learn a technique |
| Tidy | the toilet need comes 30 % slower |
| Cheerful | happiness falls half as fast |

Battle traits (Champion, Ultimate, Mega):

| Trait | Effect |
|---|---|
| Guts | +30 % damage below a quarter of its HP |
| First Strike | its first technique of a battle +50 % |
| Sharp Eye | critical hits 25 % of the time (10 %) |
| Afflicter | stun, confusion and flatten chances of its techniques x1.25; poison is not touched |
| Brawler | melee techniques +30 % |
| Marksman | ranged techniques +12 % |
| Sweeper | area techniques +12 % |
| Thick Hide | takes 10 % less damage |
| Steady | stun and flatten last half as long |
| Pure | cannot be poisoned or confused |
| Frugal | techniques cost 30 % less MP |
| Nimble | enemy accuracy -10 points |

Brawler is larger because melee is the weak kind: its strongest learnable technique has power 390, against 600 ranged
and 722 area.

## How the species got theirs

- **Canon first.** A hand pick per species from what it is known for (Greymon is Guts, WarGreymon's shield is Thick
  Hide, Angemon is Pure, Garurumon is Nimble). 46 well-known species are fixed by hand; 143 of the 199 hand picks
  survived the rules below.
- **Brawler, Marksman and Sweeper follow the boosted technique.** A species only gets one of them when its boosted
  technique is of that kind, so the trait and the boost never pull apart.
- **Afflicter needs something to afflict with:** at least two learnable techniques with a stun, confusion or flatten
  chance of 10 % or more.
- **No repeats along a line**, as rule 4 says. Where two hand picks collided, the less known species took its next
  best fit (training type, first specialty).

Measured on the table and the evolution data:

- Of 389 parent-to-child links between Champions, Ultimates and Megas, none repeats a trait.
- All 533 Champion to Ultimate to Mega lines end with three different battle traits.
- The most common battle trait is on 30 species (Marksman), the rarest on 10 (Brawler). Each raising trait is on 6 or
  7 Rookies.
- A Mega can end with up to 15 different sets of three; the median is 7.

## Size

One ordinary hit of power 586 at equal Offense and Defense needs 21 hits against 12,000 HP. With Marksman it needs
19; with Marksman and Sharp Eye, 18. This is the damage formula's arithmetic, not a played fight.

## Dropped from the first version

- **Levels** (a repeated trait became level II): the well-known lines repeated the same trait and wasted the third
  copy.
- **Showstopper** (faster finisher gauge): a charged finisher ignores Defense and is worth about five ordinary hits.
- **Scavenger** (more item drops): most species drop at 10 %, so it doubled the rate and undid the economy pass.
- **Poison in Pure and Afflicter as first written:** poison does not expire, and Poison Claw was already made dearer
  for being too cheap against bosses.

## Work

- `trait` in every species file and a check in `tools/species.py` (the rules above).
- The hooks in the shared combat code (damage, critical hits, status, MP cost, accuracy) and in the care code (meals,
  tiredness, sleep, sickness, toilet, happiness, learning).
- The line: the save already keeps the partner's last five forms, written at every evolution. VS registrations need
  their line stored too.
- The Traits tab, in every language.
- The main executable's cost, measured on the full-language build.

## Open

- Evolution is drawn at random among the forms the partner qualifies for, so steering a line means qualifying for
  one. Whether that is enough control for traits to feel chosen needs play.
- First Strike and Guts change short wild fights far more than long fixed ones; both need a played check.
