#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE's story for the launcher's pages, from the player's own game files (nothing ships).

  * loading tips: the game's loading screen hints (text bible, loading_hint_NNN), button symbols
    kept (the launcher writes them as the player's keys or buttons);
  * the timeline: the days of the outbreak as the Web of Intrigue counts them (WOI_EC1,
    WOI_EC_FINISHED_N: the day and how much of Manhattan is infected), the narration of each
    chapter's video (p1/movies/woi/woi_ecN.p3d: the subtitles) and the story missions by episode;
  * the Web of Intrigue: each target's name (WOI_NODE_N) and what its memory shows (the subtitles of
    p1/movies/woi/woi_node_NNN.p3d);
  * the bestiary: the port's own notes about the game's enemies (BESTIARY below, Russian and English);
  * the abilities: every power, move and upgrade of the upgrades menu with its description and
    buttons (Unlock_<id>_Name/_Desc/_Bttn: P powers, M moves, U body upgrades, A vehicles and weapons).

Everything is in the game's language (its text bible; the subtitles' first table). Written once to
<out>/lore.json and reused while the files stay the same.

    python scripts/launcher_lore.py <game dir> <out dir>
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_archive  # noqa: E402
import proto_prompts  # noqa: E402
import proto_presence  # noqa: E402

VERSION = 5
WOI = Path('p1') / 'movies' / 'woi'

# The bestiary: (id, name, danger 1-5, where, notes), the port's own words in Russian and English.
BESTIARY = [
    ('infected', ('Заражённые', 'Infected'), 1, 'zones',
     ('Горожане, которых переделал вирус Blacklight. Поодиночке слабы, но нападают толпами и не боятся ничего.',
      'Citizens the Blacklight virus has remade. Weak alone, but they come in crowds and fear nothing.')),
    ('evolved', ('Эволюционировавшие заражённые', 'Evolved Infected'), 2, 'zones',
     ('Заражённые, пережившие следующую стадию мутации: быстрее, крепче и бьют сильнее.',
      'Infected who survived the next stage of the mutation: faster, tougher, harder hitting.')),
    ('hunter', ('Охотник', 'Hunter'), 4, 'red',
     ('Огромные бойцы вируса, созданные охотиться на Алекса. Держатся стаями, а их удар сбивает с ног.',
      'Huge fighters the virus breeds to hunt Alex. They run in packs, and a blow knocks you down.')),
    ('leader', ('Лидер Охотников', 'Hunter Leader'), 5, 'red',
     ('Вожак стаи Охотников. Пока он жив, стая держится вместе; поглотив его, можно узнать новое.',
      'The pack\'s leader. While it lives the pack holds together; consuming it teaches something new.')),
    ('hive', ('Улей', 'Hive'), 3, 'red',
     ('Гнёзда заражённых в зданиях: из них выходят новые чудовища, пока улей не разрушен изнутри.',
      'Nests in the buildings: new monsters keep coming out until the hive is destroyed from inside.')),
    ('tower', ('Заражённая водонапорная башня', 'Infected Water Tower'), 3, 'red',
     ('Водонапорные башни, в которых вызревают Охотники. Если успеть разбить их до вылупления — стаей меньше.',
      'Water towers where Hunters grow. Smash one before it hatches and there is one pack fewer.')),
    ('marine', ('Морская пехота', 'Marines'), 1, 'everywhere',
     ('Морская пехота на карантине Манхэттена. Многочисленны, хорошо вооружены и быстро зовут подкрепление.',
      'The Marines holding the Manhattan quarantine. Many, well armed, quick to call for backup.')),
    ('blackwatch', ('Пехотинец «Чёрной стражи»', 'Blackwatch Trooper'), 2, 'everywhere',
     ('Бойцы «Чёрной стражи»: подразделение, которое скрывает правду о вирусе. Опознают Алекса быстрее морпехов.',
      'Blackwatch troopers, the unit that hides the truth about the virus. They spot Alex faster than Marines.')),
    ('commander', ('Командир', 'Commander'), 2, 'bases',
     ('Офицеры, которые командуют базами и вызывают удары. Поглотив командира, можно пройти на базу.',
      'Officers who run the bases and call in strikes. Consume one and the base lets you in.')),
    ('scientist', ('Учёный «Чёрной стражи»', 'Blackwatch Scientist'), 1, 'bases',
     ('Учёные «Чёрной стражи», работающие с вирусом. Знают больше, чем говорят.',
      'Blackwatch scientists who work on the virus. They know more than they say.')),
    ('supersoldier', ('Суперсолдат', 'Supersoldier'), 5, 'late',
     ('Солдаты «Чёрной стражи», получившие часть способностей вируса. Почти такие же сильные, как Алекс.',
      'Blackwatch soldiers given some of the virus\'s powers. Nearly as strong as Alex himself.')),
    ('strike', ('Ударная группа', 'Strike Team'), 3, 'everywhere',
     ('Отряд, который присылают, когда Алекса раскрыли. Приходит с вертолётами и знает, кого ищет.',
      'The team sent once Alex is spotted. It comes with helicopters and knows whom it is looking for.')),
    ('sniffer', ('Вирусный датчик', 'Viral Detector'), 2, 'bases',
     ('Вирусные датчики у баз: замечают Алекса даже под чужой личиной.',
      'Viral detectors at the bases: they see Alex even under a borrowed face.')),
    ('tank', ('Танк и БТР', 'Tank and APC'), 3, 'everywhere',
     ('Танки и бронетранспортёры. Опасны издали, но их можно угнать и обратить против хозяев.',
      'Tanks and APCs. Deadly at range, but they can be hijacked and turned on their owners.')),
    ('thermobaric', ('Термобарический танк', 'Thermobaric Tank'), 4, 'late',
     ('Термобарический танк: выжигает целые кварталы. Лучше угнать его, чем стоять у него на пути.',
      'The thermobaric tank burns down whole blocks. Better to hijack it than to stand in its way.')),
    ('helicopter', ('Вертолёт', 'Helicopter'), 3, 'everywhere',
     ('Ударные и транспортные вертолёты. Достают с воздуха, но угнанный вертолёт — лучшее оружие в городе.',
      'Gunships and transports. They reach you from the air, but a stolen one is the best weapon in town.')),
    ('uav', ('Беспилотник', 'UAV'), 1, 'everywhere',
     ('Беспилотники-наблюдатели: поднимают тревогу, если увидят Алекса за делом.',
      'Watching drones: they raise the alarm if they catch Alex at work.')),
]
PLACES = {  # where: (Russian, English)
    'zones': ('Заражённые районы', 'Infected zones'), 'red': ('Красная зона', 'Red zone'),
    'everywhere': ('Весь Манхэттен', 'All of Manhattan'), 'bases': ('Военные базы', 'Military bases'),
    'late': ('Вторая половина игры', 'The second half of the game'),
}


def first_table(package):
    """{key: text} of a package's first text bible (the game's own language: a dump keeps its
    language's text in the first, 'english', slot)."""
    for table in all_tables(package):
        return table
    return {}


def all_tables(package):
    """{key: text} of each text bible of a package, in their order."""
    for cid, pos, header, total in proto_prompts.chunks(package, 12, len(package)):
        if cid != proto_prompts.TEXT_BIBLE:
            continue
        one = struct.pack('<III', 0xFF443350, 12, 12 + total)  # a package holding just this chunk
        try:
            yield proto_presence.strings(one + package[pos:pos + total])
        except (struct.error, IndexError, StopIteration, ValueError):
            continue


def timed_package(data):
    """A video's subtitles in their order (keys woiNNN_001, _002...): [(text, start, end)], the times
    in seconds from the package's engine::FmvSubtitleManager block (its META list: each key with
    two floats), None where it has none."""
    if not data:
        return []
    table = first_table(data)
    times = {}
    at = data.find(b'META')
    if at >= 0 and at + 8 <= len(data):
        pos, count = at + 8, struct.unpack_from('<I', data, at + 4)[0]
        for _ in range(min(count, 256)):
            if pos + 4 > len(data):
                break
            n = struct.unpack_from('<I', data, pos)[0]
            if n > 128 or pos + 4 + n + 8 > len(data):
                break
            key = data[pos + 4:pos + 4 + n].decode('latin-1')
            t0, t1 = struct.unpack_from('<ff', data, pos + 4 + n)
            times[key] = (round(t0, 2), round(t1, 2))
            pos += 4 + n + 8
    return [(' '.join(table[k].split()), *(times.get(k) or (None, None))) for k in sorted(table) if table[k].strip()]


def timed_subtitles(path):
    try:
        return timed_package(Path(path).read_bytes())
    except OSError:
        return []


def subtitles(path):
    """A video's subtitles, line by line in their order."""
    return [text for text, _, _ in timed_subtitles(path)]


def times(path):
    """[[start, end]] of a video's subtitles, in subtitles()' order."""
    return [[t0, t1] for _, t0, t1 in timed_subtitles(path)]


def _key(game):
    hud = Path(game) / proto_prompts.HUD
    files = sorted([*hud.glob('*textbible*.p3d.rz'), *(Path(game) / WOI).glob('*.p3d'), *(Path(game) / WOI).glob('*.bik'),
                    *proto_archive.archives(game)])
    stats = [(p.name, p.stat().st_size, int(p.stat().st_mtime)) for p in files if p.is_file()]
    return hashlib.sha256(json.dumps({'v': VERSION, 'game': str(game), 'files': stats}).encode()).hexdigest()


def _day(text):
    """'18-Й ДЕНЬ ПОСЛЕ ЗАРАЖЕНИЯ' / 'DAY 18' -> 18; the infected share ('ЗАРАЖЕНО 49%') or None."""
    m = re.search(r'(\d+)', text)
    pct = re.search(r'(\d+)\s*%', text)
    return (int(m.group(1)) if m else None), (int(pct.group(1)) if pct else None)


FOREIGN = {'OUI', 'SÍ', 'SÌ', 'JA', 'SI'}  # the other languages' "YES": not the dump's own slot


def _useful(table):
    return any(k.startswith('loading_hint_') for k in table) or 'WOI_EC1' in table or 'WOI_NODE_1' in table


def text_table(game, log=print):
    """The game's text in its own language and where it was found: the loose text bible
    (p1/art/hud/textbible_english.p3d.rz), the front end's (fe_textbible.p3d.rz: every language,
    the dump's own first) or, for dumps that keep p1 in archives, the text bibles in p1/*.rcf."""
    hud = Path(game) / proto_prompts.HUD
    for name in ('textbible_english.p3d.rz', 'fe_textbible.p3d.rz'):
        path = hud / name
        if path.is_file():
            try:
                table = first_table(proto_prompts.read_rz(path))
                if _useful(table):
                    return table, name
            except (OSError, ValueError, zlib.error) as error:
                log(f'launcher lore: {name}: {error}')
    best, where = {}, ''
    for m in proto_archive.members(game):
        if m.kind != 'p3d' or m.chunk != proto_prompts.TEXT_BIBLE or m.length > 16 << 20:
            continue
        tables = list(all_tables(m.read()))
        if not tables or not _useful(tables[0]):
            continue
        own = tables[0].get('YES', '').strip().upper() not in FOREIGN
        rank = (own, len(tables) > 1, len(tables[0]))
        if not best or rank > best[0]:
            best, where = (rank, tables[0]), f'{m.archive.name}@{m.offset:#x}'
    return (best[1], where) if best else ({}, '')


SUB_KEY = re.compile(r'woi(?:(ec)(\d+)|(\d{3}))_\d+$')


def _film_id(table):
    """('ec', N) or ('node', N) from a subtitles package's keys, or None."""
    for k in table:
        m = SUB_KEY.match(k)
        if m:
            return ('ec', int(m.group(2))) if m.group(1) else ('node', int(m.group(3)))
    return None


def films(game, log=print):
    """({('node'|'ec', N): subtitles package bytes}, {id: film source}, [every film source]).
    Loose: p1/movies/woi/woi_node_NNN.p3d/.bik, woi_ecN.p3d/.bik (the source is the path).
    Archives: the subtitle packages are known by their keys (woiNNN_001, woiecN_01), the films are
    Bink members; a film is its package's neighbour in the archive (the files were packed in their
    names' order: woi_node_001.bik, woi_node_001.p3d ...), if it is long enough for the subtitles.
    The source is then "<archive>|<offset>|<length>"."""
    subs, srcs, every = {}, {}, []
    woi = Path(game) / WOI
    if woi.is_dir():
        for path in woi.iterdir():
            m = re.fullmatch(r'woi_(?:node_(\d+)|ec(\d+))\.(p3d|bik)', path.name, re.I)
            if not m:
                continue
            ident = ('node', int(m.group(1))) if m.group(1) else ('ec', int(m.group(2)))
            if m.group(3).lower() == 'bik':
                srcs[ident] = str(path)
                every.append(str(path))
            else:
                try:
                    subs[ident] = path.read_bytes()
                except OSError:
                    pass
    if srcs:
        return subs, srcs, sorted(every)
    members = [m for m in proto_archive.members(game) if m.kind in ('p3d', 'bink')]
    found = []  # (index, id, last subtitle's end)
    for i, m in enumerate(members):
        if m.kind == 'bink':
            every.append(m.source())
            continue
        if m.chunk != proto_prompts.TEXT_BIBLE or m.length > 1 << 20:
            continue
        data = m.read()
        ident = _film_id(first_table(data))
        if ident and ident not in subs:
            subs[ident] = data
            found.append((i, ident, max([t1 for _, _, t1 in timed_package(data) if t1] or [0])))

    def neighbour(i, step):
        j = i + step
        if 0 <= j < len(members) and members[j].kind == 'bink' and members[j].archive == members[i].archive:
            return members[j]
        return None
    # Which side a film sits on (before its subtitles when packed by name: .bik < .p3d): the side most have.
    step = -1 if sum(1 for i, _, _ in found if neighbour(i, -1)) >= sum(1 for i, _, _ in found if neighbour(i, 1)) else 1
    used = set()
    for i, ident, last in found:
        film = neighbour(i, step)
        seconds = proto_archive.bink_seconds(film.read(64)) if film else 0
        if film and seconds and seconds + 1 >= last:
            srcs[ident] = film.source()
            used.add(film.source())
    # Packed some other way (the films apart from their subtitles): the film whose length fits the
    # subtitles best, if no other fits nearly as well.
    lengths = {m.source(): proto_archive.bink_seconds(m.read(64)) for m in members if m.kind == 'bink' and m.source() not in used}
    for i, ident, last in found:
        if ident in srcs or last <= 0:
            continue
        fits = sorted((sec - last, src) for src, sec in lengths.items() if src not in used and last - 0.5 <= sec <= last + 20)
        if fits and (len(fits) == 1 or fits[1][0] - fits[0][0] > 0.75):
            srcs[ident] = fits[0][1]
            used.add(fits[0][1])
    if every:
        log(f'launcher lore: {len(every)} films in the archives, {len(srcs)} matched with their subtitles')
    return subs, srcs, every


def generate(game, out, log=print):
    out = Path(out)
    stamp = out / 'lore.json'
    key = _key(game)
    try:
        cached = json.loads(stamp.read_text(encoding='utf-8'))
        if cached.get('key') == key:
            return cached
    except (OSError, ValueError):
        pass
    result = {'key': key, 'hints': [], 'days': [], 'episodes': [], 'woi': [], 'bestiary': [], 'powers': [],
              'films': {}, 'wallFilms': [], 'source': '', 'problems': []}

    def problem(what, error):
        result['problems'].append(f'{what}: {type(error).__name__}: {error}')
        log(f'launcher lore: {what}: {error}')

    # The bestiary is the port's own: always there.
    for ident, name, danger, where, notes in BESTIARY:
        result['bestiary'].append({'id': ident, 'name': name[0], 'nameEn': name[1], 'danger': danger,
                                   'where': PLACES[where][0], 'whereEn': PLACES[where][1], 'note': notes[0], 'noteEn': notes[1]})
    try:
        table, result['source'] = text_table(game, log)
    except Exception as error:  # noqa: BLE001 - one part failing leaves the others
        table = {}
        problem('text', error)
    try:
        subs, srcs, every = films(game, log)
    except Exception as error:  # noqa: BLE001
        subs, srcs, every = {}, {}, []
        problem('films', error)
    name_of = {ident: (f'woi_node_{ident[1]:03d}' if ident[0] == 'node' else f'woi_ec{ident[1]}') for ident in srcs}
    result['films'] = {name_of[i]: s for i, s in srcs.items()}
    result['wallFilms'] = every

    def story(ident):
        rows = timed_package(subs.get(ident, b''))
        return [t for t, _, _ in rows], [[a, b] for _, a, b in rows], name_of.get(ident, '')

    if not table:
        log('launcher lore: no text bible (loose or in p1/*.rcf)')
    ru = table.get('YES', '').strip().upper() == 'ДА' or any('Ѐ' <= c <= 'ӿ' for c in table.get('WOI_EC1', ''))
    result['ru'] = ru
    try:  # Loading tips, in their numbers' order.
        hints = sorted((k for k in table if re.fullmatch(r'loading_hint_\d+', k)), key=lambda k: int(k.rsplit('_', 1)[1]))
        result['hints'] = [' '.join(table[k].split()) for k in hints if table[k].strip()]
    except Exception as error:  # noqa: BLE001
        problem('tips', error)
    days = []
    try:  # The days: the opening (WOI_EC1) and each chapter's end (WOI_EC_FINISHED_N), with chapter N+1's narration.
        first = table.get('WOI_EC1', '')
        if first:
            d, _ = _day(first)
            lines, tt, video = story(('ec', 1))
            days.append({'chapter': 0, 'day': d, 'title': ' '.join(first.split()), 'infected': None,
                         'story': lines, 'storyTimes': tt, 'video': video})
        for n in range(1, 20):
            text = table.get(f'WOI_EC_FINISHED_{n}')
            if not text:
                continue
            lines_ = [ln.strip() for ln in text.split('\n') if ln.strip()]
            d, pct = _day(text)
            lines, tt, video = story(('ec', n + 1))
            days.append({'chapter': n, 'day': d, 'title': lines_[0].rstrip(':') if lines_ else '',
                         'detail': ' '.join(lines_[1:]), 'infected': pct, 'story': lines, 'storyTimes': tt, 'video': video})
    except Exception as error:  # noqa: BLE001
        problem('days', error)
    result['days'] = days
    try:  # Episodes and their missions (the database's order).
        missions = proto_presence.names(table)
        episodes = {}
        for ident in sorted(missions):
            episodes.setdefault(int(ident[1:3]), []).append({'id': ident, 'name': missions[ident]})
        result['episodes'] = [{'episode': e, 'missions': m} for e, m in sorted(episodes.items())]
    except Exception as error:  # noqa: BLE001
        problem('missions', error)
    nodes = []
    try:  # The Web of Intrigue (a target without a name in the text still has its film).
        named = {int(m.group(1)): ' '.join(table[k].split()) for k in table
                 for m in [re.fullmatch(r'WOI_NODE_(\d+)', k)] if m and table[k].strip()}
        ids = set(named) or {i[1] for i in subs if i[0] == 'node'} | {i[1] for i in srcs if i[0] == 'node'}
        for n in sorted(ids):
            lines, tt, video = story(('node', n))
            nodes.append({'id': n, 'name': named.get(n, f'#{n:03d}'), 'memory': lines, 'memoryTimes': tt, 'video': video})
    except Exception as error:  # noqa: BLE001
        problem('Web of Intrigue', error)
    result['woi'] = nodes
    try:  # The abilities, in the upgrades menu's groups and order.
        ids = sorted({m.group(1) + m.group(2) for k in table for m in [re.fullmatch(r'Unlock_([PMUA])(\d+)_Name', k)] if m},
                     key=lambda i: ('PMUA'.index(i[0]), int(i[1:])))
        for ident in ids:
            name = ' '.join(table.get(f'Unlock_{ident}_Name', '').split())
            if name:
                result['powers'].append({'id': ident, 'group': ident[0], 'name': name,
                                         'detail': ' '.join(table.get(f'Unlock_{ident}_Desc', '').split()),
                                         'buttons': ' '.join(table.get(f'Unlock_{ident}_Bttn', '').split())})
    except Exception as error:  # noqa: BLE001
        problem('abilities', error)
    out.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    try:
        report(game, out, result, every)
    except Exception as error:  # noqa: BLE001 - a report is not worth failing for
        log(f'launcher lore: report: {error}')
    log(f'launcher lore: text from {result["source"] or "nowhere"}: {len(result["hints"])} tips, {len(days)} days, '
        f'{len(nodes)} Web of Intrigue targets, {len(result["powers"])} abilities, {len(result["films"])} films '
        f'({len(every)} for the wallpaper)')
    return result


def report(game, out, result, every):
    """out/diagnostics.txt: what the launcher found in the game folder (to send when something is
    missing; no game data in it, only counts and file names)."""
    game = Path(game)
    lines = [f'game folder: {game}', f'lore version {VERSION}']
    hud, woi = game / proto_prompts.HUD, game / WOI
    lines.append(f'loose p1/art/hud: {"yes" if hud.is_dir() else "no"}; text bibles: {[p.name for p in sorted(hud.glob("*textbible*"))] if hud.is_dir() else []}')
    lines.append(f'loose p1/movies/woi: {"yes, %d files" % len(list(woi.iterdir())) if woi.is_dir() else "no"}')
    audio = game / 'p1' / 'audio'
    lines.append(f'loose p1/audio: {"yes" if (audio / "boot_strap.p3d").is_file() else "no"}')
    for path in proto_archive.archives(game):
        kinds = {}
        ms = [m for m in proto_archive.members(game) if m.archive == path]
        for m in ms:
            k = (m.kind or '?') + ('/rz' if m.packed else '')
            kinds[k] = kinds.get(k, 0) + 1
        lines.append(f'archive {path.name}: {path.stat().st_size >> 20} MB, {len(ms)} members {dict(sorted(kinds.items()))}')
        try:
            lines.append(f'  {proto_archive.describe(path)}')
        except OSError as error:
            lines.append(f'  {error}')
    if not proto_archive.archives(game):
        lines.append('archives p1/*.rcf: none')
    lines.append(f'text from: {result.get("source") or "nowhere"}; tips {len(result["hints"])}, days {len(result["days"])}, '
                 f'Web of Intrigue {len(result["woi"])}, abilities {len(result["powers"])}')
    lines.append(f'films matched with subtitles: {len(result["films"])}; films for the wallpaper: {len(every)}')
    for k, v in list(result['films'].items())[:5]:
        lines.append(f'  {k}: {v}')
    try:
        import launcher_audio
        banks = launcher_audio.archive_banks(game) if launcher_audio._archived(game) else {}
        tracks = launcher_audio.soundtrack(game)
        lines.append(f'sound banks in archives: {len(banks)}; soundtrack tracks: {len(tracks)}; boot_strap: {"yes" if "air_brake" in banks else "loose" if (audio / "boot_strap.p3d").is_file() else "no"}')
    except Exception as error:  # noqa: BLE001
        lines.append(f'sound: {type(error).__name__}: {error}')
    for problem in result.get('problems', []):
        lines.append(f'problem: {problem}')
    (Path(out) / 'diagnostics.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def readable_hints(hints, symbols):
    """The tips with each button symbol replaced ({symbol: text}); symbols without one dropped."""
    out = []
    for h in hints:
        for symbol, text in symbols.items():
            h = h.replace(symbol, text)
        out.append(re.sub(r'\s+', ' ', h).strip())
    return out


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    r = generate(sys.argv[1], sys.argv[2])
    print(json.dumps({k: (v[:3] if isinstance(v, list) else v) for k, v in r.items()}, ensure_ascii=False, indent=1)[:4000])
