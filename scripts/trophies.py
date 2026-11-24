#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The games' trophy sets for the launcher and the runtime (src/runtime_trophy.c), from the player's
own game files (nothing ships).

  * sce_sys/trophy/trophyNN.trp: each set's pictures (plain PNG), written once to
    <art>/trophies/<NP comm id>/NNN.bmp|png and icon0.bmp|png (the native window takes BMP);
  * the names, grades and descriptions are in the set's TROP.ESFM, encrypted with the console's
    trophy key. The port carries them for PROTOTYPE and PROTOTYPE 2 (data/trophies/<NP comm id>.tsv,
    with Russian ones of its own); for another set they are read, when possible, from
      - shadPS4's copy of the set (it decrypts it with the key the player gave it):
        <shadPS4>/user/game_data/<title>/TrophyFiles/trophyNN/Xml/TROP.XML, or
      - the TRP itself with that key (shadPS4's config.toml, [Keys] TrophyKey);
    and written to <user>/trophies/<NP comm id>.tsv, which the runtime reads for its pop-ups.
    Without them a trophy is "Trophy N" (its picture still shows).
  * <user>/trophies/<NP comm id>.txt: what is unlocked (the runtime writes it).

    python scripts/trophies.py <game dir> <art dir> <user dir> [shadPS4 dir]   (prints the summary)
"""
import json
import os
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

VERSION = 1
GAMES = {1: 'p1', 2: 'p2'}          # trophy01: PROTOTYPE, trophy02: PROTOTYPE 2
GRADES = {'P', 'G', 'S', 'B'}


# ---------------------------------------------------------------------------- TRP
def read_trp(path):
    """{entry name: (offset, size)} of a TRP file (big-endian table from 0x60)."""
    with open(path, 'rb') as f:
        head = f.read(0x60)
        if len(head) < 0x60 or struct.unpack('>I', head[:4])[0] != 0xDCA24D00:
            raise ValueError(f'{path}: not a trophy set')
        count, size = struct.unpack('>II', head[16:24])
        if size != 64 or count > 4096:
            raise ValueError(f'{path}: unexpected table')
        table = f.read(count * 64)
    out = {}
    for i in range(count):
        e = table[i * 64:(i + 1) * 64]
        name = e[:32].split(b'\0')[0].decode('ascii', 'replace')
        out[name] = struct.unpack('>QQ', e[32:48])
    return out


def trp_entry(path, entry):
    offset, size = entry
    with open(path, 'rb') as f:
        f.seek(offset)
        return f.read(size)


def np_comm_ids(sce_sys):
    """{trophy number: NP comm id} from npbind.dat (entries of 0x180 bytes from 0x80)."""
    try:
        data = (Path(sce_sys) / 'npbind.dat').read_bytes()
    except OSError:
        return {}
    out = {}
    for at in range(0x80, len(data) - 0x30 + 1, 0x180):
        e = data[at:at + 0x30]
        if e[0:2] != b'\0\x10' or e[16:18] != b'\0\x11':
            continue
        ident = e[4:4 + min(12, e[3])].split(b'\0')[0].decode('ascii', 'replace')
        number = e[20:20 + min(12, e[19])].split(b'\0')[0].decode('ascii', 'replace')
        if number.isdigit() and ident:
            out[int(number)] = ident
    return out


def sets(game_dir):
    """[(number, NP comm id, trp path)] of the game's trophy sets."""
    sce_sys = Path(game_dir) / 'sce_sys'
    ids = np_comm_ids(sce_sys)
    out = []
    for trp in sorted((sce_sys / 'trophy').glob('trophy*.trp')):
        m = re.fullmatch(r'trophy(\d\d)\.trp', trp.name, re.I)
        if m:
            number = int(m.group(1))
            out.append((number, ids.get(number, f'trophy{number:02d}'), trp))
    return out


# ---------------------------------------------------------------------------- AES-128 (CBC decrypt)
def _aes_tables():
    sbox = [0] * 256
    p = q = 1
    while True:  # the multiplicative inverse by walking generator 3 and its inverse together
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1 | q >> 7) & 0xFF) ^ ((q << 2 | q >> 6) & 0xFF) ^ ((q << 3 | q >> 5) & 0xFF) ^ ((q << 4 | q >> 4) & 0xFF)
        sbox[p] = x ^ 0x63
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


SBOX, INV_SBOX = _aes_tables()


def _xt(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a, b = _xt(a), b >> 1
    return r


def _expand(key):
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        t = list(words[i - 1])
        if i % 4 == 0:
            t = [SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= rcon
            rcon = _xt(rcon)
        words.append([a ^ b for a, b in zip(words[i - 4], t)])
    return [sum(words[r * 4:r * 4 + 4], []) for r in range(11)]


def aes_encrypt_block(key, block):
    rk = _expand(key)
    s = [a ^ b for a, b in zip(block, rk[0])]
    for r in range(1, 11):
        s = [SBOX[b] for b in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]  # ShiftRows (column-major state)
        if r != 10:
            m = []
            for c in range(4):
                a = s[c * 4:c * 4 + 4]
                m += [_mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3], a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3],
                      a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3), _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)]
            s = m
        s = [a ^ b for a, b in zip(s, rk[r])]
    return bytes(s)


def aes_cbc_decrypt(key, iv, data):
    rk = _expand(key)
    out, prev = bytearray(), list(iv)
    for at in range(0, len(data) - len(data) % 16, 16):
        block = list(data[at:at + 16])
        s = [a ^ b for a, b in zip(block, rk[10])]
        for r in range(9, -1, -1):
            s = [s[(i - 4 * (i % 4)) % 16] for i in range(16)]  # InvShiftRows
            s = [INV_SBOX[b] for b in s]
            s = [a ^ b for a, b in zip(s, rk[r])]
            if r:
                m = []
                for c in range(4):
                    a = s[c * 4:c * 4 + 4]
                    m += [_mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9),
                          _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13),
                          _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11),
                          _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)]
                s = m
        out += bytes(a ^ b for a, b in zip(s, prev))
        prev = block
    return bytes(out)


def decrypt_esfm(key, np_comm_id, data):
    """An ESFM (the set's XML, encrypted): its key is the NP comm id encrypted with the trophy key;
    its first 16 bytes are the IV."""
    ident = np_comm_id.encode('ascii')[:16].ljust(16, b'\0')
    esfm_key = aes_encrypt_block(key, ident)
    plain = aes_cbc_decrypt(esfm_key, data[:16], data[16:])
    end = plain.rfind(b'>')
    return plain[:end + 1] if end >= 0 else b''


# ---------------------------------------------------------------------------- names
def parse_trop_xml(data):
    """{'title': ..., 'npcommid': ..., 'trophies': {id: (grade, hidden, name, detail)}} or None."""
    try:
        root = ET.fromstring(data.lstrip(b'\xef\xbb\xbf'))
    except ET.ParseError:
        return None
    if root.tag != 'trophyconf':
        return None
    out = {'title': (root.findtext('title-name') or '').strip(), 'npcommid': (root.findtext('npcommid') or '').strip(),
           'trophies': {}}
    for t in root.iter('trophy'):
        try:
            ident = int(t.get('id', ''))
        except ValueError:
            continue
        grade = (t.get('ttype') or '').upper()[:1]
        out['trophies'][ident] = (grade if grade in GRADES else '', (t.get('hidden') or '').lower() == 'yes',
                                  ' '.join((t.findtext('name') or '').split()), ' '.join((t.findtext('detail') or '').split()))
    return out if out['trophies'] else None


def shadps4_dirs(chosen=None):
    """Folders that may hold shadPS4's user data (config.toml, game_data): the one the player chose
    (its own or its user folder), then shadPS4's usual place."""
    out = []
    for base in ([Path(chosen)] if chosen else []) + ([Path(os.environ['APPDATA']) / 'shadPS4'] if os.environ.get('APPDATA') else []) + \
            [Path.home() / '.local' / 'share' / 'shadPS4']:
        for d in (base, base / 'user'):
            if d.is_dir() and ((d / 'config.toml').is_file() or (d / 'game_data').is_dir()):
                out.append(d)
    return out


def trophy_key(dirs):
    for d in dirs:
        try:
            text = (d / 'config.toml').read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        m = re.search(r'(?im)^\s*TrophyKey\s*=\s*"([0-9a-f]{32})"', text)
        if m:
            return bytes.fromhex(m.group(1))
    return None


def names_from_shadps4(dirs, number, np_comm_id):
    for d in dirs:
        for xml in sorted((d / 'game_data').glob(f'*/TrophyFiles/trophy{number:02d}/Xml/TROP.XML')):
            try:
                parsed = parse_trop_xml(xml.read_bytes())
            except OSError:
                continue
            if parsed and parsed['npcommid'] in ('', np_comm_id):
                return parsed, str(xml)
    return None, None


def write_names(path, parsed):
    lines = [f"title\t{parsed['title']}"]
    clean = lambda s: s.replace('\t', ' ').replace('\r', ' ').replace('\n', ' ')  # noqa: E731
    for ident, (grade, hidden, name, detail) in sorted(parsed['trophies'].items()):
        lines.append(f'{ident}\t{grade}\t{int(hidden)}\t{clean(name)}\t{clean(detail)}')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def read_names(path):
    """(title, {id: {grade, hidden, name, detail, name_ru, detail_ru}}); title: (English, Russian)."""
    title, out = ('', ''), {}
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return title, out
    for line in text.splitlines():
        f = line.split('\t')
        if f[0] == 'title' and len(f) > 1:
            title = (f[1], f[2] if len(f) > 2 else '')
        elif f[0].isdigit() and len(f) >= 5:
            out[int(f[0])] = {'grade': f[1], 'hidden': f[2] == '1', 'name': f[3], 'detail': f[4],
                              'name_ru': f[5] if len(f) > 5 else '', 'detail_ru': f[6] if len(f) > 6 else ''}
    return title, out


def read_unlocked(path):
    out = {}
    try:
        for line in path.read_text(encoding='ascii', errors='replace').split('\n'):
            f = line.split()
            if len(f) == 2 and f[0].isdigit() and f[1].isdigit():
                out[int(f[0])] = int(f[1])
    except OSError:
        pass
    return out


# ---------------------------------------------------------------------------- pictures, names
def _pictures(trp, entries, out):
    from PIL import Image
    import io
    out.mkdir(parents=True, exist_ok=True)
    for name, entry in entries.items():
        m = re.fullmatch(r'TROP(\d{3})\.PNG', name) or (name == 'ICON0.PNG' and True)
        if not m:
            continue
        stem = 'icon0' if name == 'ICON0.PNG' else m.group(1)
        image = Image.open(io.BytesIO(trp_entry(trp, entry))).convert('RGBA')
        if stem != 'icon0':
            image = image.resize((128, 128), Image.LANCZOS)
        flat = Image.new('RGB', image.size, (16, 16, 18))
        flat.paste(image, mask=image.split()[3])
        flat.save(out / f'{stem}.png', optimize=True)
        flat.save(out / f'{stem}.bmp')


DATA = Path(__file__).resolve().parent.parent / 'data' / 'trophies'


def generate(game_dir, art_dir, user_dir, shadps4=None, log=print, data=None):
    """Pictures and names for each set (once, while the files stay the same); returns summary().
    `data`: the port's names (data/trophies)."""
    art_dir, user_dir, data = Path(art_dir), Path(user_dir), Path(data) if data else DATA
    dirs = None
    for number, ident, trp in sets(game_dir):
        try:
            entries = read_trp(trp)
        except (OSError, ValueError) as error:
            log(f'trophies: {error}')
            continue
        st = trp.stat()
        stamp = f'{VERSION} {st.st_size} {int(st.st_mtime)}'
        out = art_dir / 'trophies' / ident
        if (out / 'stamp.txt').is_file() and (out / 'stamp.txt').read_text(encoding='ascii', errors='replace') == stamp:
            pass
        else:
            try:
                _pictures(trp, entries, out)
                (out / 'stamp.txt').write_text(stamp, encoding='ascii')
                log(f'trophies: {ident}: pictures written')
            except Exception as error:  # the page shows no pictures
                log(f'trophies: {ident}: pictures: {error}')
        names = user_dir / 'trophies' / f'{ident}.tsv'
        shipped = data / f'{ident}.tsv'
        if shipped.is_file():
            # The port's own names (with the Russian ones): they replace any other copy.
            try:
                if not names.is_file() or names.read_bytes() != shipped.read_bytes():
                    names.parent.mkdir(parents=True, exist_ok=True)
                    names.write_bytes(shipped.read_bytes())
                    log(f'trophies: {ident}: names from the port')
            except OSError as error:
                log(f'trophies: {ident}: names: {error}')
            continue
        if names.is_file():
            continue
        if dirs is None:
            dirs = shadps4_dirs(shadps4)
        parsed, source = names_from_shadps4(dirs, number, ident)
        if not parsed:
            key = trophy_key(dirs)
            if key and 'TROP.ESFM' in entries:
                parsed = parse_trop_xml(decrypt_esfm(key, ident, trp_entry(trp, entries['TROP.ESFM'])))
                source = 'TROP.ESFM with shadPS4\'s trophy key' if parsed else None
                if not parsed:
                    log(f'trophies: {ident}: the trophy key in shadPS4\'s config.toml does not open this set')
        if parsed:
            write_names(names, parsed)
            log(f'trophies: {ident}: {len(parsed["trophies"])} names from {source}')
    return summary(game_dir, art_dir, user_dir)


def summary(game_dir, art_dir, user_dir):
    """{'p1'|'p2': {id, title, named, total, unlocked, grades, trophies: [...]}} for the launcher."""
    art_dir, user_dir = Path(art_dir), Path(user_dir)
    out = {}
    for number, ident, trp in sets(game_dir):
        game = GAMES.get(number)
        if not game:
            continue
        pictures = art_dir / 'trophies' / ident
        title, names = read_names(user_dir / 'trophies' / f'{ident}.tsv')
        unlocked = read_unlocked(user_dir / 'trophies' / f'{ident}.txt')
        try:
            ids = sorted(int(n[4:7]) for n in read_trp(trp) if re.fullmatch(r'TROP\d{3}\.PNG', n))
        except (OSError, ValueError):
            ids = []
        ids = sorted(set(ids) | set(names))
        platinum = next((i for i in ids if names.get(i, {}).get('grade') == 'P'), None)
        if platinum is None and not names and len(ids) > 1:
            platinum = ids[0]
        trophies, grades = [], {g: [0, 0] for g in 'PGSB'}
        for i in ids:
            n = names.get(i, {})
            grade = n.get('grade') or ('P' if i == platinum else '')
            if grade in grades:
                grades[grade][0] += 1
                grades[grade][1] += i in unlocked
            trophies.append({'id': i, 'name': n.get('name', ''), 'detail': n.get('detail', ''),
                             'nameRu': n.get('name_ru', ''), 'detailRu': n.get('detail_ru', ''), 'grade': grade,
                             'hidden': n.get('hidden', False), 'time': unlocked.get(i, 0),
                             'icon': f'trophies/{ident}/{i:03d}' if (pictures / f'{i:03d}.bmp').is_file() else ''})
        out[game] = {'id': ident, 'title': title[0], 'titleRu': title[1], 'named': bool(names), 'total': len(ids),
                     'unlocked': sum(1 for i in ids if i in unlocked), 'grades': grades,
                     'icon': f'trophies/{ident}/icon0' if (pictures / 'icon0.bmp').is_file() else '',
                     'trophies': trophies}
    return out


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    result = generate(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    print(json.dumps({g: {k: v for k, v in s.items() if k != 'trophies'} for g, s in result.items()}, indent=1, ensure_ascii=False))
