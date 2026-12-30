#!/usr/bin/env python3
"""clip_creator: turn a folder of long videos into a short clip.

  clip.py scan FOLDER      look through the videos and build a page to pick moments from
  clip.py make plan.txt    build the clip from the plan that page gives you

Your original videos are only ever read, never changed.
"""
import argparse, array, json, math, random, re, shutil, subprocess, sys, tempfile, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VIDEO = {'.mp4', '.mov', '.m4v', '.mkv', '.avi', '.mts', '.webm'}
BUNDLED = ['/Applications/Shotcut.app/Contents/MacOS', r'C:\Program Files\Shotcut', '/opt/homebrew/bin', '/usr/local/bin']
FONTS = ['/System/Library/Fonts/Supplemental/Arial Bold.ttf', r'C:\Windows\Fonts\arialbd.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf',
         '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
         '/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf']
SOUND = {'.mp3', '.m4a', '.aac', '.wav', '.flac', '.ogg', '.opus', '.aif', '.aiff', '.wma'}
TUNES = {'auto': 'Upbeat', 'calm': 'Calm', 'driving': 'Driving'}      # made by this script
DEFAULTS = {'folder': '.', 'title': '', 'subtitle': '', 'end': '', 'music': 'auto', 'music start': '0', 'sound': '0', 'look': 'vivid', 'for': 'youtube'}


class Problem(Exception):
    """Something the person can put right; shown without a traceback."""


def tool(name):
    found = shutil.which(name)
    for d in BUNDLED:
        for n in (name, name + '.exe'):
            if not found and (Path(d) / n).is_file():
                found = str(Path(d) / n)
    if not found:
        raise Problem(f'{name} was not found. Install FFmpeg or Shotcut (which includes it).')
    return found


def pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat, ImageChops
        return Image, ImageDraw, ImageFont, ImageFilter, ImageStat, ImageChops
    except ImportError:
        raise Problem('Pillow is missing. Run: python3 -m pip install -r requirements.txt')


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', errors='replace')
    if r.returncode:
        raise Problem(f'{Path(str(cmd[0])).name} failed:\n' + r.stderr.strip()[-1500:])
    return r.stdout


def probe(path):
    d = json.loads(run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,avg_frame_rate',
                        '-of', 'json', path]))
    v = [s for s in d.get('streams', []) if s['codec_type'] == 'video']
    if not v or 'duration' not in d.get('format', {}):
        raise Problem(f'No video found in {path}')
    n, _, m = v[0]['avg_frame_rate'].partition('/')
    fps = float(n) / float(m or 1) if float(m or 1) else 0
    return {'seconds': float(d['format']['duration']), 'fps': fps or 30,
            'audio': any(s['codec_type'] == 'audio' for s in d['streams'])}


def clock(s):
    s = round(float(s), 1)
    m = int(s // 60)
    r = s - 60 * m
    return f'{m}:{r:04.1f}' if r % 1 else f'{m}:{int(r):02d}'


def seconds(text):
    """'95', '1:35' or '1:02:03.5' to seconds."""
    if not re.fullmatch(r'(\d+:){0,2}\d+(\.\d+)?', text.strip()):
        raise ValueError(text)
    t = 0.0
    for p in text.strip().split(':'):
        t = t * 60 + float(p)
    return t


# ---------------------------------------------------------------- scan

def close_keyframes(path):
    """True if the video has a keyframe at least every second or so, as GoPro files do."""
    text = run([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0', '-read_intervals', '%+15',
                '-show_entries', 'packet=pts_time,flags', '-of', 'csv=p=0', path])
    rows = [r.split(',') for r in text.split() if ',' in r and not r.startswith('N/A')]
    keys = sorted(float(r[0]) for r in rows if 'K' in r[1])
    ends = keys + [max(float(r[0]) for r in rows)] if rows else []
    return len(keys) > 1 and max(y - x for x, y in zip(ends, ends[1:])) <= 1.1


def grab(job):
    src, at, out, quick = job
    # Reading only keyframes is much faster, but gives the wrong moment if they are far apart.
    for extra in ([['-skip_frame', 'nokey'], []] if quick else [[]]):
        try:
            run([tool('ffmpeg'), '-v', 'error', '-y', *extra, '-ss', f'{at:.2f}', '-i', src,
                 '-frames:v', '1', '-vf', 'scale=320:-2', out])
        except Problem:
            continue
        if Path(out).is_file():
            return True
    return False


def score(paths):
    """Rate each frame 0-1: well lit, sharp, and different from the frames either side."""
    Image, _, _, ImageFilter, ImageStat, ImageChops = pillow()
    small = [Image.open(p).convert('L').resize((160, 90)) for p in paths]
    out = []
    for i, im in enumerate(small):
        light = ImageStat.Stat(im).mean[0]
        sharp = ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES).crop((2, 2, 158, 88))).mean[0]
        near = [ImageStat.Stat(ImageChops.difference(im, small[j])).mean[0] for j in (i - 1, i + 1) if 0 <= j < len(small)]
        change = min(1, (sum(near) / len(near) if near else 0) / 25)
        lit = 1 if 50 < light < 200 else 0.3 if 25 < light < 230 else 0
        out.append(round(lit * min(1, sharp / 40) * change, 3))
    return out


def scan(a):
    folder = Path(a.folder).expanduser().resolve()
    if not folder.is_dir():
        raise Problem(f'Folder not found: {folder}')
    pillow()
    words = wording(Path(__file__).resolve().parent)
    mine = [Path(__file__).resolve().parent / 'music']
    if a.music:
        mine.insert(0, Path(a.music).expanduser().resolve())
        if not mine[0].is_dir():
            raise Problem(f'Music folder not found: {mine[0]}')
    files = sorted(p for p in folder.rglob('*') if p.suffix.lower() in VIDEO and not p.name.startswith('.'))
    if a.only:
        files = [p for p in files if any(o.lower() in p.name.lower() for o in a.only)]
    if not files:
        raise Problem(f'No videos found in {folder}')
    out = Path(a.out).expanduser().resolve()
    (out / 'frames').mkdir(parents=True, exist_ok=True)
    jobs, rows = [], []
    for n, f in enumerate(files):
        try:
            info = probe(f)
            quick = close_keyframes(f)
        except Problem as e:
            print('Skipping:', str(e).splitlines()[0])
            continue
        times, t = [], min(a.every, info['seconds']) / 2
        while t < info['seconds']:
            times.append(t)
            t += a.every
        shots = [(f, t, out / 'frames' / f'{n:03d}_{i:05d}.jpg', quick) for i, t in enumerate(times)]
        rows.append((f, info, shots))
        jobs += shots
    print(f'{len(rows)} videos, {len(jobs)} pictures to take')
    with ThreadPoolExecutor(a.jobs) as ex:
        ok = {}
        for i, (j, good) in enumerate(zip(jobs, ex.map(grab, jobs)), 1):
            ok[j[2]] = good
            if i % 50 == 0 or i == len(jobs):
                print(f'  {i}/{len(jobs)}', flush=True)
    missed = sum(not g for g in ok.values())
    if missed:
        print(f'{missed} pictures could not be taken and are left out')
    data = []
    for f, info, shots in rows:
        shots = [s for s in shots if ok[s[2]]]
        marks = score([s[2] for s in shots]) if shots else []
        data.append({'file': f.relative_to(folder).as_posix(), 'seconds': round(info['seconds'], 1),
                     'shots': [{'t': round(s[1], 1), 'img': 'frames/' + s[2].name, 'score': m} for s, m in zip(shots, marks)]})
    best = sorted((s['score'] for d in data for s in d['shots']), reverse=True)
    cut = best[min(len(best) - 1, a.suggest - 1)] if best and a.suggest else 9
    for d in data:
        for s in d['shots']:
            s['star'] = s['score'] >= cut and s['score'] > 0
    music = [{'name': label, 'path': key, 'url': f'tunes/{key}.wav'} for key, label in TUNES.items()]
    (out / 'tunes').mkdir(exist_ok=True)
    for key in TUNES:
        if not (out / 'tunes' / f'{key}.wav').is_file():
            tune(out / 'tunes' / f'{key}.wav', 12, key)
    blob = json.dumps({'folder': str(folder), 'videos': data, 'wording': words,
                       'tunes': music, 'songs': songs(mine)}).replace('<', '\\u003c')
    page = (Path(__file__).resolve().parent / 'pick.html').read_text(encoding='utf-8')
    (out / 'pick.html').write_text(page.replace('/*DATA*/null', blob), encoding='utf-8')
    print(f'\nOpen this page and click the moments you want:\n  {out / "pick.html"}')


def songs(folders):
    found = []
    for d in folders:
        found += sorted(p for p in Path(d).rglob('*') if p.suffix.lower() in SOUND and not p.name.startswith('.') and p.is_file())
    return [{'name': p.stem, 'path': str(p), 'url': p.as_uri()} for p in dict.fromkeys(found)][:500]


def wording(folder):
    """Ready-made wording, with the person's own list first if they have made one."""
    out = {'title': [], 'subtitle': [], 'end': [], 'caption': []}
    for name in ('my-wording.txt', 'wording.txt'):
        f, part = Path(folder) / name, None
        if not f.is_file():
            continue
        for n, line in enumerate(f.read_text(encoding='utf-8-sig').splitlines(), 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('[') and line.endswith(']') and line[1:-1].strip().lower() in out:
                part = line[1:-1].strip().lower()
            elif part is None:
                raise Problem(f'{name}, line {n}: put a heading first: [title], [subtitle], [end] or [caption]')
            elif line not in out[part]:
                out[part].append(line)
    return out


# ---------------------------------------------------------------- plan

def read_plan(path):
    path = Path(path).expanduser()
    if not path.is_file():
        raise Problem(f'Plan not found: {path}')
    s, clips = dict(DEFAULTS), []
    for n, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        k, colon, v = line.partition(':')
        if '|' in line and k.strip().lower() not in s:
            p = [x.strip() for x in line.split('|')]
            try:
                clip = {'file': p[0], 'start': seconds(p[1]), 'length': seconds(p[2]), 'speed': 1.0,
                        'caption': '|'.join(line.split('|')[4:]).strip()}
                if len(p) > 3 and p[3]:
                    clip['speed'] = {'slow': 0.5, 'fast': 2.0}.get(p[3].lower()) or float(p[3].lower().rstrip('x'))
                if not p[0] or clip['length'] < 0.5 or not 0.25 <= clip['speed'] <= 8:
                    raise ValueError
            except (ValueError, IndexError):
                raise Problem(f'Line {n} of the plan is not right: {line}\n'
                              'It should look like: video.mp4 | 2:15 | 5   (then, if you like, | slow or | fast, and | a caption)')
            clips.append(clip)
            continue
        if not colon or k.strip().lower() not in s:
            raise Problem(f'Line {n} of the plan is not understood: {line}')
        s[k.strip().lower()] = v.strip()
    if not clips:
        raise Problem('The plan has no moments in it.')
    try:
        s['sound'] = float(s['sound'].rstrip('%')) / 100
    except ValueError:
        raise Problem('sound must be a number from 0 to 100')
    if not 0 <= s['sound'] <= 1:
        raise Problem('sound must be a number from 0 to 100')
    s['for'] = s['for'].lower().replace(',', ' ').split()
    if not s['for'] or set(s['for']) - {'youtube', 'whatsapp'}:
        raise Problem('for must be youtube, whatsapp, or both')
    if s['look'] not in ('vivid', 'plain'):
        raise Problem('look must be vivid or plain')
    base = (path.parent / Path(s['folder']).expanduser()).resolve()
    for c in clips:
        c['path'] = base / c['file']
        if not c['path'].is_file():
            raise Problem(f'Video not found: {c["path"]}')
    try:
        s['music start'] = seconds(s['music start'] or '0')
    except ValueError:
        raise Problem('music start must be a time, such as 0:45')
    s['music'] = s['music'].strip('"\'') or 'none'           # copied paths often come with quote marks
    if s['music'].lower() in (*TUNES, 'none'):
        s['music'], s['music start'] = s['music'].lower(), 0
    else:
        s['music'] = (path.parent / Path(s['music']).expanduser()).resolve()
        if not s['music'].is_file():
            raise Problem(f'Music not found: {s["music"]}')
        d = json.loads(run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration:stream=codec_type', '-of', 'json', s['music']]))
        if not any(x['codec_type'] == 'audio' for x in d.get('streams', [])):
            raise Problem(f'There is no sound in {s["music"]}')
        if s['music start'] >= float(d.get('format', {}).get('duration', 1e9)):
            raise Problem('music start is after the end of the music.')
    return s, clips


# ---------------------------------------------------------------- titles and music

def card(path, big, small='', middle=False, caption=False):
    Image, ImageDraw, ImageFont, *_ = pillow()
    name = next((f for f in FONTS if Path(f).is_file()), None)
    font = lambda n: ImageFont.truetype(name, n) if name else ImageFont.load_default(n)
    im = Image.new('RGBA', (1920, 1080))
    d = ImageDraw.Draw(im)
    size = 58 if caption else 84
    while size > 30 and d.textlength(big, font(size)) > 1600:
        size -= 4
    sub = 42
    while sub > 20 and d.textlength(small, font(sub)) > 1600:
        sub -= 2
    w = max(d.textlength(big, font(size)), d.textlength(small, font(sub)) if small else 0)
    h = 100 if caption else 190 if small else 140
    x = (1920 - w) / 2 if middle else 140
    y = (1080 - h) / 2 if middle else 70 if caption else 1000 - h      # captions sit at the top, clear of the title
    d.rounded_rectangle((x - 50, y, x + w + 50, y + h), 22, (12, 18, 24, 205))
    d.rectangle((x - 50, y + (18 if caption else 24), x - 40, y + h - (18 if caption else 24)), (255, 112, 32, 255))
    d.text((x, y + (50 if caption else 70)), big, (255, 255, 255), font(size), 'lm')
    if small:
        d.text((x, y + 145), small, (205, 211, 219), font(sub), 'lm')
    im.save(path)


def tune(path, length, style='auto'):
    """Write a simple tune made here from sine waves, so nobody else holds rights in it."""
    sr = 44100
    total = int(sr * length)
    mix = array.array('f', bytes(4 * total))
    cache = {}

    def add(at, freq, dur, vol):
        key = (freq, dur, vol)
        if key not in cache:
            w = 2 * math.pi * freq / sr
            cache[key] = [vol * min(1, i / 700) * math.exp(-3.2 * i / (dur * sr)) * (math.sin(w * i) + .35 * math.sin(2 * w * i))
                          for i in range(int(dur * sr))]
        s = int(at * sr)
        for i, v in enumerate(cache[key][:max(0, total - s)]):
            mix[s + i] += v

    def thump(at):
        s = int(at * sr)
        for i in range(min(int(.18 * sr), total - s)):
            x = i / sr
            mix[s + i] += .42 * math.exp(-22 * x) * math.sin(2 * math.pi * (48 * x + 3.2 * (1 - math.exp(-30 * x))))

    def tick(at):
        s = int(at * sr)
        for i in range(min(int(.04 * sr), total - s)):
            mix[s + i] += .07 * math.exp(-i / 350) * (rng.random() * 2 - 1)

    rng = random.Random(1)
    major = [(220, 261.6, 329.6), (174.6, 220, 261.6), (261.6, 329.6, 392), (196, 246.9, 293.7)]
    minor = [(164.8, 196, 246.9), (164.8, 196, 246.9), (130.8, 164.8, 196), (146.8, 185, 220)]
    for k in range(math.ceil(length * 2)):              # 120 beats a minute, so cuts on whole seconds land on a beat
        t = k * .5
        c = (minor if style == 'driving' else major)[(k // 4) % 4]
        if style == 'calm':
            if k % 4 == 0:
                for f in c:
                    add(t, f, 2.4, .13)
            add(t, c[(0, 2, 1, 2)[k % 4]] * 2, 1.2, .12)
        elif style == 'driving':
            thump(t)
            tick(t + .25)
            for j in range(2):
                add(t + j * .25, c[0] / 2, .25, .34)
            if k >= 8:
                add(t, c[(k * 2) % 3] * 2, .3, .13)
                add(t + .25, c[(k * 2 + 1) % 3] * 2, .3, .10)
        else:
            add(t, c[0] / 2, .5, .28)
            if k >= 8:
                thump(t)
            for j in range(2):
                add(t + j * .25, c[(k + j) % 3] * (4 if k // 16 % 2 and j else 2), .4, .12)
    top = max(1e-6, max(abs(v) for v in mix))
    pcm = array.array('h', (int(v / top * 26000) for v in mix))
    if sys.byteorder == 'big':
        pcm.byteswap()
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- make

def free_name(p):
    n, q = 2, p
    while q.exists():
        q, n = p.with_name(f'{p.stem}-{n}{p.suffix}'), n + 1
    return q


def make(a):
    s, clips = read_plan(a.plan)
    info = {p: probe(p) for p in {c['path'] for c in clips}}
    for c in clips:
        left = info[c['path']]['seconds'] - c['start']
        if left < c['length'] * c['speed'] - 0.05:
            raise Problem(f'{c["file"]} is too short: {c["length"]:g} seconds from {clock(c["start"])} runs past the end.')
    total = sum(c['length'] for c in clips)
    fps = min(60, max(24, round(info[clips[0]['path']]['fps'])))
    if a.draft:
        fps = min(fps, 25)
    W, H = (960, 540) if a.draft else (1920, 1080)
    outdir = Path(a.out).expanduser() if a.out else Path(a.plan).expanduser().resolve().parent
    outdir.mkdir(parents=True, exist_ok=True)
    stem = Path(a.plan).stem

    with tempfile.TemporaryDirectory(prefix='clip_creator_') as tmp:
        tmp = Path(tmp)
        args, g = [], []
        colour = ',eq=contrast=1.06:saturation=1.18' if s['look'] == 'vivid' else ''
        for i, c in enumerate(clips):
            args += ['-threads', '2', '-ss', f'{c["start"]:.3f}', '-t', f'{c["length"] * c["speed"]:.3f}', '-i', c['path']]
            g.append(f'[{i}:v:0]setpts=(PTS-STARTPTS)/{c["speed"]},scale={W}:{H}:force_original_aspect_ratio=decrease,'
                     f'pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1{colour},fps={fps},format=yuv420p,'
                     f'tpad=stop_mode=clone:stop_duration=1,trim=duration={c["length"]:.3f},setpts=PTS-STARTPTS[v{i}]')
            if s['sound']:
                if info[c['path']]['audio'] and c['speed'] == 1:
                    g.append(f'[{i}:a:0]aresample=44100,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,apad,'
                             f'atrim=duration={c["length"]:.3f},afade=t=in:d=0.05,afade=t=out:st={c["length"] - .05:.3f}:d=0.05[a{i}]')
                else:                                   # sped up or slowed down sound is not worth hearing
                    g.append(f'anullsrc=r=44100:cl=stereo,atrim=duration={c["length"]:.3f}[a{i}]')
        n = len(clips)
        if s['sound']:
            g.append(''.join(f'[v{i}][a{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=1[cut][cam]')
        else:
            g.append(''.join(f'[v{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0[cut]')
        last, k = 'cut', n
        cards = []
        if s['title']:
            cards.append((s['title'], s['subtitle'], {}, 0.5, min(3.5, total - 0.5)))
        if s['end']:
            cards.append((s['end'], '', {'middle': True}, max(0, total - 3.5), min(3.5, total)))
        at = 0
        for c in clips:
            if c['caption']:
                cards.append((c['caption'], '', {'caption': True}, at, c['length']))
            at += c['length']
        for big, small, style, at, long in cards:
            card(tmp / f'{k}.png', big, small, **style)
            soft = min(0.4, long / 4)
            args += ['-loop', '1', '-framerate', fps, '-t', f'{long:.3f}', '-i', tmp / f'{k}.png']
            g.append(f'[{k}:v]scale={W}:{H},format=rgba,fade=t=in:d={soft:.3f}:alpha=1,'
                     f'fade=t=out:st={long - soft:.3f}:d={soft:.3f}:alpha=1,'
                     f'setpts=PTS+{at:.3f}/TB[t{k}]')
            g.append(f'[{last}][t{k}]overlay=eof_action=pass[o{k}]')
            last, k = f'o{k}', k + 1
        g.append(f'[{last}]fade=t=in:d=0.5,fade=t=out:st={max(0, total - .8):.3f}:d=0.8,format=yuv420p[pic]')

        sounds = []
        if s['music'] != 'none':
            m = s['music']
            if m in TUNES:
                tune(tmp / 'tune.wav', total, m)
                m = tmp / 'tune.wav'
            args += ['-stream_loop', '-1', '-ss', f'{s["music start"]:.3f}', '-i', m]
            g.append(f'[{k}:a:0]aresample=44100,aformat=channel_layouts=stereo,atrim=duration={total:.3f},volume=0.8[mus]')
            sounds.append('[mus]')
        if s['sound']:
            g.append(f'[cam]volume={s["sound"]:.2f}[camq]')
            sounds.append('[camq]')
        if sounds:
            mix = f'{"".join(sounds)}amix=inputs={len(sounds)}:duration=first:normalize=0,' if len(sounds) > 1 else sounds[0]
            g.append(f'{mix}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,'
                     f'afade=t=in:d=0.3,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[snd]')

        kinds = ['draft'] if a.draft else list(dict.fromkeys(s['for']))
        N = len(kinds)
        g.append(f'[pic]split={N}' + ''.join(f'[p{i}]' for i in range(N)))
        if sounds:
            g.append(f'[snd]asplit={N}' + ''.join(f'[s{i}]' for i in range(N)))
        outs, names = [], []
        for i, kind in enumerate(kinds):
            if kind == 'whatsapp':
                g.append(f'[p{i}]scale=1280:720,fps={min(fps, 30)}[q{i}]')
                rate = min(4000, int(15 * 8 * 1000 / total) - 140)      # aim to stay under 16 MB
                if rate < 300:
                    raise Problem('This is too long for WhatsApp. Keep it under about 4 minutes.')
                enc = ['-c:v', 'libx264', '-preset', 'fast', '-b:v', f'{rate}k', '-maxrate', f'{rate}k', '-bufsize', f'{rate}k']
            else:
                g.append(f'[p{i}]null[q{i}]')
                enc = ['-c:v', 'libx264'] + (['-preset', 'ultrafast', '-crf', '28'] if a.draft else ['-preset', 'fast', '-crf', '20', '-maxrate', '20M', '-bufsize', '40M'])
            final = free_name(outdir / f'{stem}-{kind}.mp4')
            part = tmp / f'{kind}.mp4'
            names.append((part, final))
            outs += ['-map', f'[q{i}]'] + (['-map', f'[s{i}]', '-c:a', 'aac', '-b:a', '128k' if kind == 'whatsapp' else '192k'] if sounds else [])
            outs += enc + ['-map_metadata', '-1', '-movflags', '+faststart', '-t', f'{total:.3f}', part]
        print(f'Building {total:g} seconds from {n} moments...', flush=True)
        run([tool('ffmpeg'), '-v', 'error', '-y', *args, '-filter_complex', ';'.join(g), *outs])
        for part, final in names:                       # only finished files reach your folder
            got = probe(part)['seconds']
            if abs(got - total) > 0.5:
                raise Problem(f'The finished video is {got:.1f} seconds, not {total:.1f}. Nothing was saved.')
            shutil.move(part, final)
            print(f'Saved {final}  ({final.stat().st_size / 1e6:.1f} MB)')


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):             # Windows consoles can't show every file name
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    q = sub.add_parser('scan', help='look through videos and build a page to pick from')
    q.add_argument('folder')
    q.add_argument('--out', default='work', help='where to put the page and pictures (default: work)')
    q.add_argument('--music', metavar='FOLDER', help='a folder of your own music to choose from')
    q.add_argument('--every', type=float, default=6, help='seconds between pictures (default: 6)')
    q.add_argument('--only', nargs='+', metavar='NAME', help='only videos with this in their name')
    q.add_argument('--suggest', type=int, default=20, help='how many moments to star (default: 20)')
    q.add_argument('--jobs', type=int, default=4, help='how many pictures to take at once (default: 4)')
    q.set_defaults(go=scan)
    q = sub.add_parser('make', help='build the clip from a plan')
    q.add_argument('plan')
    q.add_argument('--out', help='folder for the finished clip (default: next to the plan)')
    q.add_argument('--draft', action='store_true', help='quick small version to check the cuts')
    q.set_defaults(go=make)
    a = p.parse_args(argv)
    if a.cmd == 'scan' and (a.every < 0.5 or a.jobs < 1 or a.suggest < 0):
        p.error('--every must be at least 0.5, --jobs at least 1 and --suggest not below 0')
    try:
        a.go(a)
    except Problem as e:
        sys.exit(f'Problem: {e}')


if __name__ == '__main__':
    main()
