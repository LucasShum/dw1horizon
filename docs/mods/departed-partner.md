# The departed partner

When a partner dies, the game keeps it. Its spirit waits for one more fight, and Jijimon writes its life in a book.

What a player sees:

- **A partner that dies is kept as a VS registration**, whatever its level: its species, its six stats, its
  discipline, its name and its three techniques, as the VS menu's REGISTER would have written them. It takes the first
  empty registration slot. With no empty slot it replaces an older partner the game kept the same way; a slot the
  player registered is never touched, so with 40 registrations of the player's own nothing is kept.
- **At night (20:00 to 5:00) its spirit waits in Overdell Cemetery**, on the stone path below the stairs, in sight from the gate. It is the partner as
  it was: the same Digimon stands there, drawn half see-through, on the map and in its fight. The wild Digimon of the screen stay away while it waits.
- **Talking to it offers a fight with no running away.** The text names it by the name the player gave it, and in the
  fight that name is drawn over its HP bar. It has the stats and the techniques it had. No items can be used, as in a
  resident challenge. A lost fight
  wakes the tamer at Jijimon's as any other; the spirit is there again the next night.
- **Beating it lets it rest**: it is gone until another partner dies. The registration stays in the VS list. The first
  time, the tamer gets the Last Farewell medal ([medals](medals.md)).
- **It leaves something of what it was**, by the level it had: a Rookie 1500 bits; a Champion 2500 bits and one chip;
  an Ultimate 4000 bits and two chips; a Mega 6000 bits and three chips. The chips are the one of its highest stat
  (Offense, Defense, Brains, Speed, HP or MP, with HP and MP counted a tenth; the first on a tie). A Baby or an
  In-Training leaves nothing. A spirit rests once, so no partner pays twice. If the bag has no room for the chips, it
  leaves 1000 bits a chip instead.
- Only the newest departed partner waits. A partner that dies while a spirit still waits takes its place, a Baby or
  In-Training one too.
- The day Bakemon is the resident challenger ([resident challenges](resident-challenges.md)) Bakemon has that spot by
  day and the spirit at night.
- **Jijimon keeps a book of partners.** Once a partner has died (and Agumon lives in the city), Jijimon offers the book
  before his usual talk. Each page is one departed partner: its name, what it was, the days it lived, the battles it
  won and the cups it won. Battles and cups are counted from the build that brought the book; a partner that was
  already alive starts from 0.

## How it is stored

Nothing is added to the save. The registrations are the original save's 40 `RegisteredDigimon` records
([save format](../reference/save-format.md)); the mark is in the last byte of the record's 14-byte name
(`include/dw/vs.h`): `REGISTERED_DEPARTED` (0x80) for a record the game kept, plus `REGISTERED_WAITING` (0x40) on the one
whose spirit waits. The name of such a record ends at 12 bytes. A registration made by the player writes 0 there, so
registering over a kept record makes it an ordinary one. Trigger 634 (`engine.departed_waits` in
`story/core/engine.dws`) is set when a record is written and cleared by the story when the spirit is beaten. On every
map load the game sets trigger 635 (`engine.departed_out`) when it is night and 634 is set, and clears it otherwise:
the cemetery's setup tests that one trigger, because `MAPHEAD.SCN` has no room left for the hour test. A New Game Plus
starts with both clear.

The life is 23 bits in parts of the record no value reaches (`departedLife`): days lived (7 bits, at most 127), cups
won (6 bits, 63) and battles won (10 bits, 1023). They are the low 6 bits of that last name byte, the 9 bits of
`discipline` above its 7, and the two top bits of Offense, Defense, Speed and Brains (at most 9999). Every reader of a
registration takes those fields through `REGISTERED_STAT` and `REGISTERED_DISCIPLINE` (the VS scene, the spirit's
battle). The living partner's battles and cups are counted in the saved wide register 9 (`departedLifeCount`, called
where the game counts a won battle and a won cup), which starts again at each rebirth.

## How it runs

- `DOOA_keepDeparted` (`src/dooa/dooa.c`) writes the record in the rebirth scene, right before `reincarnatePartner`,
  while the partner still is the one that died. It lives in the rebirth overlay: no resident memory.
- The story (`story/mods/what-the-island-forgot/arcs/challenges/bakemon.py`: the screen has no NPC slot left, so the
  spirit is the same NPC as Bakemon's challenge) places the NPC. `npcSpeciesType` (`src/main/mod_species.c`) loads it
  as the record's species when it is night and the trigger is set, and notes it in the wide register 59.
- Three script routines serve the text (`departedShow`): `departed_spirit` (5) shows the waiting record if the NPC was
  loaded as it, `departed_next` (4) the next departed record after the one shown, `departed_close` (17) none. Each sets
  the scratch pstat 111 to 1 when a record is shown; while one is, `{partner}` is its name and `{digimon 111}` its
  species, pstats 112 and 113 are its days and cups and `{shopvar}` its battles.
  Pstat 115 is its level and 116 its highest stat (0 Offense, 1 Defense, 2 Brains, 3 Speed, 4 HP, 5 MP): the
  cemetery's script reads them for what the spirit leaves (pstats 117 and 118 are its scratch for that line).
  A partner the player never named carries its species' name, which the record cuts to 12 bytes: pstat 114 is 1 only
  for a name the player typed, and for the others `{partner}` and the name over the bar are the species' whole name
  and the book's page gives the species alone (`departed.book.species`).
- The talk starts the fight with the scratch pstat of the resident challenges set to 3 (`DEPARTED_ARMED`).
  `modDepartedBattle` (`src/btl/battle_main.c`, the battle overlay) gives the waiting record's stats and techniques to
  the enemy before the battle is set up (the record's techniques when at least one deals damage; else the species'
  usual ones); NORMAL's late-game step is off for this battle, as in a challenge. If the NPC is not in its form (it
  was loaded before the night began), wild evolution's machinery changes it at the first calm moment, as a wild
  Digimon evolves. With no waiting record (the player registered over it) it is a plain fight.
- The name over the bar is written to row 0x30 of the text area (`departedNameTick`) and drawn by the enemy bar
  (`ENEMY_BAR_NAME` in `include/dw/enemy_bars.h`).
- The book is `story/mods/what-the-island-forgot/arcs/departed/book.py`, in script 210, the library Jijimon's talk
  jumps to in both of his houses.
  It is listed in `tools/derive/recipes/everything.json` after the other files that add to that step: the last one
  compiled runs first, and the book must open before Jijimon's news sends a baby away.
- `startAnimation` returns when the slot asked is past the end of the model's animation table. The battle start asks
  every visible Digimon for its battle stance, and the cemetery's own Bakemon, which stands beside the spirit, has a
  table too short for it: without the check the game froze there.

Test: `tools/dev/playtest/departed_partner.py` (the death, the record and its life, the hours, the challenger day, the
talk, the fight, the win and the book).
