# Birdra Transport (207): Hawkmon, from the Great Canyon, keeps the flight log. And Birdramon, once the city has
# grown (prosperity 35), remembers the other human it carried (fragment M8, story-bible.md §3.2): the way up.
from dw import *
from dw.names import *
from dw.text import text
from dw.base.birdra_transport import transport, leomon, birdramon
from ..state import challenger, new_challenger, memories, m8_birdramon, memory_news, CH_LEOMON, CH_HAWKMON, CARD_RIVAL_LEOMON

hawkmon = transport.npc(Species.Hawkmon, at=(250, -350), behaves_like=leomon, when=recruited(Species.Hawkmon))


@hawkmon.on_talk
def talk():
    say("Birdramon flies, I write it down. From this window I see the whole city.", "Still nobody asks, but now I keep a log.")


@birdramon.on_talk(when=not m8_birdramon and engine.prosperity >= 35, scene=True)
def the_other_one():
    say("Kid. You asked me once if I'd ever carried a human.")
    tamer.say("Huh? Did I?")
    say("I carried another one once. Up the mountain. For a fee...", "I didn't ask what he was.")
    tamer.say("Another human? Here? When?!")
    say("Long time ago. He paid, he went up. He never called for the ride down.")
    m8_birdramon.set()
    memories.add(1)
    memory_news.set()


# Resident challenges (content/tables/resident-challenges.json): the day Leomon is out waiting at its old spot,
# it is not here.
@transport.on_enter(when=engine.game_beaten)
def challenger_out_leomon():
    if challenger == CH_LEOMON:
        leomon.leave()


# Resident challenges (content/tables/resident-challenges.json): the day Hawkmon is out waiting at its old
# spot, it is not here.
@transport.on_enter(when=engine.game_beaten)
def challenger_out_hawkmon():
    if new_challenger == CH_HAWKMON:
        hawkmon.leave()

# Card rival 4 (deck 20, docs/mods/card-duels.md): Leomon, at the transport. Until it is beaten it offers its duel first;
# "Not now" goes on into its own talk, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer from coming back until
# the screen loads again.
@leomon.on_talk(when=recruited(Species.Leomon) and pstat(162) != 0 and not trigger(CARD_RIVAL_LEOMON) and pstat(139) != 4)
def card_duel_leomon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(20)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return leomon.talk()


@transport.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
