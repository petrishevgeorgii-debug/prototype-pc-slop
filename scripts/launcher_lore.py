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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_prompts  # noqa: E402
import proto_presence  # noqa: E402

VERSION = 3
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
    for cid, pos, header, total in proto_prompts.chunks(package, 12, len(package)):
        if cid != proto_prompts.TEXT_BIBLE:
            continue
        chunk = package[pos:pos + total]
        one = struct.pack('<III', 0xFF443350, 12, 12 + total)  # a package holding just this chunk
        return proto_presence.strings(one + chunk)
    return {}


def timed_subtitles(path):
    """A video's subtitles in their order (keys woiNNN_001, _002...): [(text, start, end)], the times
    in seconds from the package's engine::FmvSubtitleManager block (its META list: each key with
    two floats), None where it has none."""
    try:
        data = Path(path).read_bytes()
    except OSError:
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


def subtitles(path):
    """A video's subtitles, line by line in their order."""
    return [text for text, _, _ in timed_subtitles(path)]


def times(path):
    """[[start, end]] of a video's subtitles, in subtitles()' order."""
    return [[t0, t1] for _, t0, t1 in timed_subtitles(path)]


def _key(game):
    hud = Path(game) / proto_prompts.HUD
    files = sorted([*hud.glob('textbible_*.p3d.rz'), *(Path(game) / WOI).glob('*.p3d')])
    stats = [(p.name, p.stat().st_size, int(p.stat().st_mtime)) for p in files if p.is_file()]
    return hashlib.sha256(json.dumps({'v': VERSION, 'game': str(game), 'files': stats}).encode()).hexdigest()


def _day(text):
    """'18-Й ДЕНЬ ПОСЛЕ ЗАРАЖЕНИЯ' / 'DAY 18' -> 18; the infected share ('ЗАРАЖЕНО 49%') or None."""
    m = re.search(r'(\d+)', text)
    pct = re.search(r'(\d+)\s*%', text)
    return (int(m.group(1)) if m else None), (int(pct.group(1)) if pct else None)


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
    result = {'key': key, 'hints': [], 'days': [], 'episodes': [], 'woi': [], 'bestiary': [], 'powers': []}
    table = {}
    for _, data in proto_presence.loose_tables(game, 1):
        table = proto_presence.strings(data)
        break
    if not table:
        log('launcher lore: no text bible')
        return result
    ru = table.get('YES', '').strip().upper() == 'ДА' or any('Ѐ' <= c <= 'ӿ' for c in table.get('WOI_EC1', ''))
    result['ru'] = ru
    # Loading tips, in their numbers' order.
    hints = sorted((k for k in table if re.fullmatch(r'loading_hint_\d+', k)), key=lambda k: int(k.rsplit('_', 1)[1]))
    result['hints'] = [' '.join(table[k].split()) for k in hints if table[k].strip()]
    # The days: the opening (WOI_EC1) and each chapter's end (WOI_EC_FINISHED_N), with the narration
    # of chapter N's video.
    woi = Path(game) / WOI
    days = []
    first = table.get('WOI_EC1', '')
    if first:
        d, _ = _day(first)
        days.append({'chapter': 0, 'day': d, 'title': ' '.join(first.split()), 'infected': None,
                     'story': subtitles(woi / 'woi_ec1.p3d'), 'storyTimes': times(woi / 'woi_ec1.p3d'),
                     'video': 'woi_ec1' if (woi / 'woi_ec1.bik').is_file() else ''})
    for n in range(1, 20):
        text = table.get(f'WOI_EC_FINISHED_{n}')
        if not text:
            continue
        lines = [ln.strip() for ln in text.split('\n') if ln.strip()]
        d, pct = _day(text)
        days.append({'chapter': n, 'day': d, 'title': lines[0].rstrip(':') if lines else '',
                     'detail': ' '.join(lines[1:]), 'infected': pct,
                     'story': subtitles(woi / f'woi_ec{n + 1}.p3d') if (woi / f'woi_ec{n + 1}.p3d').is_file() else [],
                     'storyTimes': times(woi / f'woi_ec{n + 1}.p3d'),
                     'video': f'woi_ec{n + 1}' if (woi / f'woi_ec{n + 1}.bik').is_file() else ''})
    result['days'] = days
    # Episodes and their missions (the database's order).
    missions = proto_presence.names(table)
    episodes = {}
    for ident in sorted(missions):
        episodes.setdefault(int(ident[1:3]), []).append({'id': ident, 'name': missions[ident]})
    result['episodes'] = [{'episode': e, 'missions': m} for e, m in sorted(episodes.items())]
    # The Web of Intrigue.
    nodes = []
    for k in table:
        m = re.fullmatch(r'WOI_NODE_(\d+)', k)
        if m and table[k].strip():
            n = int(m.group(1))
            video = woi / f'woi_node_{n:03d}.p3d'
            nodes.append({'id': n, 'name': ' '.join(table[k].split()), 'memory': subtitles(video) if video.is_file() else [],
                          'memoryTimes': times(video) if video.is_file() else [],
                          'video': video.stem if video.with_suffix('.bik').is_file() else ''})
    result['woi'] = sorted(nodes, key=lambda x: x['id'])
    # The bestiary.
    for ident, name, danger, where, notes in BESTIARY:
        result['bestiary'].append({'id': ident, 'name': name[0], 'nameEn': name[1], 'danger': danger,
                                   'where': PLACES[where][0], 'whereEn': PLACES[where][1], 'note': notes[0], 'noteEn': notes[1]})
    # The abilities, in the upgrades menu's groups and order.
    ids = sorted({m.group(1) + m.group(2) for k in table for m in [re.fullmatch(r'Unlock_([PMUA])(\d+)_Name', k)] if m},
                 key=lambda i: ('PMUA'.index(i[0]), int(i[1:])))
    for ident in ids:
        name = ' '.join(table.get(f'Unlock_{ident}_Name', '').split())
        if not name:
            continue
        result['powers'].append({'id': ident, 'group': ident[0], 'name': name,
                                 'detail': ' '.join(table.get(f'Unlock_{ident}_Desc', '').split()),
                                 'buttons': ' '.join(table.get(f'Unlock_{ident}_Bttn', '').split())})
    out.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    log(f'launcher lore: {len(result["hints"])} tips, {len(days)} days, {len(nodes)} Web of Intrigue targets, '
        f'{len(result["powers"])} abilities')
    return result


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
