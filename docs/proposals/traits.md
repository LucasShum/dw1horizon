# Traits: a passive per species, inherited along the line

Status: proposal. Nothing is built; the numbers are first values to tune in play.

## The idea

Every raisable Digimon from Rookie to Mega has one passive trait. The partner keeps the trait of each form it has
been, so a Mega carries up to four: its Rookie's, its Champion's, its Ultimate's and its own. Two partners of the
same species that came by different roads play differently.

## Rules

1. **One trait per species**, from a catalogue of 21 ([the table](traits.csv), 278 species).
2. **Inherited by line.** The partner has the traits of its Rookie, Champion, Ultimate and Mega forms. Fresh and
   In-Training forms have none.
3. **A repeated trait becomes level II**, and stops there: a third copy adds nothing. A pure line specialises, a mixed
   line is broader.
4. **Small and conditional.** No flat stat rises: the partner's ceiling (999 / 9999, 1200 / 12000 as a Mega) and the
   fixed fights tuned against it stay as they are.
5. **Only the partner has them**, and both fighters in VS and online. Wild Digimon, tournament opponents and bosses
   do not, like the boosted technique.
6. **A new egg starts with none.** Going back a form with the save machine drops the trait of the form that is left.
7. **No OPTIONS row.** A third tab on the Digimon page lists them, each with the forms it comes from.

## Catalogue

| Trait | Family | Level I | Level II |
|---|---|---|---|
| Light Eater | raising | a meal fills 20 % more | 35 % |
| Tireless | raising | training tires it 15 % less | 25 % |
| Hardy | raising | sickness and injury chance x0.6 | x0.4 |
| Night Owl | raising | goes to sleep 1 hour later | 2 hours |
| Quick Learner | raising | +10 points to learn a technique | +15 |
| Tidy | raising | the toilet need comes 20 % slower | 35 % |
| Cheerful | raising | happiness falls 30 % slower | 50 % |
| Guts | battle | +15 % damage below a quarter of its HP | +25 % |
| First Strike | battle | its first technique of a battle +25 % | +40 % |
| Sharp Eye | battle | critical hits 15 % of the time (10 %) | 18 % |
| Afflicter | battle | +10 points to its techniques' status chance | +15 |
| Showstopper | battle | the finisher gauge fills 15 % faster | 25 % |
| Brawler | battle | melee techniques +6 % | +10 % |
| Marksman | battle | ranged techniques +6 % | +10 % |
| Sweeper | battle | area techniques +6 % | +10 % |
| Thick Hide | battle | takes 6 % less damage | 10 % |
| Steady | battle | stun and flatten last 40 % less | 60 % |
| Pure | battle | poison and confusion last 50 % less | immune |
| Frugal | battle | techniques cost 10 % less MP | 15 % |
| Nimble | battle | enemy accuracy -5 points | -8 |
| Scavenger | world | +10 points to the enemy's item drop | +15 |

## How the species got theirs

By hand, from each Digimon's canon: what it is known for, its body, its attacks (Gabumon's pelt is Thick Hide,
Tyrannomon is Quick Learner, Monzaemon is Cheerful, Drimogemon is Scavenger). Raising traits sit mostly on Rookies
(19 of 45), where they shape the whole life; from Champion on most are battle traits.

Measured on the table and the evolution data:

- No trait is on more than 25 species (Brawler); the rarest are Tidy (2) and Light Eater (4).
- Of the 1,241 full lines from a Rookie to a Mega that the species files hold, 558 end with four different traits,
  562 with one level II and two others, 34 with two level II, and 87 repeat one trait three or four times.
- Every Mega those lines reach can end with at least 3 different trait sets; the median is 23 and the most is 41.

## Size

One ordinary hit of power 586 at equal Offense and Defense needs 21 hits against 12,000 HP. With Marksman II
(+10 %) it needs 19. This is the damage formula's arithmetic, not a played fight.

## Work

- `trait` in every species file and a check in `tools/species.py`.
- The hooks in the shared combat code (damage, critical hits, status, MP cost, finisher gauge, accuracy) and in the
  care code (meals, tiredness, sleep, sickness, toilet, happiness, learning, drops).
- The line: the save already keeps the partner's last five forms (written at every evolution), so a Mega still knows
  its Rookie. VS registrations need their line stored too.
- The Traits tab, in every language.
- The main executable's cost, measured on the full-language build.

## Open

- Whether the raising traits stay, or only battle traits.
- Whether a rebirth passes one trait to the egg.
