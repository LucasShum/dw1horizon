#!/usr/bin/env python3
"""Play all seven quiz questions through the first partner sighting on original 2 MB RAM.

Save result, optional-name question, empty partner keyboard and neutral name
confirmation screenshots. Uses fresh cards and pad input for every question and
name. Sets only the boot language cursor; each language uses its own boot. Example:
  python3 tools/dev/playtest/starter_reveal.py build/full.cue \
    --exe build/full/exe/SLUS_010.32 --lang es --out build/reveal-es

Jijimon first asks whether a partner is in mind: No by default (the seven questions). --pick MOVES says Yes
and picks from the carousel after the moves (comma-separated pad buttons, e.g. RIGHT,RIGHT or LEFT; '-' for
none); --back first leaves the carousel once with cancel; --save-carousel STATE saves a state at it. --classic turns NEW DIGIMON off, --japanese the JAPANESE
CONTROLS on. --ngplus starts a real New Game+ instead of NEW GAME: a field save (the corpus card) is continued, the game
marked beaten (trigger 50) and New Game+ chosen at Jijimon's machine; the same question and carousel are asked, and the
tamer's own keyboard must not open (New Game+ keeps the tamer's name).
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.saves.releases import Emu
from tools.dev.playtest.analogman_cycle import Run, beaten, start_new_game_plus
from tools.dev.playtest.qol import test_card
from tools.langpatch import elf_symbols

CODES = ('en', 'es', 'pt-br', 'fr', 'de', 'it', 'ja', 'ca', 'zh-hans', 'id', 'zh-hant')  # MOD_LANG order


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('disc')
    parser.add_argument('--exe', required=True)
    parser.add_argument('--lang', choices=CODES, default='en')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--port', type=int, default=39481)
    parser.add_argument('--pick', metavar='MOVES')
    parser.add_argument('--back', action='store_true')
    parser.add_argument('--cancel-question', action='store_true',
                        help='cancel twice on the partner question (it stays), then No')
    parser.add_argument('--classic', action='store_true')
    parser.add_argument('--japanese', action='store_true')
    parser.add_argument('--ngplus', action='store_true')
    parser.add_argument('--save-carousel', type=Path, metavar='STATE', help='a save state at the carousel')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    e = Emu(args.disc, args.exe, args.port, str(out))
    for name, (address, _, _) in elf_symbols(args.exe + '.elf').items():
        e.table.setdefault(name, address)
    trace, shots, questions, cursors = [], set(), [], {}
    carousel_seen = False
    cancels, stayed = 0, []
    started = time.monotonic()
    def shot(name):
        e.wait(1.5)
        e.run('shot', str(out / (name + '.png')))
        shots.add(name)
    def peek(name, fmt='i', ram=None):
        return e.peek(name, fmt, ram)
    def starter_type(ram, index):  # MOD_QUIZ_STARTERS[index]
        return struct.unpack_from('<H', ram, e.A('MOD_NEWGAME') - 0x80000000 + 80 + 2 * index)[0]
    def new_game_plus():
        # a field save, the game beaten in this run (the machine's New Game+ row needs it), then the machine
        e.start(test_card(out, CODES.index(args.lang)))
        assert e.continue_game() == 0, 'Continue failed'
        e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0')
        r = Run(e, out)
        beaten(r, 0, 0)
        start_new_game_plus(r)
        ram = e.ram()
        assert peek('MAIN_STATE', 'b', ram) == 0, peek('MAIN_STATE', 'b', ram)
        triggers = peek('SCRIPT_STATE_PTR', 'I', ram) + 245  # ScriptState.triggers
        assert ram[triggers - 0x80000000 + 642 // 8] >> (642 % 8) & 1, 'trigger 642 not set by New Game+'
        shots.add('ngplus-set')
    def new_game():
        e.start(None)
        # Pin only the language cursor: START can dismiss the intro and picker in
        # one press on faster hosts. No quiz, naming or world state is injected.
        e.wait(35)
        e.poke('MOD_BOOT_LANGUAGE_CURSOR', struct.pack('<i', CODES.index(args.lang)))
        e.press('START', 4)
        e.wait(3)
        for _ in range(100):
            ram = e.ram()
            menu, ticks = peek('CURRENT_MENU', ram=ram), peek('MAIN_MENU_TICKS', ram=ram)
            if menu == 0 and ticks > 3:
                if peek('MOD_BOOT_LANGUAGE', ram=ram):
                    e.press('CONFIRM', 4)
                    e.wait(3)
                else:
                    assert peek('MOD_LANG', ram=ram) == CODES.index(args.lang)
                    break
            else:
                e.press('START', 4)
                e.wait(1)
        else:
            raise RuntimeError('title/language picker timed out')
        # NEW GAME, no memory card, yes. No card format/save fixture is involved.
        for _ in range(100):
            ram = e.ram()
            menu = peek('CURRENT_MENU', ram=ram)
            if menu == -1:
                break
            if menu == 1 and peek('MENU_HIGHLIGHTS+1', 'B', ram) != 2:
                e.press('DOWN', 4)
            else:
                e.press('CONFIRM', 4)
            e.wait(0.7)
    try:
        if args.ngplus:
            new_game_plus()
        else:
            new_game()
        quiz_screen = peek('CURRENT_SCREEN', 'h')  # 218 in New Game+ (the house, partner still loaded), else none
        last = None
        keyboard_done = set()
        backed = not args.back
        picked = None
        result_p254 = None
        row_at = {}
        while time.monotonic() - started < 900:
            ram = e.ram()
            state = peek('SCRIPT_STATE_2', 'H', ram)
            next_state = peek('SCRIPT_NEXT_STATE_2', 'H', ram)
            mode = peek('SCRIPT_TEXTBOX_MODE', 'B', ram)
            flags = peek('NAMING_BOX_FLAG', 'B', ram)
            screen = peek('CURRENT_SCREEN', 'h', ram)
            now = (state, next_state, mode, flags, screen)
            if now != last:
                row = dict(seconds=round(time.monotonic()-started, 2), state=state,
                           next=next_state, mode=mode, flags=flags, screen=screen)
                trace.append(row)
                row_at[id(row)] = time.monotonic()
                print(row, flush=True)
                last = now
            if state == 1 and next_state == 2 and 'options-set' not in shots:  # the options, once Jijimon talks
                if args.classic:
                    e.poke('MOD_OPT_NEW_DIGIMON', struct.pack('<i', 0))
                if args.japanese:
                    e.poke('MOD_OPT_BUTTONS', struct.pack('<i', 1))
                shots.add('options-set')
            # Jijimon's question before the first: a partner in mind?
            if state == 1 and next_state == 0x2a and mode == 1 and 'partner-question' not in shots:
                shot('partner-question')
            if state == 1 and next_state == 0x2b and mode == 2:  # No first, where the cursor starts; then Yes
                answers = 'partner-answers-again' if carousel_seen else 'partner-answers'
                if answers not in shots:
                    shot(answers)
                    cursors[answers] = peek('DIALOGUE_SELECTION+10', 'H')  # DialogueSelection.current
                if args.cancel_question and cancels < 2:  # cancel answers nothing here: still asked, No still on
                    e.press('CANCEL', 4)
                    e.wait(1.5)
                    cancels += 1
                    after = e.ram()
                    stayed.append((peek('SCRIPT_STATE_2', 'H', after), peek('SCRIPT_NEXT_STATE_2', 'H', after),
                                   peek('SCRIPT_TEXTBOX_MODE', 'B', after), peek('DIALOGUE_SELECTION+10', 'H', after)))
                    if cancels == 2:
                        shot('partner-answers-after-cancel')
                    continue
                want = 1 if args.pick is not None else 0
                if peek('DIALOGUE_SELECTION+10', 'H') != want:  # a dropped press moves nothing: read, not count
                    e.press('DOWN', 4)
                    e.wait(0.4)
                    continue
                e.press('CONFIRM', 4)
                e.wait(1)
                continue
            if state == 0x2e:  # the carousel: once the first model stands there, its own presses
                carousel_seen = True
                # starterPageState: list[38], n, sel, wait, settle, reading, phase, nudge, frame, int16 shown
                page = e.A('starterPageState') - 0x80000000
                n, sel, wait, reading = ram[page + 38], ram[page + 39], ram[page + 40], ram[page + 42]
                shown = struct.unpack_from('<h', ram, page + 46)[0]
                listed = list(ram[page:page + n])
                if wait < 8 or reading or shown != starter_type(ram, listed[sel]):
                    e.wait(0.3)
                    continue
                tag = 'classic' if args.classic else 'new-digimon'
                if f'partner-carousel-{tag}' not in shots:
                    shot(f'partner-carousel-{tag}')
                    trace[-1]['list'] = listed
                    if args.save_carousel:
                        e.run('save', str(args.save_carousel.resolve()))
                if not backed:
                    e.press('CANCEL', 4)
                    backed = True
                    e.wait(2)
                    continue
                if picked is None:  # once: a confirm the emulator drops is pressed again, the moves are not
                    for button in [b for b in (args.pick or '-').split(',') if b != '-']:
                        e.press(button, 4)
                        e.wait(0.4)
                for _ in range(40):  # the chosen one's model, before the picture
                    ram = e.ram()
                    sel = ram[page + 39]
                    if not ram[page + 42] and struct.unpack_from('<h', ram, page + 46)[0] == starter_type(ram, listed[sel]):
                        break
                    e.wait(0.3)
                picked = dict(index=listed[sel], position=sel, count=n)
                if f'partner-carousel-{tag}-chosen' not in shots:
                    shot(f'partner-carousel-{tag}-chosen')
                e.press('CONFIRM', 4)
                e.wait(2)
                continue
            # The seven selection entries share next state 0x26.
            if 'result' not in shots and state == 1 and mode == 2 and next_state == 0x26:
                # Each occurrence is separated by a numbered heading and question.
                if 'answer' not in trace[-1]:
                    questions.append(0)
                    trace[-1]['answer'] = 0
            # The quiz's result line leads to the tamer's looks (0x30) since the boy/girl choice; before it, to 0x12.
            if state == 1 and next_state in (0x12, 0x30) and mode == 1 and 'result' not in shots:
                shot('result')
                ram = e.ram()  # the result line: p254 holds the answers' (or the pick's) starter; later scenes reuse it
                result_p254 = ram[peek('SCRIPT_STATE_PTR', 'I', ram) - 0x80000000 + 345 + 254]
            if state == 1 and next_state == 0x20 and mode == 1 and 'naming-question' not in shots:
                shot('naming-question')
                e.run('save', str(out / 'before-naming.state'))
            # An open selector box plus text mode zero identifies the keyboard.
            boxes = e.A('UI_BOX_DATA') - 0x80000000
            keyboard = state == 1 and mode == 0 and struct.unpack_from('<h', ram, boxes + 36 + 18)[0] == 1
            if keyboard:
                is_partner = bool(flags & 1)
                if is_partner and 'partner-keyboard' not in shots:
                    # The box can report the keyboard a frame before initializeNamingBuffer empties
                    # the buffer, which still holds the tamer's name then: read it once it is drawn.
                    shot('partner-keyboard')
                    for _ in range(12):
                        name = e.raw('NAMING_BUFFER', 20, e.ram())
                        if name[0] == 0:
                            break
                        e.wait(0.25)
                    (out / 'partner-buffer.txt').write_text(name.hex() + '\n')
                    assert name[0] == 0, name
                if is_partner not in keyboard_done:
                    if not is_partner:
                        e.press('CONFIRM', 4)  # the first letter is A
                        e.wait(0.3)
                    e.press('START', 4)  # move to OK; keep the partner's keyboard empty
                    e.wait(0.3)
                    keyboard_done.add(is_partner)
                e.press('CONFIRM', 4)
            else:
                if state == 1 and next_state == 0x1b and mode == 1 and 'name-confirmation' not in shots:
                    shot('name-confirmation')
                if 'result' in shots and screen > 0 and screen != quiz_screen and peek('ENTITY_TABLE+4', 'I', ram) != 0:
                    # Screen id changes before the CD read and fade finish. A
                    # near-black transition compresses to a few KB; wait for the
                    # actual scene, which the captured image must also be reviewed.
                    candidate = out / 'first-partner.png'
                    e.run('shot', str(candidate))
                    if candidate.stat().st_size > 12000:
                        shots.add('first-partner')
                        break
                    e.wait(0.5)
                    continue
                if state == 1 and mode == 0 and next_state in (0x13, 0x1a) and time.monotonic() - row_at[id(trace[-1])] < 4:
                    e.wait(0.2)  # a keyboard opening: a press before its box reports would type a letter
                    continue
                e.press('CONFIRM', 4)
            e.wait(0.35)
        else:
            raise RuntimeError('quiz/awakening timed out')
        assert len(questions) == (0 if args.pick is not None else 7), questions
        assert 'partner-question' in shots, shots  # asked in New Game+ too
        assert (False in keyboard_done) == (not args.ngplus), keyboard_done  # New Game+ keeps the tamer's name
        assert all(c == 0 for c in cursors.values()), cursors  # No selected, also after the carousel
        assert all(x == (1, 0x2b, 2, 0) for x in stayed) and len(stayed) == (2 if args.cancel_question else 0), stayed
        ram = e.ram()
        p254 = result_p254
        partner = struct.unpack_from('<i', ram, peek('ENTITY_TABLE+4', 'I', ram) - 0x80000000)[0]  # Entity.type
        starters = e.A('MOD_NEWGAME') - 0x80000000 + 80
        if picked is not None:
            assert p254 == picked['index'], (p254, picked)
            assert partner == struct.unpack_from('<H', ram, starters + 2 * p254)[0], (partner, p254)
        assert {'result', 'naming-question', 'partner-keyboard', 'name-confirmation', 'first-partner'} <= shots, shots
        e.run('save', str(out / 'first-partner.state'))
        result = dict(ok=True, language=args.lang, new_game_plus=args.ngplus, ram_bytes=len(e.ram()), answers=questions, picked=picked,
                      question_cursor=cursors, after_cancel=stayed, p254=p254, partner_species=partner,
                      screenshots=sorted(shots), trace=trace,
                      executable_sha256=hashlib.sha256(Path(args.exe).read_bytes()).hexdigest())
        (out / 'evidence.json').write_text(json.dumps(result, indent=2) + '\n')
    finally:
        (out / 'trace.json').write_text(json.dumps(trace, indent=2) + '\n')
        e.stop()


if __name__ == '__main__':
    main()
