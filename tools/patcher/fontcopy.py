"""Regenerate compact Latin arrays from player glyphs and our font sources.

No original glyph pixels live in this module. Source glyph ranges must be found
and verified against the current build's original input at package-build time.
Missing regional characters use our authored font, never shipped USA pixels.
"""
import struct


def generate(glyph_bytes, codes, fontgen):
    """{linker symbol: little-endian bytes}; caller supplies all 79 disc glyphs.

    fontgen is passed explicitly so a package can load its own bundled sources
    without depending on a developer checkout or optional image libraries.
    """
    if len(glyph_bytes) != 79 * 24 or len(codes) != 79:
        raise ValueError('expected 79 original 12x11 glyphs and their character codes')
    original = []
    for i in range(79):
        rows = struct.unpack_from('<12H', glyph_bytes, i * 24)
        original.append((rows[11], [''.join('.' if word & (0x8000 >> x) else '#' for x in range(12))
                                     for word in rows[:11]]))
    extra = fontgen.load_extra(include_japanese=False)
    base_b, extra_b = fontgen.font_tables('b', (list(codes), original))
    glyphs = [('?', width, rows) for width, rows in original]
    glyphs += extra
    glyphs += [('?', adv | original[i][0] << 8, rows) for i, (adv, rows) in enumerate(base_b)]
    glyphs += [(ch, adv | extra[i][1] << 8, rows) for i, (ch, adv, rows) in enumerate(extra_b[:len(extra)])]
    words, counts, offsets, bits = fontgen.japanese_huffman(glyphs, block=1, height=11)
    arrays = dict(LATIN_ROW_WORDS=words, LATIN_ROW_COUNTS=counts, LATIN_GLYPH_OFFSETS=offsets,
                  LATIN_GLYPH_WIDTHS=[w for _, w, _ in glyphs])
    out = {name: struct.pack(f'<{len(values)}H', *values) for name, values in arrays.items()}
    out['LATIN_GLYPH_BITS'] = bytes(bits)
    return out


def glyph_plan(original, executables):
    """Find each whole original glyph in each input executable, without fixed offsets.

    Return copy descriptors and exact missing glyph indices/byte counts per base.
    Equivalent rows may occur elsewhere in a table; equality is checked in full.
    """
    if len(original) != 79 * 24:
        raise ValueError('invalid original glyph table')
    plans = {}
    for key, exe in executables.items():
        sources, missing = [], []
        for i in range(79):
            glyph = original[i * 24:(i + 1) * 24]
            offset = exe.find(glyph)
            sources.append(None if offset < 0 else [offset, 24])
            if offset < 0:
                missing.append(i)
        plans[key] = dict(sources=sources, missing=missing, missing_bytes=len(missing) * 24)
    return plans


def prepare(payload, usa_exe, base_executables, map_path, fontgen):
    """Use linker extents and current input glyphs, and expose missing-source proof.

    All supported bases must supply every source glyph before any mixed table is
    removed. This prevents an apparently successful USA fix shipping hidden
    USA-only fallbacks in a seven-base package.
    """
    import re
    from pathlib import Path
    a = fontgen.GLYPH_DATA - fontgen.EXE_BASE
    original = usa_exe[a:a + 79 * 24]
    code_offset = fontgen.CHAR_TO_GLYPH_TABLE - fontgen.EXE_BASE
    code_bytes = usa_exe[code_offset:code_offset + 79 * 2]
    codes = struct.unpack('<79H', code_bytes)
    code_sources = {}
    for key, (path, data) in base_executables.items():
        offset = data.find(code_bytes)
        code_sources[key] = None if offset < 0 else [path, offset, len(code_bytes)]
    plans = glyph_plan(original, {key: data for key, (_, data) in base_executables.items()})
    tables = generate(original, codes, fontgen)
    text = Path(map_path).read_text()
    extents = []
    for m in re.finditer(r' \.rodata\.(LATIN_\w+)\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+\S+font\.c\.o', text):
        symbol, address, length = m[1], int(m[2], 16), int(m[3], 16)
        if symbol not in tables or len(tables[symbol]) != length:
            raise ValueError(f'compact Latin table changed shape: {symbol}')
        extents.append((address - fontgen.EXE_BASE, address - fontgen.EXE_BASE + length, symbol))
    if not extents:
        return dict(reason='This build has no compact Latin font tables.', copied_literals=0)
    if len(extents) != len(tables):
        raise ValueError('linker map does not describe every compact Latin table')
    result = dict(source_bytes=len(original), code_table_bytes=len(code_bytes), generated_bytes=sum(map(len, tables.values())),
                  plans=plans, copied_literals=0, missing_by_base={k: v['missing_bytes'] for k, v in plans.items()},
                  code_table_missing_by_base={key: 0 if source else len(code_bytes) for key, source in code_sources.items()})
    if any(p['missing'] for p in plans.values()) or any(source is None for source in code_sources.values()):
        result['reason'] = 'Required original glyphs or their code table are absent from a base executable; mixed tables retained.'
        return result
    # Reader metadata contains only copies from the player's own executable.
    payload['font'] = dict(code_sources=code_sources, sources={key: [[path, off, n] for off, n in plans[key]['sources']]
                           for key, (path, _) in base_executables.items()})
    ops = payload['files']['SLUS_010.32']
    out = []
    pos = 0
    for op in ops:
        n = payload['code'][op[1]][2] if op[0] == 'r' else op[2] if op[0] == 'l' else op[3]
        if op[0] != 'l':
            out.append(op)
            pos += n
            continue
        at = pos
        stop = pos + n
        for lo, hi, symbol in sorted(extents):
            lo2, hi2 = max(at, lo), min(stop, hi)
            if hi2 <= lo2:
                continue
            if at < lo2:
                out.append(['l', op[1] + at - pos, lo2 - at])
            expected = tables[symbol][lo2 - lo:hi2 - lo]
            if payload['blob'][op[1] + lo2 - pos:op[1] + hi2 - pos] != expected:
                raise ValueError(f'generated {symbol} differs from current target')
            path = '@font:' + symbol
            if path not in payload['sources']:
                payload['sources'].append(path)
            k = len(payload['code'])
            payload['code'].append([payload['sources'].index(path), lo2 - lo, hi2 - lo2])
            out.append(['r', k])
            for key in base_executables:
                if key != 'us':
                    payload['reloc'].setdefault(key, {})[str(k)] = [[path, lo2 - lo, hi2 - lo2]]
            result['copied_literals'] += hi2 - lo2
            at = hi2
        if at < stop:
            out.append(['l', op[1] + at - pos, stop - at])
        pos = stop
    payload['files']['SLUS_010.32'] = out
    # Reuse the standard compactor, which also preserves literal license data.
    import types
    import reloc
    files = dict(payload['files'])
    files['\0license'] = payload['license']
    enc = types.SimpleNamespace(blob=payload['blob'], usa_lit=set())
    reloc.compact(enc, files)
    payload['license'] = files.pop('\0license')
    payload['files'] = files
    payload['blob'] = bytes(enc.blob)
    return result


def rebuild(base, spec):
    """Player-side regeneration: standard-library fontgen plus authored b/extra.txt."""
    import importlib.util
    from pathlib import Path
    path = Path(base.tool_root) / 'tools/fontgen.py'
    module_spec = importlib.util.spec_from_file_location('_dwpatch_fontgen', path)
    fontgen = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(fontgen)
    original = b''.join(base.code(path)[off:off + n] for path, off, n in spec['sources'][base.key])
    path, offset, length = spec['code_sources'][base.key]
    codes = struct.unpack('<79H', base.code(path)[offset:offset + length])
    return generate(original, codes, fontgen)


# Fixed native capacities cover the seven regional tables. The bounds are part
# of the generated C layout, shared with the player-side encoder.
CAPACITIES = dict(LATIN_ROW_WORDS=512, LATIN_ROW_COUNTS=32,
                  LATIN_GLYPH_OFFSETS=600, LATIN_GLYPH_WIDTHS=600,
                  LATIN_GLYPH_BITS=2304)
MAX_BITS = 15


def pad_tables(tables):
    result = {}
    if set(tables) != set(CAPACITIES):
        raise ValueError('incomplete Latin font tables')
    for name, size in CAPACITIES.items():
        data = tables[name]
        if len(data) > size:
            raise ValueError(f'{name}: regional font exceeds native capacity ({len(data)} > {size})')
        result[name] = data + bytes(size - len(data))
    return result


def regional_glyphs(executable, key, fontgen):
    """Read a regional font by its code table; absent characters use authored b.

    Western/Japanese retail fonts have a code table ended by a zero sentinel
    (992 entries in Japan, 187 in the European releases), padded to four bytes
    and followed by one glyph of eleven packed row words per entry, with no
    width. Every glyph takes the USA advance from original-metrics.json, the
    one the build measured all text with: a regional twelve-pixel advance
    pushes every label past the box the build sized for it. The USA font uses
    79 explicit-width records. Button code semantics differ: 817E is cross
    outside the USA. No USA glyph, checksum or bitmap is needed for another
    region. Regional ink sits further right than the USA's (the European i
    and l in columns 3-5): it moves left into its USA cell (fit_cell), and a
    glyph wider than the cell allows takes the authored one.
    """
    import json
    from pathlib import Path
    metrics = json.loads(Path(fontgen.ORIGINAL_METRICS).read_text())
    codes, cells, usa_ink = metrics['codes'], metrics['cells'], metrics['ink']
    authored = fontgen.load_font_txt(fontgen.FONT_B)
    if key == 'us':
        code_data = struct.pack('<79H', *codes)
        offset = executable.find(code_data)
        if offset < 0 or executable.find(code_data, offset + 1) >= 0:
            raise ValueError('USA font code table is missing or ambiguous')
        # The glyph array follows the 158-byte code array and two alignment bytes.
        start = offset + 160
        stop = start + 79 * 24
        if stop > len(executable):
            raise ValueError('USA font glyph table is truncated')
        glyphs = executable[start:stop]
        if any(not 1 <= struct.unpack_from('<H', glyphs, i * 24 + 22)[0] <= 12 for i in range(79)):
            raise ValueError('invalid USA glyph widths')
        return glyphs, codes, dict(code_offset=offset, glyph_offset=start, missing=[])
    signature = struct.pack('<8H', 0x8141, 0x8142, 0x8145, 0x8146, 0x8148, 0x8149, 0x8158, 0x815b)
    offset = executable.find(signature)
    if offset < 0 or executable.find(signature, offset + 1) >= 0:
        raise ValueError('regional font code table is missing or ambiguous')
    if offset + 992 * 2 > len(executable):
        raise ValueError('regional font code table is truncated')
    regional = struct.unpack_from('<992H', executable, offset)
    # The final code is a mutable lookup sentinel (zero on the disc), never a source glyph.
    sentinel = regional.index(0) if 0 in regional else 991
    start = offset + ((sentinel + 1) * 2 + 3) // 4 * 4
    if start + (sentinel + 1) * 22 > len(executable):
        raise ValueError('regional font glyph table is truncated')
    lookup = {}
    for i, code in enumerate(regional[:sentinel]):
        lookup.setdefault(code, i)
    aliases = {0x81a2: 0x817e, 0x817e: 0x81a2}
    if key.startswith('jp'):
        # The Japanese font puts symbols and kana on the full-width lowercase codes (0x8281-0x829a) and a small
        # circle on the full stop (0x8142), not letters: those come from the authored font, as every other
        # glyph the player's font lacks.
        for code in (*range(0x8281, 0x829b), 0x8142):
            lookup.pop(code, None)
    else:
        # The European fonts draw corner brackets on 0x8175/0x8176 and a small circle on 0x8142, where the USA
        # font (and so our text) has the apostrophe, the double quote and the full stop. They have their own
        # apostrophe (0x8166) and full stop (0x8144); the double quote comes from the authored font.
        aliases.update({0x8175: 0x8166, 0x8142: 0x8144})
        lookup.pop(0x8176, None)
    # Authored letters standing in for regional ones sit on the regional baseline (row 10 in Europe, row 8 in
    # the authored font), measured on the player's own 'o' against the authored 'o'.
    drop = 0
    if 0x828f in lookup and 'o' in authored:
        regional_o = ink_box(glyph_rows(executable, start + lookup[0x828f] * 22))
        if regional_o:
            drop = max(0, regional_o[3] - ink_box([fontgen.row_word(row) for row in authored['o'][1]])[3])
    # The digits move together, so numbers keep their alignment: as far as the widest-placed digit needs.
    digit_shift = 0
    for i, code in enumerate(codes):
        if 0x824f <= code <= 0x8258 and code in lookup:
            box = ink_box(glyph_rows(executable, start + lookup[code] * 22))
            if box:
                digit_shift = max(digit_shift, box[2] - (cells[i] - 2))
    out, missing, moved = bytearray(), [], []
    for i, code in enumerate(codes):
        source_code = aliases.get(code, code)
        if source_code in lookup:
            rows = glyph_rows(executable, start + lookup[source_code] * 22)
            placed = fit_cell(rows, cells[i], digit_shift if 0x824f <= code <= 0x8258 else 0,
                            None if key.startswith('jp') else usa_ink[i])
            if placed is not None:
                if placed != rows:
                    moved.append(i)
                out.extend(struct.pack('<12H', *placed, cells[i]))
                continue
        # The player's font lacks the character, or its ink is wider than the cell the build measured the text
        # with (the next glyph would draw over it): the authored glyph, which fits every original cell.
        char = fontgen.code_char(code)
        if char == ' ':
            rows = ['.' * 12] * 11
        elif char in authored:
            rows = authored[char][1]
        else:
            raise ValueError(f'no authored fallback for {code:04X}')
        words = [fontgen.row_word(row) for row in rows]
        box = ink_box(words)
        if char.isalpha() and drop and box:
            down = min(drop, 10 - box[3])
            words = [0xffff] * down + words[:11 - down]
        out.extend(struct.pack('<12H', *words, cells[i]))
        missing.append(i)
    # The digits read from the disc must be ten distinct inked glyphs: a misplaced glyph table gives accents or blanks.
    digits = [bytes(out[i * 24:i * 24 + 22]) for i, code in enumerate(codes)
              if 0x824f <= code <= 0x8258 and i not in missing]
    if any(d == b'\xff' * 22 for d in digits) or len(set(digits)) != len(digits):
        raise ValueError('regional font digits are blank or repeated: the glyph table is not where it was expected')
    return bytes(out), codes, dict(code_offset=offset, glyph_offset=start, missing=missing, moved=moved)


def glyph_rows(executable, pos):
    return list(struct.unpack_from('<11H', executable, pos))


def ink_box(words):
    """(left, top, right, bottom) of a glyph's ink (a clear bit is ink, twelve columns), None when blank."""
    columns = [x for x in range(12) if any(not word & (0x8000 >> x) for word in words)]
    rows = [y for y, word in enumerate(words) if ~word & 0xfff0]
    return (columns[0], rows[0], columns[-1], rows[-1]) if columns else None


def shift_columns(words, shift):
    """The ink moved right by shift columns (left when negative); the columns it leaves are blank."""
    if not shift:
        return words
    if shift < 0:
        return [(word << -shift) & 0xffff | (1 << (4 - shift)) - 1 for word in words]
    keep = 0xfff0 >> shift & 0xfff0
    return [(word >> shift & keep) | (0xffff ^ keep) for word in words]


def fit_cell(words, cell, at_least=0, usa_ink=None):
    """A regional glyph in a USA cell. Its ink must end at least one column before the cell does, as every USA
    glyph's does, or the next glyph drawn over it hides it. Ink that fits stays where it is; ink further right
    moves left as far as needed (and at_least columns, never past the first). None when the ink is wider than
    the cell allows.

    usa_ink is the first and last column of the USA glyph's ink (original-metrics.json). The European capitals
    are two columns narrower than the USA's nine and sit at the cell's left edge, so the gap after one was two
    columns wider than the USA's ("H owdy"). A glyph narrower than the USA's by up to three columns (the
    capitals, the wider symbols) moves right by the difference, so its right edge is the USA's and the gap
    after it the same; a much narrower one (the I, a bare bar against the USA's serifs) is centred on the USA's
    ink; a glyph as wide as the USA's (the full stop, the comma, the colon) takes its columns. The small letters,
    whose ink is wider than the USA's, and the digits (at_least) are not moved."""
    box = ink_box(words)
    if box is None:
        return words
    left, _, right, _ = box
    width = right - left + 1
    if width > cell - 1:
        return None
    shift = min(left, max(at_least, left - (cell - 1 - width)))
    placed = shift_columns(words, -shift)
    if usa_ink and not at_least:
        usa_width = usa_ink[1] - usa_ink[0] + 1
        if width <= usa_width:
            gap = usa_width - width
            target = usa_ink[0] + (gap if gap <= 3 else gap // 2)
            move = min(target, cell - 1 - width) - (left - shift)
            if move > 0:
                placed = shift_columns(placed, move)
    return placed


def regional_tables(executable, key, fontgen):
    glyphs, codes, evidence = regional_glyphs(executable, key, fontgen)
    tables = generate(glyphs, codes, fontgen)
    if len(tables['LATIN_ROW_COUNTS']) > (MAX_BITS + 1) * 2:
        raise ValueError('regional Huffman code exceeds native decoder limit')
    return pad_tables(tables), evidence


def load_generator(tool_root=None):
    import importlib.util
    from pathlib import Path
    root = Path(tool_root) if tool_root else Path(__file__).resolve().parents[2]
    path = root / 'tools/fontgen.py'
    spec = importlib.util.spec_from_file_location('_dwpatch_regional_fontgen', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def native_layout(objects, target, fontgen):
    """Bind every generated array to this build's exact linker extent/USA bytes."""
    rows = []
    for obj in objects:
        name = obj['section'].removeprefix('.rodata.')
        if obj['source'] != 'src/main/font.c' or name not in CAPACITIES:
            continue
        if obj['length'] != CAPACITIES[name]:
            raise ValueError('native font capacities are stale; rebuild with tools/font/compact.py')
        rows.append([obj['offset'], name, obj['length']])
    if rows and {row[1] for row in rows} != set(CAPACITIES):
        raise ValueError('current linker map lacks a Latin font array')
    return sorted(rows)


def generated_tail(layout, original, key, tool_root=None):
    """Return arrays and their destination coordinates, with no stored pixels."""
    if len(layout) != len(CAPACITIES) or {row[1] for row in layout} != set(CAPACITIES):
        raise ValueError('incomplete regional font layout')
    end = 0
    for offset, name, size in layout:
        if type(offset) is not int or offset < end or size != CAPACITIES[name]:
            raise ValueError('invalid regional font layout')
        end = offset + size
    tables, _ = regional_tables(original, key, load_generator(tool_root))
    return b''.join(tables[name] for _, name, _ in layout)


def table_layout(recipes):
    result = []
    end = 0
    for recipe in recipes:
        start, size = recipe['offset'], recipe['size']
        if type(start) is not int or type(size) is not int or start < end or size <= 0:
            raise ValueError('invalid table object layout')
        inner_end = 0
        for inner, length in recipe['fields']:
            if type(inner) is not int or type(length) is not int or inner < inner_end or length <= 0 or inner + length > size:
                raise ValueError('invalid table payload fields')
            result.append([start + inner, length])
            inner_end = inner + length
        end = start + size
    return result


def table_tail(recipes, key, read_source, tool_root=None):
    table_layout(recipes)
    result = bytearray()
    for recipe in recipes:
        kind = recipe['kind']
        if kind == 'nulls':
            data = bytes(recipe['size'])
        elif kind in ('record', 'regional_header'):
            path, offset, digest = recipe['sources'][key]
            source = read_source(path)
            if __import__('hashlib').sha1(source).hexdigest() != digest or offset < 0 or offset + recipe['size'] > len(source):
                raise ValueError('table witness differs from pinned player file')
            data = bytearray(source[offset:offset + recipe['size']])
            for inner in recipe.get('zeros', []):
                if type(inner) is not int or inner % 4 or inner < 0 or inner + 4 > len(data):
                    raise ValueError('invalid generated zero word')
                data[inner:inner + 4] = bytes(4)
        elif kind == 'ui':
            data = ui_table(recipe, key, read_source, tool_root)
        elif kind == 'aura':
            data = aura_table(recipe, key, read_source, tool_root)
        elif kind == 'items':
            data = item_table(recipe, key, read_source, tool_root)
        elif kind == 'semantic':
            data = semantic_table(recipe['generator'], recipe['params'], tool_root)
            if len(data) != sum(size for _, size in recipe['fields']):
                raise ValueError('semantic table size differs from the native fields')
            result.extend(data)
            continue
        else:
            raise ValueError('unknown table payload generator')
        for offset, size in recipe['fields']:
            result.extend(data[offset:offset + size])
    return bytes(result)


def semantic_table(kind, params, tool_root=None):
    """Generate authored text/layouts and standard encodings from semantic inputs."""
    import importlib.util
    import json
    from pathlib import Path
    import sys
    root = Path(tool_root) if tool_root else Path(__file__).resolve().parents[2]

    def module(relative):
        path = root / relative
        spec = importlib.util.spec_from_file_location('_dwpatch_' + path.stem, path)
        value = importlib.util.module_from_spec(spec)
        # The existing bundled tools import both tools.* and top-level dws.
        for parent in (root, root / 'tools'):
            if str(parent) not in sys.path:
                sys.path.insert(0, str(parent))
        spec.loader.exec_module(value)
        return value

    if kind == 'legacy_technique_slots':
        if params:
            raise ValueError('legacy technique slots take no parameters')
        import csv
        result = bytearray()
        seen = set()
        path = root / 'docs/proposals/technique-coherence.csv'
        with path.open(newline='', encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                current = json.loads(row['current_slots_json'])
                desired = json.loads(row['option_a_slots_json'])
                if current == desired:
                    continue
                ident = int(row['id'])
                if (ident in seen or not 0 <= ident <= 0xffff or not isinstance(current, list)
                        or not 1 <= len(current) <= 16
                        or any(value is not None and (type(value) is not int or not 0 <= value <= 255)
                               for value in current)):
                    raise ValueError('invalid legacy technique slot record')
                seen.add(ident)
                moves = [255 if value is None else value for value in current]
                result.extend(struct.pack('<H16B', ident, *(moves + [255] * (16 - len(moves)))))
        if not result:
            raise ValueError('legacy technique slot records are missing')
        return bytes(result)
    if kind == 'care_hud_layout':
        if params:
            raise ValueError('care HUD layout takes no parameters')
        # Seven authored icon variants, packed into a 3-column texture grid;
        # the final tired icon occupies the preceding spare cell.
        cells = [(144 + 34 * (i % 3), 224 + 13 * (i // 3)) for i in range(6)] + [(110, 242)]
        positions = [(1, 72), (1, 72), (1, 86), (1, 86), (39, 65), (39, 79), (39, 93)]
        return bytes([u for u, v in cells] + [v for u, v in cells]
                     + [x for x, y in positions] + [y for x, y in positions])
    if kind == 'language_flags':
        return module('tools/localize/language_flags.py').payload(params[0])
    if kind == 'tournament_grade':
        letter, = params
        if not isinstance(letter, str) or len(letter) != 1 or not 'A' <= letter <= 'Z':
            raise ValueError('tournament grade must be one uppercase letter')
        return letter.encode('ascii') + b'\0'
    if kind == 'empty_sprite_names':
        rows, = params
        if rows not in (112, 116):
            raise ValueError('unexpected discarded sprite name table')
        return bytes(rows * 14)
    if kind == 'pitch':
        if params:
            raise ValueError('pitch formula takes no supplied bytes')
        return struct.pack('<200H', *(int(4096 * 2 ** (i / 192)) for i in range(193)), *([0] * 7))
    if kind == 'sound_index_limits':
        if params:
            raise ValueError('sound limits take no supplied bytes')
        # SOUND_MAX_FONTS/VBALL/VLALL/ESALL (include/dw/sound.h) and each file's stride
        return b''.join(struct.pack('<hh', cap, stride) for cap, stride in
                        ((254, 39), (384, 7), (64, 15), (32, 0)))
    if kind == 'muted_voices':
        if params:
            raise ValueError('muted voices take no supplied bytes')
        return bytes(16)
    if kind == 'cd_register':
        name, = params
        return struct.pack('<I', 0x1f800000 + CD_REGISTERS[name])
    if kind == 'sdk_layout':
        sdk, size, spans = params
        messages = json.loads((root / 'tools/patcher/sdk-messages.json').read_text())[sdk]
        out = bytearray(size)
        end = 0
        for at, n, index in spans:
            row = messages[index]
            if at < end or at+n > size or not row['size'] <= n <= row['size']+3:
                raise ValueError('SDK diagnostic layout exceeds its natural label')
            out[at:at+n] = (row['text'].encode() + b'\0').ljust(n, b'\0')
            end = at+n
        return bytes(out)
    if kind == 'sdk_messages':
        sdk, fields = params
        messages = json.loads((root / 'tools/patcher/sdk-messages.json').read_text())[sdk]
        out = bytearray()
        for index, size in fields:
            row = messages[index]
            if type(size) is not int or not row['size'] <= size <= row['size'] + 3:
                raise ValueError('SDK diagnostic padding differs from its slot')
            out.extend((row['text'].encode() + b'\0').ljust(size, b'\0'))
        return bytes(out)
    if kind == 'pointer_count':
        count, = params
        return struct.pack('<I', count)
    if kind == 'menu_picker':
        if params:
            raise ValueError('picker labels take no supplied bytes')
        return b'LANGUAGE - IDIOMA\0'.ljust(20, b'\0') + b'START\0'
    if kind == 'text_piece_origin':
        if params:
            raise ValueError('text origin takes no supplied bytes')
        # DRAW_STRING_PIECES: one piece at x=0, followed by PIECES_END.
        return struct.pack('<2H', 0, 0xffff)
    if kind == 'inventory_labels':
        language, = params
        bank = authored_bank(str(root), language)
        return b''.join(encode_bank(bank['text'][f'main.ITEM_MENU_LABELS.{i}'], bank).ljust(8, b'\0') for i in range(4))
    if kind == 'versus_mode':
        english, = params
        return struct.pack('<4h6B', 77 if english else 79, 14, 113 if english else 112, 9,
                           1, 48, 0, 77 if english else 79, 14, 5)
    if kind == 'keyboard_rollover':
        if params:
            raise ValueError('keyboard row map takes no supplied bytes')
        return struct.pack('<10H', *(0x8000 + i for i in (0, 0, 0, 1, 2, 3, 3, 4, 4)), 0)
    if kind == 'keyboard_boxes':
        english, = params
        return struct.pack('<18h', 14, 6, 48 if english else 52,
                           14, 34, 36, 14, 48, 36, 14, 62, 36 if english else 24,
                           14, 90, 48 if english else 52, 14, 118, 24)
    if kind == 'type_factors':
        if params:
            raise ValueError('type factors take no supplied bytes')
        rows = json.loads((root / 'content/tables/type-factors.json').read_text())['typeFactors']
        return bytes(value for row in rows for value in row)
    if kind == 'move_learn_chances':
        count, = params
        if type(count) is not int or not 1 <= count <= 98:
            raise ValueError('the technique grid has up to 98 learnable techniques')
        # MOVE_LEARN_CHANCES: three bytes per grid row; the grid is the 58 original techniques, then the new ones from 122
        out = bytearray()
        for grid in range(count):
            tech = grid if grid < 58 else grid - 58 + 122
            files = sorted((root / 'content/techniques').glob(f'{tech}-*.json'))
            if len(files) != 1:
                raise ValueError(f'technique {tech} has {len(files)} files')
            chances = json.loads(files[0].read_text())['learnChances']
            if len(chances) != 3:
                raise ValueError(f'technique {tech}: learnChances has three values')
            out.extend(chances)
        return bytes(out)
    if kind == 'tournament_schedule':
        if params:
            raise ValueError('the tournament schedule takes no supplied bytes')
        # TOURNAMENT_SCHEDULE: thirty six-byte rows, as tools/balance.py writes them.
        rows = json.loads((root / 'content/tables/tournaments.json').read_text())['tournaments']['schedule']
        if len(rows) != 30 or any(len(row) != 6 for row in rows):
            raise ValueError('the tournament schedule has thirty rows of six cups')
        return bytes(value for row in rows for value in row)
    if kind == 'battle_element_icons':
        if params:
            raise ValueError('the battle element icons take no supplied bytes')
        # BTL_, VS_ and STD_SPECIAL_ICON_UVS: the texture-page (u, v) of each element's command icon in BTLCOMND.
        # Elements 0..6 sit side by side on row 0xd0, 32 texels apart (each with its blink tile 16 texels right);
        # Darkness to Earth (7..11) are the cells tools/battle_icon_art.py draws (TECH_ROW_BATTLE_ICON_UVS).
        cells = [(32 * element, 0xd0) for element in range(7)]
        cells += [(223, 0xdb), (200, 0xee), (83, 0xf0), (115, 0xf0), (232, 0xee)]
        return bytes(value for cell in cells for value in cell)
    if kind == 'brain_techniques':
        count, = params
        if type(count) is not int or not 1 <= count <= len(ELEMENTS):
            raise ValueError('brains training lists one row per element')
        # TRN_D_8008F14C: eight technique ids per element, in the TYPE_FACTORS element order.
        techniques = json.loads((root / 'content/tables/brain-training.json').read_text())['brainTraining']['techniques']
        if any(len(techniques[element]) != 8 for element in ELEMENTS[:count]):
            raise ValueError('a brains training row has eight techniques')
        return bytes(value for element in ELEMENTS[:count] for value in techniques[element])
    if kind == 'technique_panel_lines':
        if params:
            raise ValueError('the technique panel frame takes no supplied bytes')
        # DIGIMON_MOVE_INFO_LINES_RIGHT: the right technique panel's frame, drawn
        # as six bevelled strokes of three one-pixel lines (dark, light, dark).
        # Each stroke: start, end, and the axis its three lines step along; the
        # middle line of the two inner corners starts one pixel earlier.
        strokes = (((46, 1), (132, 1), 'y', None),    # top edge
                   ((3, 5), (3, 21), 'x', None),      # left edge of the name tab
                   ((133, 5), (133, 92), 'x', None),  # right edge
                   ((7, 22), (133, 22), 'y', 'x'),    # under the name tab
                   ((49, 25), (49, 92), 'x', 'y'),    # left edge of the description
                   ((53, 93), (132, 93), 'y', None))  # bottom edge
        out = bytearray()
        for (x1, y1), (x2, y2), axis, corner in strokes:
            for i in range(3):
                dx, dy = (i, 0) if axis == 'x' else (0, i)
                sx = x1 + dx - (corner == 'x' and i == 1)
                sy = y1 + dy - (corner == 'y' and i == 1)
                out.extend(struct.pack('<4h2B', sx, sy, x2 + dx, y2 + dy, i == 1, 0))
        return bytes(out)
    if kind == 'card_shop_start':
        if params:
            raise ValueError('the card shop start takes no supplied bytes')
        # MOD_NEWGAME slots 14..19 (newGame.cardShopStart), 32-bit like every slot of that table.
        values = json.loads((root / 'content/tables/new-game.json').read_text())['newGame']['cardShopStart']
        if len(values) != 6:
            raise ValueError('the card shop starts from six script-state values')
        return struct.pack('<6i', *values)
    if kind == 'banner':
        language, = params
        if language in ('es', 'pt-br'):
            builder = module('tools/localize/textures/misc/build.py')
            seq = ([('L', 2), ('U', 2), ('T', 2), ('A', 1), ('e1', 0)] if language == 'pt-br' else
                   [('i1', 1), ('L', 2), ('U', 2), ('C', 2), ('H', 2), ('A', 1), ('e1', 0)])
            cells, width = builder.banner_layout(seq)
            x = -172 + (44 - width) // 2 * 8
            points = [[x + c * 8, -48 + r * 12] for c, r in cells]
            points += [points[-1]] * (155 - len(points))
        else:
            points = module('tools/localize/labels.py').battle_banner(language)['positions']
        return b''.join(struct.pack('<hh', *point) for point in points)
    if kind == 'sjis':
        if params:
            raise ValueError('encoding table takes no supplied bytes')
        chars = ' !"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~'
        punctuation = {' ': '　', '"': '”', "'": '’', '-': '−', '~': '￣', '.': '。',
                       '<': '〈', '>': '〉', '`': '‘'}
        out = bytearray()
        for char in chars:
            wide = punctuation.get(char, chr(ord(char) + 0xfee0))
            code = int.from_bytes(wide.encode('cp932'), 'big')
            out.extend(struct.pack('<HH', code, ord(char)))
        return bytes(out)
    if kind == 'save_ids':
        if params:
            raise ValueError('save labels take no supplied bytes')
        # Retain the original menu's spacing for slots seven and eight.
        return b''.join((f'{i:2}' + (' ' if i in (7, 8) else '')).encode().ljust(6, b'\0') for i in range(16))
    if kind == 'text':
        language, key, size = params
        bank = authored_bank(str(root), language)
        text = bank['text'][key]
        encoded = encode_bank(text, bank)
        if type(size) is not int or len(encoded) >= size:
            raise ValueError('authored table text exceeds its field')
        return (encoded + b'\0').ljust(size, b'\0')
    raise ValueError('unknown semantic table generator')


def encode_bank(text, bank):
    return b''.join(bytes.fromhex(bank['font'][char]) if char in bank['font'] else char.encode('cp932')
                    for char in text)


from functools import lru_cache


@lru_cache(maxsize=24)
def authored_bank(root, language):
    import importlib.util
    from pathlib import Path
    import sys
    root = Path(root)
    for parent in (root, root / 'tools'):
        if str(parent) not in sys.path:
            sys.path.insert(0, str(parent))
    spec = importlib.util.spec_from_file_location('_dwpatch_authored_bank', root / 'tools/localize/executable/bank.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if language not in ('en', 'es', 'pt-br', 'fr', 'de', 'it', 'ja', 'ca', 'zh-hans', 'id', 'zh-hant'):
        raise ValueError('unknown authored text language')
    return module.exe_bank('ours' if language == 'en' else language, exe_font='b')[0]


ITEM_NUMERIC_FIELDS = [('value', 'i'), ('meritValue', 'H'), ('sortingValue', 'h'),
                       ('itemColor', 'B'), ('droppable', 'B'), ('flags', 'H')]


@lru_cache(maxsize=4)
def item_content(root):
    import json
    from pathlib import Path
    return {row['id']: row for path in sorted((Path(root) / 'content/items').glob('*.json'))
            for row in [json.loads(path.read_text())]}


def item_table(recipe, key, read_source, tool_root=None):
    from pathlib import Path
    root = str(Path(tool_root) if tool_root else Path(__file__).resolve().parents[2])
    bank = authored_bank(root, recipe['language'])
    content = item_content(root)
    out = bytearray()
    for index in range(recipe['size'] // 32):     # the executable's ITEM_PARA rows (NUM_ITEMS)
        row = content.get(index)
        name = encode_bank(bank['text'][f'main.ITEM_NAMES.{index}'], bank) if row else b''
        if len(name) >= 20:
            raise ValueError('authored item name exceeds its record')
        out.extend(name.ljust(20, b'\0'))
        for field, fmt in ITEM_NUMERIC_FIELDS:
            out.extend(struct.pack('<' + fmt, row[field] if row else 0))
    return bytes(out)


def aura_table(recipe, key, read_source, tool_root=None):
    import json
    from pathlib import Path
    root = Path(tool_root) if tool_root else Path(__file__).resolve().parents[2]
    authored = json.loads((root / 'content/tables/effects.json').read_text())['auraTypes']
    if len(authored) != 129:
        raise ValueError('auraTypes requires 129 explicit JSON rows')
    fields = ('type', 'unk2', 'unk4', 'unk6', 'unk8', 'u')
    return b''.join(struct.pack('<6h', *(row[field] for field in fields)) for row in authored)


def ui_table(recipe, key, read_source=None, tool_root=None):
    """Regional menu geometry from explicit JSON, with authored text crops."""
    from pathlib import Path
    import json
    root = Path(tool_root) if tool_root else Path(__file__).resolve().parents[2]
    profiles = json.loads((root / 'tools/patcher/ui-sources.json').read_text())['objects']
    values = profiles[recipe['ui']]['values'][key]
    source = struct.pack('<' + 'h' * len(values), *values)
    name = recipe['ui']
    if name in ('MOVES_VIEW_SPRITES', 'AMOUNT_BOX_LAYOUT'):
        return source
    out = bytearray()
    if name == 'STATS_VIEW_TEXT':
        # DRAW_STRING_PIECES' seven stat-label slots: 12-pixel cells in rows
        # 3/4 of our shared text area. Two trailing slots are blank in USA code.
        cells = (4, 3, 3, 2, 2, 3, 3)
        columns = (6, 2, 10, 13, 15, 0, 3)
        for i, (width, column) in enumerate(zip(cells, columns)):
            out.extend(source[i*8:i*8+4])
            out.extend(struct.pack('<hBB', width*12, column*12, (4 if i < 5 else 3)*12))
        for i in range(7, 9):
            out.extend(source[i*8:i*8+4] if i*8+4 <= len(source) else bytes(4))
            out.extend(struct.pack('<hBB', 0, 0, 4*12))
    elif name == 'MOVES_VIEW_STRING_SPRITES':
        # Text-area slots shared by drawDigimonMovesText/drawMoveViewHelpStrings.
        # A disabled slot has width zero; the six help rows are 100 pixels wide.
        widths = (113+2, 223-113, 0, 12, 88-(-102), 0) + (100,)*6
        columns = (0, 113, 223, 0, 12, 84) + (0,)*6
        rows = (2, 2, 2, 3, 3, 4, 5, 6, 7, 8, 8, 9)
        for i, (width, column, row) in enumerate(zip(widths, columns, rows)):
            out.extend(source[i*8:i*8+4])
            out.extend(struct.pack('<hBB', width, column, row*12))
    else:
        raise ValueError('unknown regional UI table')
    if len(out) != recipe['size']:
        raise ValueError('regional UI table shape differs from native layout')
    return bytes(out)


# Named PlayStation MMIO registers, offsets from the I/O page. These are
# hardware addresses, independent of any game's inherited initializers.
CD_REGISTERS = dict(reg0=0x1800, reg1=0x1801, reg2=0x1802, reg3=0x1803,
                    c_003_HADR0=0x1800, c_003_HADR3=0x1803,
                    c_011_HADR0=0x1800, c_011_HADR3=0x1803, HADR2=0x1802,
                    com_delay=0x1020, COMMON_DELAY=0x1020, spu=0x1c00,
                    dv5_delay=0x1018, DEV5_DELAY=0x1018, bios_d_pcr=0x10f0,
                    Dma_PCR=0x10f0, Dma_ICR=0x10f4, Dma_CHCR1=0x1098, Dma_CHCR3=0x10b8,
                    d3_madr=0x10b0, d3_bcr=0x10b4)

# The element order of TYPE_FACTORS rows and of the brains training lists
# (tools/species.py ELEMENTS; the patcher does not import the build tools).
ELEMENTS = ('fire', 'battle', 'air', 'nature', 'ice', 'mech', 'filth', 'dark', 'light', 'water', 'weapon', 'earth')
