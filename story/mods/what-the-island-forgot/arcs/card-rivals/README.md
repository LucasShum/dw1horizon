# card-rivals

Card duel rivals away from File City (docs/mods/card-duels.md). One file per screen: an ordinary talking NPC there offers
a card duel before its own talk, once the player has opened the card dispenser and until that rival is beaten. "Not now" and
a beaten rival fall through to the NPC's original talk. Decks, signature cards and the beaten bits live in tools/card_duel.py
(RIVALS) and story/mods/what-the-island-forgot/state.py; the duel itself is section 52 of script 219.
