"""When and where a video was filmed, from details the camera saved in it. Nothing is sent anywhere."""
import gzip, json, math, re, struct
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

MONTHS = 'January February March April May June July August September October November December'.split()
HERE = ('location', 'location-eng', 'com.apple.quicktime.location.ISO6709')


@lru_cache(1)
def towns():
    with gzip.open(Path(__file__).resolve().parent / 'places.tsv.gz', 'rt', encoding='utf-8') as f:
        head = json.loads(f.readline())
        rows = [line.rstrip('\n').split('\t') for line in f]
    return head['countries'], head['zones'], [(n, c, float(a), float(b), int(z)) for n, c, a, b, z in rows]


def nearest(lat, lon):
    """(town, country, time zone) near a position, or None when no town is within 100 km."""
    countries, zones, rows = towns()
    flat = math.cos(math.radians(lat))
    far = lambda r: (r[2] - lat) ** 2 + (((r[3] - lon + 180) % 360 - 180) * flat) ** 2
    r = min(rows, key=far)
    km = math.sqrt(far(r)) * 111
    if km > 100:
        return None
    return ('Near ' if km > 15 else '') + r[0], countries.get(r[1], ''), zones[r[4]]


def gps_track(data):
    """The first good position in a GoPro's GPS track. Returns (lat, lon, UTC time or None), or None."""
    def items(block):
        at = 0
        while at + 8 <= len(block):
            key, kind, size, count = block[at:at + 4], block[at + 4], block[at + 5], struct.unpack_from('>H', block, at + 6)[0]
            yield key, kind, block[at + 8:at + 8 + size * count]
            at += 8 + (size * count + 3) // 4 * 4

    def streams(block, deep=0):
        for key, kind, body in items(block):
            if kind == 0 and deep < 4:
                if key == b'STRM':
                    yield {k: v for k, _, v in items(body)}
                else:
                    yield from streams(body, deep + 1)
    for s in streams(data):
        try:
            if b'GPS9' in s:                            # HERO11 and later
                v, scale = struct.unpack_from('>7i2H', s[b'GPS9']), struct.unpack_from('>9i', s[b'SCAL'])
                if v[8] // (scale[8] or 1) < 2:
                    continue
                when = datetime(2000, 1, 1, tzinfo=timezone.utc) + timedelta(days=v[5] / scale[5], seconds=v[6] / scale[6])
            elif b'GPS5' in s:
                if struct.unpack_from('>I', s[b'GPSF'])[0] < 2:
                    continue
                v, scale = struct.unpack_from('>2i', s[b'GPS5']), struct.unpack_from('>2i', s[b'SCAL'])
                when = datetime.strptime(s[b'GPSU'][:12].decode('ascii'), '%y%m%d%H%M%S').replace(tzinfo=timezone.utc) if b'GPSU' in s else None
            else:
                continue
            spot = v[0] / scale[0], v[1] / scale[1]
            if sound(spot):
                return *spot, when
        except (KeyError, struct.error, ValueError, ZeroDivisionError, OverflowError):
            continue
    return None


def sound(spot):
    return abs(spot[0]) <= 90 and abs(spot[1]) <= 180 and (abs(spot[0]) > .01 or abs(spot[1]) > .01)


def details(tags, gopro=False, track=b''):
    """{'date': date or None, 'place': (town, country) or None, 'time': local time it began or None} from a video's tags and a GoPro's GPS track."""
    spot = when = near = None
    for k in HERE:
        m = re.match(r'([+-]\d{1,2}(?:\.\d+)?)([+-]\d{1,3}(?:\.\d+)?)(?!\d)', tags.get(k, ''))
        if m and sound((float(m[1]), float(m[2]))):
            spot = float(m[1]), float(m[2])
            break
    gps = gps_track(track) if track else None
    if gps:
        spot, when = spot or gps[:2], gps[2]
    if spot:
        near = nearest(*spot)
    if not when:
        for k in ('com.apple.quicktime.creationdate', 'creation_time'):
            text = re.sub(r'\.\d+', '', tags.get(k, ''))
            try:
                when = datetime.strptime(text, '%Y-%m-%dT%H:%M:%S%z')
            except ValueError:
                continue
            if gopro or k != 'creation_time':
                when = when.replace(tzinfo=None)        # already the local time there; a GoPro only calls it UTC
            break
    if when and when.tzinfo:
        try:
            from zoneinfo import ZoneInfo
            when = when.astimezone(ZoneInfo(near[2]))
        except Exception:                               # place not known, or Windows without time zones: use this computer's
            try:
                when = when.astimezone()
            except (OSError, OverflowError, ValueError):        # a date this computer cannot handle: Windows refuses 1904
                when = None
    # A camera whose clock was never set gives a date like 1 January 2015.
    good = likely(when) and not (gopro and not gps and (when.month, when.day) == (1, 1) and when.year <= 2016)
    return {'date': when.date() if good else None, 'place': near[:2] if near else None, 'time': when.replace(tzinfo=None) if good else None}


def named(name, when=None):
    """When filming began, from the file's name or what the file says. Android phones name files by when they began, but note when they ended."""
    def read(text, form):
        try:
            return datetime.strptime(text, form)
        except ValueError:
            return None
    m = re.match(r'(?:VID_|IMG_)?(\d{8}_\d{6})(?!\d)', name)
    got = read(m[1], '%Y%m%d_%H%M%S') if m else None
    if not likely(got):
        got = when
    if not got and (m := re.search(r'(\d{4}-\d\d-\d\d) at (\d{1,2}\.\d\d\.\d\d)( [AP]M)?', name)):        # WhatsApp: when it was sent
        got = read(m[1] + m[2] + (m[3] or ''), '%Y-%m-%d%I.%M.%S %p' if m[3] else '%Y-%m-%d%H.%M.%S')
    if not got and (m := re.search(r'-(\d{8})-WA\d+', name)):
        got = read(m[1] + '235959', '%Y%m%d%H%M%S')
    return got if likely(got) else None


def likely(when):
    return when and 2005 <= when.year and when.replace(tzinfo=None) < datetime.now() + timedelta(days=2)


def photo(taken, gps):
    """The same as details(), from what a camera saves in a photo. The time is already the local one."""
    near = when = None
    try:
        when = datetime.strptime(str(taken).strip('\0 ')[:19], '%Y:%m:%d %H:%M:%S')
    except ValueError:
        pass
    try:
        spot = [sum(float(v) / 60 ** i for i, v in enumerate(gps[k])) * (-1 if str(gps[k - 1]).strip('\0 ').upper() in ('S', 'W') else 1) for k in (2, 4)]
        near = nearest(*spot) if sound(spot) else None
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    return {'date': when.date() if likely(when) else None, 'place': near[:2] if near else None, 'time': when if likely(when) else None}


def dates(days):
    """'30 December 2026', '30–31 December 2026', '30 December 2026 – 2 January 2027'"""
    if not days:
        return ''
    a, b = min(days), max(days)
    end = f'{b.day} {MONTHS[b.month - 1]} {b.year}'
    if a == b:
        return end
    if (a.year, a.month) == (b.year, b.month):
        return f'{a.day}–{end}'
    return f'{a.day} {MONTHS[a.month - 1]}' + (f' {a.year}' if a.year != b.year else '') + f' – {end}'


def places(found):
    """'Te Kuiti, New Zealand', 'Te Kuiti and Taupo, New Zealand', 'Te Kuiti, Taupo and 2 more, New Zealand'"""
    found = list(dict.fromkeys(found))
    if not found:
        return ''
    names = [n for n, _ in found]
    if len(names) > 1:
        names = [names[0]] + [n[0].lower() + n[1:] if n.startswith('Near ') else n for n in names[1:]]
    text = names[0] if len(names) == 1 else f'{names[0]} and {names[1]}' if len(names) == 2 else f'{names[0]}, {names[1]} and {len(names) - 2} more'
    lands = {c for _, c in found}
    return text + (f', {lands.pop()}' if len(lands) == 1 and '' not in lands else '')


def line(date, place, found):
    """The words for the intro. date and place are each 'none', 'auto' or words of the person's own."""
    say = lambda v, auto: '' if v.lower() == 'none' else auto() if v.lower() == 'auto' else v
    parts = say(date, lambda: dates([f['date'] for f in found if f['date']])), say(place, lambda: places([f['place'] for f in found if f['place']]))
    return '  ·  '.join(p for p in parts if p)
