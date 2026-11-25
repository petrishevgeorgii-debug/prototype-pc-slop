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

VERSION = 6
WOI = Path('p1') / 'movies' / 'woi'

# The bestiary: (id, name, danger 1-5, where, notes, how to fight it, traits), the port's own words
# in Russian and English. Traits: 'consume' (Alex can consume it), 'hijack' (he can take it over),
# 'disguise' (it sees through a disguise), 'boss'. Its picture is a tip card of the game's
# (scripts/launcher_art.py, BEAST_PICTURES), made from the player's files.
BESTIARY = [
    ('infected', ('Заражённые', 'Infected'), 1, 'zones',
     ('Горожане, которых переделал вирус Blacklight. Поодиночке слабы, но нападают толпами, лезут по стенам '
      'и не боятся ничего. Чем больше в районе ульев, тем гуще их толпы.',
      'Citizens the Blacklight virus has remade. Weak alone, but they come in crowds, climb walls and fear '
      'nothing. The more hives a district has, the thicker the crowds.'),
     ('Широкие удары когтями и хлыстом раскидывают толпу. Поглощайте заражённых, чтобы лечиться прямо в бою, '
      'но не стойте на месте: толпа быстро окружает.',
      'Wide swings of the claws and the whipfist scatter a crowd. Consume the infected to heal mid-fight, '
      'but keep moving: a crowd surrounds you fast.'),
     ('consume',)),
    ('evolved', ('Эволюционировавшие заражённые', 'Evolved Infected'), 2, 'zones',
     ('Заражённые, пережившие следующую стадию мутации: быстрее, крепче и бьют сильнее. Держатся рядом с '
      'ульями и защищают их.',
      'Infected who survived the next stage of the mutation: faster, tougher, harder hitting. They keep close '
      'to the hives and guard them.'),
     ('Клинок и когти режут их быстрее кулаков. Атакуйте в прыжке и сразу уходите, пока их не стало больше.',
      'The blade and the claws cut them down faster than fists. Strike from a jump and get out before more come.'),
     ('consume',)),
    ('hunter', ('Охотник', 'Hunter'), 4, 'red',
     ('Огромные бойцы вируса, созданные охотиться на Алекса. Держатся стаями, прыгают с крыш, а их удар '
      'сбивает с ног. Ульи и водонапорные башни выводят новых.',
      'Huge fighters the virus breeds to hunt Alex. They run in packs, leap from rooftops, and a blow knocks '
      'you down. Hives and water towers breed new ones.'),
     ('Не дайте стае окружить себя: уклоняйтесь от прыжков и отвечайте молотом или клинком. Оглушённого '
      'Охотника можно схватить и поглотить. Военные охотно помогут, если привести стаю к ним.',
      'Do not let the pack surround you: dodge the leaps and answer with the hammerfist or the blade. A stunned '
      'Hunter can be grabbed and consumed. The military gladly helps if you lead the pack to them.'),
     ('consume',)),
    ('leader', ('Лидер Охотников', 'Hunter Leader'), 5, 'red',
     ('Вожак стаи, крупнее и живучее остальных. Пока он жив, стая держится вместе и нападает слаженно.',
      'The pack\'s leader, bigger and harder to kill than the rest. While it lives, the pack holds together '
      'and attacks as one.'),
     ('Выманите его к военным: танки и вертолёты возьмут часть работы на себя. Добивайте девастатором, '
      'а поглощённый лидер учит Алекса новому.',
      'Lure it to the military: tanks and helicopters take part of the job. Finish it with a devastator; '
      'a consumed leader teaches Alex something new.'),
     ('consume',)),
    ('hive', ('Улей', 'Hive'), 3, 'red',
     ('Здания, захваченные вирусом изнутри. Из них идут новые заражённые и Охотники, пока улей стоит; '
      'вокруг каждого район краснеет на карте.',
      'Buildings the virus has taken from inside. New infected and Hunters keep coming out while the hive '
      'stands; the district around it turns red on the map.'),
     ('Ракеты угнанного вертолёта или гранатомёт: прицельтесь в улей и не прекращайте огонь. Разрушенный '
      'улей на время успокаивает весь район.',
      'Rockets from a stolen helicopter or a launcher: target the hive and keep firing. A destroyed hive '
      'quiets the whole district for a while.'),
     ()),
    ('tower', ('Заражённая водонапорная башня', 'Infected Water Tower'), 3, 'red',
     ('Водонапорные башни на крышах, в которых вызревают Охотники. Красная биомасса на баке видна издалека.',
      'Rooftop water towers where Hunters grow. The red biomass on the tank shows from far away.'),
     ('Разбейте бак до того, как он вылупится: так на одну стаю меньше. Хватит нескольких сильных ударов '
      'или выстрела из гранатомёта.',
      'Smash the tank before it hatches and there is one pack fewer. A few heavy blows or one rocket do it.'),
     ()),
    ('marine', ('Морская пехота', 'Marines'), 1, 'everywhere',
     ('Морская пехота на карантине Манхэттена. Многочисленны, хорошо вооружены и быстро зовут подкрепление; '
      'стреляют и по заражённым.',
      'The Marines holding the Manhattan quarantine. Many, well armed, quick to call for backup; they shoot '
      'the infected too.'),
     ('Не бегайте по стенам у них на виду. Поглотите морпеха за углом, и его форма проведёт вас мимо постов. '
      'Их оружие можно подобрать.',
      'Do not run up walls in their sight. Consume a Marine round a corner, and his uniform walks you past '
      'the posts. Their weapons can be picked up.'),
     ('consume',)),
    ('blackwatch', ('Пехотинец «Чёрной стражи»', 'Blackwatch Trooper'), 2, 'everywhere',
     ('Бойцы «Чёрной стражи», подразделения, которое скрывает правду о вирусе. В противогазах, лучше '
      'вооружены и замечают Алекса быстрее морпехов.',
      'Troopers of Blackwatch, the unit that hides the truth about the virus. Gas-masked, better armed, '
      'and they spot Alex faster than the Marines.'),
     ('Бейте быстро и поглощайте до того, как кто-то вызовет ударную группу. Их облик открывает дорогу '
      'на базы.',
      'Hit fast and consume them before anyone calls a strike team. Their look opens the way into the bases.'),
     ('consume',)),
    ('commander', ('Командир', 'Commander'), 2, 'bases',
     ('Офицеры в беретах, которые командуют базами, отмечают цели и вызывают артиллерию.',
      'Officers in berets who run the bases, mark targets and call in the artillery.'),
     ('Поглотите командира незаметно: его облик пускает на базу, а сам он даёт Алексу вызов артиллерийского '
      'удара по чужой цели.',
      'Consume a commander unseen: his face gets you into the base, and he gives Alex an artillery strike '
      'to call on targets of his own.'),
     ('consume',)),
    ('supersoldier', ('Суперсолдат', 'Supersoldier'), 5, 'late',
     ('Солдаты «Чёрной стражи», получившие часть силы вируса. Крепкие, быстрые и почти такие же опасные '
      'в ближнем бою, как сам Алекс.',
      'Blackwatch soldiers given some of the virus\'s strength. Tough, fast and in close combat nearly as '
      'dangerous as Alex himself.'),
     ('Держите щит или броню наготове и не меняйтесь ударами в лоб. Тяжёлые атаки и девастаторы решают '
      'дело быстрее.',
      'Keep the shield or the armour ready and do not trade blows head-on. Heavy attacks and devastators '
      'settle it faster.'),
     ('consume', 'disguise')),
    ('strike', ('Ударная группа', 'Strike Team'), 3, 'everywhere',
     ('Отряд, который присылают, когда Алекса раскрыли. Приходит с вертолётами, знает, кого ищет, и '
      'прочёсывает квартал, пока не найдёт.',
      'The team sent once Alex is spotted. It comes with helicopters, knows whom it is after and combs '
      'the block until it finds him.'),
     ('Уйдите из зоны поиска и смените облик там, где вас не видят. Или разбейте отряд до того, как подлетят '
      'вертолёты.',
      'Leave the search zone and change your face where nobody sees. Or break the team before the '
      'helicopters arrive.'),
     ('consume', 'disguise')),
    ('sniffer', ('Вирусный датчик', 'Viral Detector'), 2, 'bases',
     ('Датчики у баз и постов: зелёный свет — спокойно, жёлтый — что-то чуют, красный — тревога. Видят '
      'Алекса даже под чужой личиной.',
      'Detectors at the bases and posts: green is calm, yellow means they smell something, red is the alarm. '
      'They see Alex even under a borrowed face.'),
     ('Обходите их стороной или отключите: без датчиков на базу можно пройти в чужом облике.',
      'Go around them or take them out: without the detectors a borrowed face gets you into the base.'),
     ('disguise',)),
    ('base', ('Военная база', 'Military Base'), 4, 'bases',
     ('Укреплённые лагеря карантина с солдатами, техникой и датчиками. Внутри — командиры и всё, что они '
      'знают.',
      'Fortified quarantine camps with soldiers, armour and detectors. Inside are the commanders and all '
      'they know.'),
     ('Войти можно в облике командира, а при тревоге все выходы закрываются, пока охрана жива. Снаружи базу '
      'ломают танком, вертолётом или артиллерией.',
      'You get in wearing a commander\'s face; when the alarm sounds, every exit locks while the guards live. '
      'From outside, a tank, a helicopter or the artillery brings it down.'),
     ()),
    ('tank', ('Танк', 'Tank'), 3, 'everywhere',
     ('Основная бронетехника карантина. Опасна издали и выдерживает много ударов.',
      'The quarantine\'s main armour. Deadly at range, and it takes a lot of punishment.'),
     ('Запрыгните на него и вырвите люк, чтобы угнать. Гранатомёт и артиллерийский удар справляются с ним '
      'на расстоянии.',
      'Jump on it and tear the hatch off to take it. A rocket launcher or an artillery strike handles it '
      'from a distance.'),
     ('hijack',)),
    ('apc', ('Бронетранспортёр', 'APC'), 2, 'everywhere',
     ('БТР с пулемётом, который подвозит пехоту и держит улицы под огнём.',
      'An armoured carrier with a machine gun that brings in troops and keeps the streets under fire.'),
     ('Повредите его, и экипаж выскочит наружу. Против брони лучше всего реактивный гранатомёт.',
      'Damage it and the crew bails out. Against armour a rocket launcher works best.'),
     ('hijack',)),
    ('thermobaric', ('Термобарический танк', 'Thermobaric Tank'), 4, 'late',
     ('Танк, который выжигает целые кварталы. Появляется во второй половине игры.',
      'The tank that burns down whole blocks. It appears in the second half of the game.'),
     ('Не стойте у него на пути: подберитесь сбоку и угоните его, тогда его огонь будет вашим.',
      'Stay out of its way: come at it from the side and hijack it, and its fire is yours.'),
     ('hijack',)),
    ('helicopter', ('Вертолёт', 'Helicopter'), 3, 'everywhere',
     ('Ударные и транспортные вертолёты. Достают с воздуха и привозят ударные группы.',
      'Gunships and transports. They reach you from the air and bring in the strike teams.'),
     ('Запрыгните на него с крыши или в планировании и захватите кабину: угнанный вертолёт — лучшее оружие '
      'в городе.',
      'Jump onto it from a roof or a glide and take the cockpit: a stolen one is the best weapon in town.'),
     ('hijack',)),
]
TRAITS = {  # trait: (Russian, English)
    'consume': ('Можно поглотить', 'Can be consumed'), 'hijack': ('Можно угнать', 'Can be hijacked'),
    'disguise': ('Видит сквозь маскировку', 'Sees through disguises'),
}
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
    for ident, name, danger, where, notes, tactic, traits in BESTIARY:
        result['bestiary'].append({'id': ident, 'name': name[0], 'nameEn': name[1], 'danger': danger,
                                   'where': PLACES[where][0], 'whereEn': PLACES[where][1], 'note': notes[0], 'noteEn': notes[1],
                                   'tactic': tactic[0], 'tacticEn': tactic[1],
                                   'traits': [TRAITS[t][0] for t in traits], 'traitsEn': [TRAITS[t][1] for t in traits]})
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
