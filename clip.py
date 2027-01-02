#!/usr/bin/env python3
"""clip_creator: turn a folder of long videos, and photos, into a short clip.

  clip.py scan FOLDER      look through the videos and photos and build a page to pick moments from
  clip.py make plan.txt    build the clip from the plan that page gives you
  clip.py watch FOLDER     make clips by itself from any videos and photos put in the folder

Your originals are only ever read, never changed.
"""
import argparse, array, json, math, os, random, re, shutil, subprocess, sys, tempfile, time, unicodedata, wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import filmed
import focus
import photos
import remember

VERSION = '1.6.0'          # CHANGELOG.md says what changed
COFFEE = 'https://buymeacoffee.com/drak42'               # the page has it too

VIDEO = {'.mp4', '.mov', '.m4v', '.mkv', '.avi', '.mts', '.webm'}
BUNDLED = ['/Applications/Shotcut.app/Contents/MacOS', r'C:\Program Files\Shotcut', '/opt/homebrew/bin', '/usr/local/bin']
FONTS = ['/System/Library/Fonts/Supplemental/Arial Bold.ttf', r'C:\Windows\Fonts\arialbd.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf',
         '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
         '/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf']
SOUND = {'.mp3', '.m4a', '.aac', '.wav', '.flac', '.ogg', '.opus', '.aif', '.aiff', '.wma'}
TUNES = {'auto': 'Upbeat', 'calm': 'Calm', 'driving': 'Driving'}      # made by this script
LOOKS = {       # name: FFmpeg filters
    'vivid': 'eq=contrast=1.06:saturation=1.18',
    'plain': 'null',
    'film': 'colorbalance=rs=-.06:bs=.07:rh=.07:bh=-.08,eq=contrast=1.1:saturation=1.05,vignette=PI/5',
    'warm': 'colorbalance=rs=.05:bs=-.05:rm=.09:gm=.02:bm=-.09,eq=saturation=1.1',
    'cool': 'colorbalance=rs=-.04:bs=.06:rm=-.08:bm=.09,eq=contrast=1.04',
    'vintage': 'curves=preset=vintage,eq=saturation=.8,vignette=PI/4.5,noise=alls=7:allf=t',
    'black and white': 'hue=s=0,eq=contrast=1.15',
}
CHANGES = {'cut': '', 'fade': 'fade', 'black': 'fadeblack', 'white': 'fadewhite', 'wipe': 'wipeleft', 'slide': 'slideleft', 'circle': 'circleopen',
           'zoom': 'zoomin', 'blur': 'hblur', 'cover': 'coverleft', 'reveal': 'revealleft', 'clock': 'radial', 'dissolve': 'dissolve', 'pixels': 'pixelize', 'doors': 'vertopen',
           'wipe right': 'wiperight', 'wipe up': 'wipeup', 'wipe down': 'wipedown', 'slide right': 'slideright', 'slide up': 'slideup', 'slide down': 'slidedown', 'diagonal': 'diagtl'}
MIX = ['fade', 'slide', 'circle', 'wipe']                 # what "mix" goes through in turn
AVOID = 0.4                                               # how sure to be before leaving something out. On real footage, matches above this were right
EFFECTS = {'none', 'zoom', 'slow', 'fast', 'slow zoom'}   # for every moment that has none of its own
DEFAULTS = {'folder': '.', 'title': '', 'subtitle': '', 'date': 'none', 'place': 'none', 'place on moments': 'off', 'end': '', 'music': 'auto', 'music start': '0', 'sound': '0', 'look': 'vivid', 'transition': 'cut', 'effect': 'none', 'photo zoom': 'on', 'shape': 'wide', 'upright fit': 'fill', 'for': 'youtube'}
CORNERS = ('top left', 'top right', 'bottom left', 'bottom right')      # where a picture in picture goes
SIZES = {'small': .25, 'medium': .33, 'large': .45}        # how much of the width it takes up
WAYS = {'fade': 'fades in and out', 'grow': 'grows to fill the screen', 'swap': 'changes places with the main picture'}
SIDES = {'left', 'middle', 'right', 'whole'}               # which part of a moment an upright clip keeps


class Problem(Exception):
    """Something the person can put right; shown without a traceback. fix says how, and details are for a bug report."""
    def __init__(self, what, fix='', details=''):
        super().__init__(str(what) + (f'\nWhat to do: {fix}' if fix else '') + (f'\nDetails: {details}' if details else ''))


def way_out(said):
    """What to do about something FFmpeg or the computer said."""
    for words, fix in (('No space left|not enough space', 'The disk is full. Free some space, or choose another folder to save in, then try again.'),
                       ('Permission denied|Access is denied', 'Choose another folder to save in, and close the file if it is open in another program.'),
                       ('moov atom|Invalid data|partial file|corrupt', 'The video may be damaged, or not finished copying. Copy it from the camera again, or take its moments off the clip.'),
                       ('No such file|Input/output error|network|not ready', 'Check the drive with your videos is connected and opens, then try again.')):
        if re.search(words, said, re.I):
            return fix
    return 'Try again. If it keeps happening, take moments off until it works to find the one that causes it, and report it at https://github.com/drak42/clip_creator/issues'


def tool(name):
    found = shutil.which(name)
    for d in BUNDLED:
        for n in (name, name + '.exe'):
            if not found and (Path(d) / n).is_file():
                found = str(Path(d) / n)
    if not found:
        raise Problem(f'{name} was not found. It does the video work.', {'nt': 'Open a terminal and run: winget install Gyan.FFmpeg', 'darwin': 'Open a terminal and run: brew install ffmpeg'}.get(
            'nt' if os.name == 'nt' else sys.platform, 'Open a terminal and run: sudo apt install ffmpeg') + '   Then close this and open it again. Installing Shotcut works too.')
    return found


def pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat, ImageChops
        return Image, ImageDraw, ImageFont, ImageFilter, ImageStat, ImageChops
    except ImportError:
        raise Problem('Pillow is missing.', 'Press Set up in the app, or run: python3 -m pip install -r requirements.txt')


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', errors='replace', cwd=cwd)
    if r.returncode:
        raise Problem(f'{Path(str(cmd[0])).stem} could not finish.', way_out(r.stderr), r.stderr.strip()[-1500:])
    return r.stdout


def hand_over(part, final):
    """Move a finished file to its folder, and give it that folder's permissions. On Windows it would keep those of the private
    temporary folder it was made in, so the person who made it might not be allowed to open it."""
    shutil.move(part, final)
    if os.name == 'nt' and subprocess.run(['icacls', str(final), '/reset', '/q'], stdin=subprocess.DEVNULL, capture_output=True).returncode:
        again = final.with_name(final.name + '.part')       # a new file gets them by itself
        shutil.copyfile(final, again)
        again.replace(final)


@contextmanager
def room(folder):
    """A temporary folder inside this one, with the same permissions."""
    d = Path(folder) / f'new-{os.getpid()}-{random.randrange(10**9)}'
    d.mkdir()
    try:
        yield d
    finally:
        shutil.rmtree(d, True)


def run_telling(cmd, tell, cwd=None):
    """Run FFmpeg, calling tell() with how many frames it has made so far."""
    with tempfile.TemporaryFile() as wrong:
        job = subprocess.Popen([str(cmd[0]), '-progress', 'pipe:1', '-nostats', *(str(c) for c in cmd[1:])], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=wrong, encoding='utf-8', errors='replace', cwd=cwd)
        try:
            for line in job.stdout:
                if line.startswith('frame=') and line[6:].strip().isdigit():
                    tell(int(line[6:]))
            job.wait()
        except BaseException:                               # such as Ctrl+C
            job.kill()
            job.wait()
            raise
        finally:
            job.stdout.close()
        if job.returncode:
            wrong.seek(0)
            said = wrong.read().decode('utf-8', 'replace').strip()
            raise Problem(f'{Path(str(cmd[0])).stem} could not finish.', way_out(said), said[-1500:])


class Progress:
    """Shows how far a job is, and roughly how long is left, on one line that keeps changing."""
    def __init__(self, total, things=''):
        self.total, self.things, self.began, self.told, self.shown = total, things, time.monotonic(), 0, ''

    def __enter__(self):
        return self

    def __call__(self, done):
        now, part = time.monotonic(), min(1, done / self.total)
        if part < 1 and now - self.told < 1:
            return
        gone, left = now - self.began, ''
        if part < 1 and gone > 10 and part > .02:
            wait = gone / part - gone
            left = ', less than a minute left' if wait < 50 else f', about {(m := round(wait / 60) or 1)} minute{"s" * (m > 1)} left'
        text = (f'  {done}/{self.total} {self.things}, ' if self.things else '  ') + f'{int(part * 100)}%{left}'
        if text != self.shown:
            print('\r' + text.ljust(len(self.shown)), end='', flush=True)
            self.told, self.shown = now, text

    def __exit__(self, *problem):
        if self.shown:
            print(flush=True)


def each(do, jobs, workers, things):
    """Do every job, a few at a time, showing how far it is."""
    out = []
    with ThreadPoolExecutor(workers) as ex, Progress(len(jobs), things) as far:
        for got in ex.map(do, jobs):
            out.append(got)
            far(len(out))
    return out


def few(names, most=3):
    """'a, b, c and 40 more', as a long list is no use to anyone."""
    return ', '.join(names[:most]) + (f' and {len(names) - most:,} more' if len(names) > most else '')


def count(n, thing):
    return f'{n:,} {thing}' + 's' * (n != 1)


def probed(path):
    """What probe() says, remembered from last time if the file hasn't changed."""
    return remember.known(path).get('info', lambda: probe(path))


def probe(path):
    if photos.is_photo(path):
        try:
            photos.load(path, (160, 160))                   # finds out if any of it is missing
        except photos.Unreadable as e:
            raise Problem(str(e))
        return {'photo': True, 'seconds': 0, 'fps': 0, 'hdr': False, 'audio': False}
    d = json.loads(run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,avg_frame_rate,color_transfer,width,height:stream_side_data=rotation:stream_tags=rotate',
                        '-of', 'json', path]))
    v = [s for s in d.get('streams', []) if s['codec_type'] == 'video']
    if not v or 'duration' not in d.get('format', {}):
        raise Problem(f'No video found in {path}', 'The file may be damaged, or hold only sound. Play it to check, and copy it from the camera again if it doesn\'t play.')
    n, _, m = v[0]['avg_frame_rate'].partition('/')
    fps = float(n) / float(m or 1) if float(m or 1) else 0
    turned = [x.get('rotation', 0) for x in v[0].get('side_data_list', [])] + [v[0].get('tags', {}).get('rotate', 0)]
    w, h = v[0].get('width') or 16, v[0].get('height') or 9
    if any(round(float(x)) % 180 for x in turned):          # phones save an upright video on its side, with a note to turn it
        w, h = h, w
    return {'seconds': float(d['format']['duration']), 'fps': fps or 30, 'wide': .98 < w / h / (16 / 9) < 1.02, 'ratio': w / h, 'hdr': v[0].get('color_transfer') in ('arib-std-b67', 'smpte2084'),
            'audio': any(s['codec_type'] == 'audio' for s in d['streams'])}


@lru_cache(1)
def sdr():
    """Filters that turn HDR, which many phones record, into ordinary colours. Without them it looks dull."""
    if not re.search(r' zscale .*', run([tool('ffmpeg'), '-hide_banner', '-filters'])):
        print('This FFmpeg can\'t convert HDR video, so colours from some phones may look dull.', flush=True)
        return ''
    return ',zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p'


@lru_cache(1)
def graphics():
    """Whether an NVIDIA graphics card can help. Trying it is the only sure way: FFmpeg lists it on computers without one too."""
    try:
        run([tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=25:d=0.2', '-pix_fmt', 'yuv420p', '-c:v', 'h264_nvenc', '-f', 'null', '-'])
        return True
    except Problem:
        return False


@lru_cache(1)
def card_name():
    try:
        return run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader']).splitlines()[0].strip()
    except (Problem, OSError, IndexError):
        return 'NVIDIA'


@lru_cache(1)
def changes():
    """The transitions this FFmpeg has. Older ones lack a few."""
    return set(re.findall(r'^\s+(\w+)\s+-?\d+\s', run([tool('ffmpeg'), '-hide_banner', '-h', 'filter=xfade']), re.M))


@lru_cache(1)
def steadier():
    """The best way this FFmpeg has to steady a video. vid.stab looks through it first, so it does better, but not every FFmpeg has it."""
    return 'vidstab' if re.search(r' vidstabtransform .*', run([tool('ffmpeg'), '-hide_banner', '-filters'])) else 'deshake'


def preview(path, start, long, out):
    """A small copy of part of a video that any browser can play, as many can't play what cameras record."""
    part = out.with_name(f'{out.stem}.part.mp4')
    colours = sdr() if probed(path)['hdr'] else ''
    for card in (['-hwaccel', 'cuda'], []) if graphics() else ([],):
        try:
            run([tool('ffmpeg'), '-v', 'error', '-y', *card, '-ss', f'{start:.3f}', '-t', f'{long:.3f}', '-i', path, '-map', '0:v:0', '-map', '0:a:0?',
                 '-vf', f"scale='min(854,iw)':-2{colours},fps=30,format=yuv420p", '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '26', '-g', '15',
                 '-c:a', 'aac', '-b:a', '96k', '-ac', '2', '-map_metadata', '-1', '-movflags', '+faststart', part])
            break
        except Problem:
            part.unlink(missing_ok=True)
            if not card:
                raise
    part.replace(out)


def backdrop(i, W, H):
    """Filters that put a video of another shape over a blurred, darker copy of itself, as photos.frame() does."""
    half = "lutyuv=y='16+(val-16)/2':u='128+(val-128)/2':v='128+(val-128)/2'"
    w, h = (240, 136) if W > H else (136, 240)
    return (f'format=yuv420p,setsar=1,split[f{i}][b{i}];[b{i}]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=6,'
            f'scale={W}:{H}:flags=bicubic,setsar=1,{half}[c{i}];[c{i}][f{i}]overlay=(W-w)/2:(H-h)/2')


def when_where(path):
    """The date and place a video was filmed: {'date': ..., 'place': ...}, each None if the video or photo doesn't say."""
    try:
        if photos.is_photo(path):
            return filmed.photo(*photos.details(path))
        d = json.loads(run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format_tags:stream=index,codec_tag_string:stream_tags=handler_name',
                            '-of', 'json', path]))
        tags, streams, track = d.get('format', {}).get('tags', {}), d.get('streams', []), b''
        gps = [s['index'] for s in streams if s.get('codec_tag_string') == 'gpmd']
        if gps and not any(tags.get(k) for k in filmed.HERE):
            track = subprocess.run([tool('ffmpeg'), '-v', 'error', '-t', '60', '-i', str(path), '-map', f'0:{gps[0]}', '-c', 'copy', '-f', 'data', '-'],
                                   stdin=subprocess.DEVNULL, capture_output=True).stdout
        return filmed.details(tags, bool(gps) or any('GoPro' in s.get('tags', {}).get('handler_name', '') for s in streams), track)
    except (Problem, photos.Unreadable, OSError, ValueError):
        return {'date': None, 'place': None, 'time': None}


def noted(f):
    """When and where it was filmed, as words, and the time it began, remembered."""
    k = remember.known(f)
    if any(n not in k.notes for n in ('filmed', 'place', 'began')):
        d = when_where(f)
        began = filmed.named(Path(f).name, d['time'])
        k.notes.update(filmed=filmed.line('auto', 'auto', [d]), place=filmed.places([d['place']] if d['place'] else []),
                       began=(began - datetime(1970, 1, 1)).total_seconds() if began else None)
        k.save()
    return k.notes


def in_order(files):
    """Videos, then photos, each in the order they were filmed. Any that don't say when come last, by folder and name."""
    each(noted, files, 4, 'dates and places')

    def when(f):
        began = noted(f)['began']
        return photos.is_photo(f), began is None, began or 0, f.parent, running_order(f)
    return sorted(files, key=when)


def steps(path):
    """'./Sunday/a.mp4' to ('Sunday', 'a.mp4'), so places can be typed for a file or for a folder."""
    text = unicodedata.normalize('NFC', str(path))
    return tuple(x for x in (text.replace('\\', '/') if os.name == 'nt' else text).split('/') if x not in ('', '.'))


def covers(top, file):
    """True if top is this file, or a folder it is in."""
    top = steps(top)
    return steps(file)[:len(top)] == top


def typed_place(where, file):
    """The place typed for this file, or for the nearest folder it is in. '' if there is none."""
    return max(((len(steps(top)), n, place) for n, (top, place) in enumerate(where) if covers(top, file)), default=(0, 0, ''))[2]


def where_line(text, at):
    """'Sunday | Woodhill Forest' to ('Sunday', 'Woodhill Forest')"""
    top, _, place = (x.strip() for x in text.partition('|'))
    if not top or not place:
        raise Problem(f'{at} is not right. It should look like: where: file or folder | the place')
    return top, place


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
    src, at, out, quick, width = job
    part = Path(out).with_name(f'{Path(out).stem}.{os.getpid()}.part.jpg')      # so a half-made picture is never kept
    # Reading only keyframes is much faster, but gives the wrong moment if they are far apart.
    for extra in ([['-skip_frame', 'nokey'], []] if quick else [[]]):
        try:
            run([tool('ffmpeg'), '-v', 'error', '-y', *extra, '-ss', f'{at:.2f}', '-i', src,
                 '-frames:v', '1', '-vf', f'scale={width}:-2', part])
        except Problem:
            continue
        if part.is_file():
            part.replace(out)
            return True
    return False


def score(paths, still=False):
    """Rate each frame 0-1: well lit, sharp, and different from the frames either side. Photos have no frames either side."""
    Image, _, _, ImageFilter, ImageStat, ImageChops = pillow()
    small = [Image.open(p).convert('L').resize((160, 90)) for p in paths]
    out = []
    for i, im in enumerate(small):
        light = ImageStat.Stat(im).mean[0]
        sharp = ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES).crop((2, 2, 158, 88))).mean[0]
        near = [ImageStat.Stat(ImageChops.difference(im, small[j])).mean[0] for j in (i - 1, i + 1) if 0 <= j < len(small)]
        change = .6 if still else min(1, (sum(near) / len(near) if near else 0) / 25)
        lit = 1 if 50 < light < 200 else 0.3 if 25 < light < 230 else 0
        out.append(round(lit * min(1, sharp / 40) * change, 3))
    return out


def look(files, every, workers, focus_on='', avoid=''):
    """Take pictures from each video and score them. Returns [(file, seconds, [{t, path, score, match}])].
    The pictures and scores are remembered, so the next look at the same videos is quick."""
    def first(f):
        try:
            return f, probed(f), remember.known(f).get('quick', lambda: close_keyframes(f))
        except Problem as e:
            return f, None, str(e).splitlines()[0]
    rows, jobs, step, had = [], [], f'{every:g}', 0
    for f, info, quick in each(first, files, workers, 'videos checked'):
        if not info:
            print('Skipping:', quick)
            continue
        times, t = [], min(every, info['seconds']) / 2
        while t < info['seconds']:
            times.append(t)
            t += every
        shots = [(t, remember.known(f).dir / f'{round(t * 100):08d}.jpg') for t in times]
        need = [(f, t, p, quick, 640) for t, p in shots if not p.is_file()]
        had += len(shots) - len(need)
        rows.append((f, info, shots))
        jobs += need
    print(f'{count(len(rows), "video")}, {count(len(jobs), "picture")} to take' + (f' ({had:,} remembered from before)' if had else ''), flush=True)
    if jobs:
        missed = sum(not good for good in each(grab, jobs, workers, 'pictures'))
        if missed:
            print(f'{missed} pictures could not be taken and are left out')

    def rate(row):
        f, info, shots = row
        there, k = [s for s in shots if s[1].is_file()], remember.known(f)
        found = k.notes.setdefault('scores', {})
        if len(there) < len(shots):                         # try the missing ones again next time
            marks = score([p for _, p in there])
        elif len(found.get(step, [])) == len(shots):
            marks = found[step]
        else:
            marks = found[step] = score([p for _, p in there])
            k.save()
        return f, info['seconds'], [{'t': t, 'path': p, 'score': m, 'known': k} for (t, p), m in zip(there, marks)]
    result = each(rate, rows, workers, 'videos rated')
    match([s for _, _, shots in result for s in shots], focus_on, avoid)
    return result


def match(shots, focus_on, avoid=''):
    """With a focus, score pictures by how well they show it. Anything to avoid scores nothing."""
    for s, m in zip(shots, matches(shots, focus_on)):
        s['match'] = m
        s['score'] = round(m * (0.4 + 0.6 * s['score']), 3)         # what is in the picture matters most
    for s, m in zip(shots, matches(shots, avoid)):
        if m >= AVOID:
            s.update(avoid=True, score=0)


def matches(shots, text, quiet=False):
    """How well each picture shows any of these words, 0 to 1. Empty without any words."""
    text = ', '.join(focus.words(text))
    if not text or not shots:
        return []
    had = lambda s: s['known'].notes.setdefault('match', {}).setdefault(text, {})
    todo, changed = [s for s in shots if s['path'].name not in had(s)], {}
    if todo:
        with Progress(len(todo), f'pictures checked for {text}') as far:
            def keep(i, m):
                k = todo[i]['known']
                had(todo[i])[todo[i]['path'].name] = m
                changed[id(k)] = k
                if len(changed) >= 50:                      # so stopping part way doesn't lose it all
                    save()
                if not quiet:
                    far(i + 1)

            def save():
                for k in changed.values():
                    k.save()
                changed.clear()
            try:
                focus.scores([s['path'] for s in todo], text, keep)
            except focus.Unavailable as e:
                raise Problem(str(e))
            finally:
                save()
    return [had(s)[s['path'].name] for s in shots]


def close_up(f, start, end):
    """A picture for every second of part of a video, as {second: path}. They are remembered too."""
    k = remember.known(f)
    start, end = max(0, math.floor(start)), math.ceil(min(end, probed(f)['seconds']))
    there = {n: k.dir / f's{n:06d}.jpg' for n in range(start, end)}
    need = [n for n, p in there.items() if not p.is_file()]
    if need:
        with room(k.dir) as t:
            for extra in ([['-skip_frame', 'nokey'], []] if k.get('quick', lambda: close_keyframes(f)) else [[]]):
                try:
                    run([tool('ffmpeg'), '-v', 'error', '-y', *extra, '-ss', need[0], '-t', need[-1] - need[0] + 1, '-i', f,
                         '-vf', 'fps=1:start_time=0,scale=640:-2', '-start_number', need[0], Path(t) / '%06d.jpg'])
                except Problem:
                    continue
                if any(Path(t).iterdir()):
                    break
            for p in Path(t).iterdir():
                if int(p.stem) in there:
                    p.replace(there[int(p.stem)])
    return {n: p for n, p in there.items() if p.is_file()}


def fetch(f, shot, longest):
    """Take the pictures follow() needs. It copes if they can't be taken."""
    try:
        return close_up(f, shot['t'] - longest, shot['t'] + longest)
    except (Problem, OSError):
        return {}


def fetch_all(films, longest, workers):
    """The same for many moments at once, [(file, shot)], without reading any part of a video twice."""
    parts = {}
    for f, shot in films:
        for minute in range(max(0, int(shot['t'] - longest)) // 60, int(shot['t'] + longest) // 60 + 1):
            low, high = parts.get((f, minute), (1e9, 0))
            parts[f, minute] = min(low, max(minute * 60, shot['t'] - longest)), max(high, min(minute * 60 + 60, shot['t'] + longest))

    def part(job):
        (f, _), (low, high) = job
        try:
            close_up(f, low, high)
        except (Problem, OSError):
            pass
    if parts:
        each(part, list(parts.items()), workers, 'parts looked at closely')


def action(pictures, t):
    """When the movement around time t starts and stops, or None if there isn't much. One still second doesn't end it, two do."""
    Image, _, _, _, ImageStat, ImageChops = pillow()
    small = {n: Image.open(p).convert('L').resize((160, 90)) for n, p in pictures.items()}
    moved = {n: ImageStat.Stat(ImageChops.difference(small[n], small[n + 1])).mean[0] for n in small if n + 1 in small}
    near = sorted(m for n, m in moved.items() if abs(n + .5 - t) <= 2)
    if not near:
        return None
    enough = max(2, near[len(near) // 2] * .35)         # how much counts as moving depends on the camera: on a car, or on a tripod
    busy = {n for n, m in moved.items() if m >= enough}
    here = min(busy, key=lambda n: abs(n + .5 - t), default=None)
    if here is None or abs(here + .5 - t) > 1.5:
        return None
    first = last = here
    while last + 1 in busy or last + 2 in busy:
        last += 1 if last + 1 in busy else 2
    while first - 1 in busy or first - 2 in busy:
        first -= 1 if first - 1 in busy else 2
    return first, last + 1


def follow(f, shot, moment, longest, focus_on='', avoid=''):
    """Stay with the action in a picture until it breaks: it stops, the focus goes, or something to avoid comes in.
    Returns (start, seconds), from about moment to longest, or None if what to avoid leaves too little."""
    t, total = shot['t'], math.floor(probed(f)['seconds'] * 10) / 10
    moment = min(moment, total)
    low = max(0, min(t - moment * .4, total - moment))
    start, end = low, low + moment                      # what it would be without following
    pictures = fetch(f, shot, longest)
    found = action(pictures, t) if longest > moment else None
    if found and min(total, found[1]) - found[0] > moment:
        first, last = found[0], min(total, found[1])
        start = max(first, min(max(first, low), last - longest))        # begin near the picture, or earlier if the action ends soon
        end = min(last, start + longest)
        low = max(start, min(low, end - moment))
    high = low + moment
    at = min(pictures, key=lambda n: abs(n - t), default=None)
    if at is not None and (focus_on or avoid):
        for way in (1, -1):
            edge = math.ceil(end) - 1 if way > 0 else math.floor(start)
            ahead = [n for n in sorted({*range(at, edge + way, 2 * way), edge}, reverse=way < 0) if n in pictures]
            shots = [{'path': pictures[n], 'known': shot['known']} for n in ahead]
            stop = [n - way for n, m in zip(ahead, matches(shots, avoid, True)) if m >= AVOID][:1]
            seen = [m >= AVOID for m in matches(shots, focus_on, True)]
            gone = [n for n, a, b in zip(ahead, seen, seen[1:]) if not a and not b][:1]         # missing once may be a mistake
            if way > 0:
                end = min([end, *stop, *(max(high, n) for n in gone)])
            else:
                start = max([start, *stop, *(min(low, n) for n in gone)])
    start, end = math.ceil(start * 10 - 1e-6) / 10, math.floor(end * 10 + 1e-6) / 10
    return (start, round(end - start, 1)) if end - start >= min(moment, 2) - .15 else None


def look_at_photos(files, workers, focus_on='', avoid=''):
    """The same as look(), for photos. Each is one moment, which can be any length."""
    def small(f):
        k = remember.known(f)
        out = k.dir / 'photo.jpg'
        if 'still' in k.notes and out.is_file():
            return out, ''
        try:
            im = photos.load(f, (640, 640))
        except photos.Unreadable as e:
            return None, str(e)
        if max(im.size) < 480:
            return None, f'{f.name} is too small to fill the screen.'
        im.thumbnail((640, 640))
        part = k.dir / f'photo.{os.getpid()}.part.jpg'
        im.save(part, quality=85)
        part.replace(out)
        k.notes['still'] = score([out], still=True)[0]
        k.save()
        return out, ''
    made = each(small, files, min(4, workers), 'photos')
    for _, why in made:
        if why:
            print('Skipping:', why)
    shots = []
    for f, (out, _) in zip(files, made):
        if out:
            k = remember.known(f)
            shots.append((f, {'t': 0, 'path': out, 'score': k.notes['still'], 'known': k}))
    print(count(len(shots), 'photo'), flush=True)
    match([s for _, s in shots], focus_on, avoid)
    return [(f, 0, [s]) for f, s in shots]


def videos(folder, leave_out=lambda d: False, kinds=VIDEO):
    """Every video in a folder and the folders inside it, except hidden ones and a NAS's own (@eaDir, #recycle)."""
    def failed(e):
        if Path(e.filename) == folder:                  # a folder inside that can't be read is passed over
            raise e
    found = []
    for at, folders, names in os.walk(folder, onerror=failed):
        folders[:] = [d for d in folders if d[0] not in '.@#' and not leave_out(Path(at, d))]
        found += [Path(at, n) for n in names if Path(n).suffix.lower() in kinds and not n.startswith('.')]
    return sorted(p for p in found if p.is_file())


def scan(a):
    folder = Path(a.folder).expanduser().resolve()
    if not folder.is_dir():
        raise Problem(f'Folder not found: {folder}', 'Check the name. If it is on a network or USB drive, check the drive is connected and opens.')
    pillow()
    mine = [Path(__file__).resolve().parent / 'music']
    if a.music:
        mine.insert(0, Path(a.music).expanduser().resolve())
        if not mine[0].is_dir():
            raise Problem(f'Music folder not found: {mine[0]}')
    files = videos(folder, kinds=VIDEO | photos.KINDS if a.photos == 'yes' else VIDEO)
    if a.only:
        files = [p for p in files if any(o.lower() in p.name.lower() for o in a.only)]
    if not files:
        raise Problem(f'No videos{" or photos" if a.photos == "yes" else ""} found in {folder}', 'Empty the "Only names with" box (--only), or check the names.' if a.only else 'Check it is the right folder. It can use ' + ', '.join(sorted(x[1:].upper() for x in VIDEO)) + ' videos.')
    files, copies = remember.no_repeats(files)
    if copies:
        print(f'Left out {count(len(copies), "exact repeat")}: {few([p.name for p in copies])}')
    files = in_order(files)
    pics = [f for f in files if photos.is_photo(f)]
    films = [f for f in files if not photos.is_photo(f)]
    rows = look(films, a.every, a.jobs, a.focus, a.avoid) if films else []
    rows += look_at_photos(pics, a.jobs, a.focus, a.avoid) if pics else []
    best = [[{'score': s['score']} for s in shots] for _, _, shots in rows]
    stars = in_turn(best)
    if a.suggest and films and (a.longest > 4 or a.avoid):
        stars = follow_stars(rows, stars, a)
    page = write_page(Path(a.out), folder, rows, stars[:a.suggest], a.focus, mine, avoid=a.avoid)
    print(f'\nOpen this page and click the moments you want:\n  {page}')


def unused(found, t, taken, least):
    """The part of what follow() found that no other moment has, around time t. None if that is less than least."""
    if not found:
        return None
    start = max([found[0], *(y for x, y in taken if y <= t)])
    end = min([found[0] + found[1], *(x for x, y in taken if x >= t)])
    return (round(start, 1), round(end - start, 1)) if end - start >= least - .05 else None


def follow_stars(rows, stars, a):
    """Choose what to star, each staying with its action, and never the same action twice."""
    films = [(rows[n][0], rows[n][2][i]) for n, i in stars if not photos.is_photo(rows[n][0])][:a.suggest]
    longest = max(4, a.longest)
    fetch_all(films, longest, a.jobs)
    chosen, spans = [], {}
    with Progress(a.suggest, 'starred moments followed') as far:
        for n, i in stars:
            if len(chosen) >= a.suggest:
                break
            f, _, shots = rows[n]
            if not photos.is_photo(f):
                taken, t = spans.setdefault(n, []), shots[i]['t']
                got = None if any(x <= t <= y for x, y in taken) else unused(follow(f, shots[i], 4, longest, a.focus, a.avoid), t, taken, 2)
                if not got:
                    continue
                taken.append((got[0], got[0] + got[1]))
                shots[i].update(start=got[0], long=got[1])
            chosen.append((n, i))
            far(len(chosen))
    return chosen


def beside(picture, out):
    """Put a remembered picture next to the page, without using more space if possible."""
    out.unlink(missing_ok=True)                         # never write through it, as it can be the same file
    try:
        os.link(picture, out)
    except OSError:
        shutil.copyfile(picture, out)


def write_page(out, folder, rows, stars, focus_on, mine, picks=None, settings=None, avoid=''):
    """Make the page to pick moments from. stars is [(video, picture)]. picks and settings are what it starts with, if anything."""
    out, words = out.expanduser().resolve(), wording(Path(__file__).resolve().parent)
    for d in ('frames', 'tunes', 'looks'):
        (out / d).mkdir(parents=True, exist_ok=True)
    stars, data, where, used = set(stars), [], {}, set()
    for n, (f, long, shots) in enumerate(rows):
        still, some, about = photos.is_photo(f), [], noted(f)
        for i, s in enumerate(shots):
            name = f'photo_{n:05d}.jpg' if still else f'{n:03d}_{i:05d}.jpg'
            beside(s['path'], out / 'frames' / name)
            used.add(name)
            where[id(s)] = n, i
            some.append({'t': round(s['t'], 1), 'img': 'frames/' + name, 'score': s['score'], 'star': (n, i) in stars, **{k: s[k] for k in ('avoid', 'start', 'long') if k in s}})
        data.append({'file': f.relative_to(folder).as_posix(), 'photo': still, 'seconds': math.floor(long * 10 + 1e-6) / 10, 'filmed': about['filmed'], 'place': about['place'], 'began': about['began'], 'shots': some})
    for p in (out / 'frames').iterdir():                # pictures for the page this one replaces
        if re.fullmatch(r'(\d{3,}|photo)_\d{5}\.jpg', p.name) and p.name not in used:
            p.unlink(missing_ok=True)
    shutil.rmtree(out / 'plays', True)                  # moments that were played on it
    music = [{'name': label, 'path': key, 'url': f'tunes/{key}.wav'} for key, label in TUNES.items()]
    for key in TUNES:
        if not (out / 'tunes' / f'{key}.wav').is_file():
            tune(out / 'tunes' / f'{key}.wav', 12, key)
    looks = []
    sample = max(((not d['photo'], s['score'], s['img']) for d in data for s in d['shots']), default=None)
    if sample:                                          # show each look on one of the person's own pictures
        for name, filters in LOOKS.items():
            pic = f'looks/{name.replace(" ", "-")}.jpg'
            run([tool('ffmpeg'), '-v', 'error', '-y', '-i', out / sample[2], '-vf', filters, '-frames:v', '1', out / pic])
            looks.append({'name': name, 'img': pic})
    blob = json.dumps({'folder': str(folder), 'made': int(time.time()), 'focus': focus_on, 'avoid': avoid, 'videos': data, 'wording': words, 'looks': looks, 'transitions': [*CHANGES, 'mix'],
                       'tunes': music, 'songs': songs(mine), 'settings': settings,
                       'picked': [[*where[id(s)], start, long] for _, start, long, s in picks or []]}).replace('<', '\\u003c')
    page = (Path(__file__).resolve().parent / 'pick.html').read_text(encoding='utf-8')
    (out / 'pick.html').write_text(page.replace('/*DATA*/null', blob), encoding='utf-8')
    remember.tidy()
    return out / 'pick.html'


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

def check(s, base):
    """Check the settings and turn them into numbers and paths. Paths are taken from base."""
    try:
        s['sound'] = float(s['sound'].rstrip('%')) / 100
    except ValueError:
        raise Problem('sound must be a number from 0 to 100')
    if not 0 <= s['sound'] <= 1:
        raise Problem('sound must be a number from 0 to 100')
    s['for'] = s['for'].lower().replace(',', ' ').split()
    if not s['for'] or set(s['for']) - {'youtube', 'whatsapp'}:
        raise Problem('for must be youtube, whatsapp, or both')
    for k, allowed in (('look', LOOKS), ('transition', [*CHANGES, 'mix']), ('effect', sorted(EFFECTS)), ('photo zoom', ('on', 'off')), ('place on moments', ('on', 'off')),
                       ('shape', ('wide', 'upright')), ('upright fit', ('fill', 'whole'))):
        s[k] = ' '.join(s[k].lower().split()) or DEFAULTS[k]
        if s[k] not in allowed:
            raise Problem(f'{k} must be one of: {", ".join(allowed)}')
    for k in ('date', 'place'):
        s[k] = s[k].strip() or 'none'
    try:
        s['music start'] = seconds(s['music start'] or '0')
    except ValueError:
        raise Problem('music start must be a time, such as 0:45')
    s['music'] = tracks(s['music'], base)
    if not s['music'] or s['music'][0] in TUNES:
        s['music start'] = 0
    elif s['music start'] >= song_length(s['music'][0]):
        raise Problem('music start is after the end of the music.', f'Use a time before {clock(song_length(s["music"][0]))}, or 0:00 to start at the beginning.')


def tracks(text, base):
    """'calm | song.mp3 | a folder' to a list of tunes and files, in the order to play them. Empty for no music."""
    out = []
    for part in text.split('|'):
        part = part.strip().strip('"\'')                     # copied paths often come with quote marks
        if part.lower() in TUNES:
            out.append(part.lower())
        elif part and part.lower() != 'none':
            p = (base / Path(part).expanduser()).resolve()
            inside = [Path(x['path']) for x in songs([p])] if p.is_dir() else [p]
            if not inside:
                raise Problem(f'There is no music in {p}')
            out += inside
    for p in dict.fromkeys(out):
        if p not in TUNES:
            if not p.is_file():
                raise Problem(f'Music not found: {p}', 'Choose the song again on the page. If it is on a network or USB drive, check the drive is connected.')
            song_length(p)
    return out


@lru_cache(1000)
def song_length(path):
    d = json.loads(run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration:stream=codec_type', '-of', 'json', path]))
    if not any(x['codec_type'] == 'audio' for x in d.get('streams', [])):
        raise Problem(f'There is no sound in {path}', 'Choose another song.')
    return float(d.get('format', {}).get('duration', 1e9))


def effects(text):
    """'slow zoom' to {'speed': 0.5, 'zoom': True, 'replay': False}"""
    out = {'speed': 1.0, 'zoom': False, 'replay': False}
    for w in text.lower().split():
        if w in ('zoom', 'replay'):
            out[w] = True
        elif w != 'none':
            out['speed'] = {'slow': 0.5, 'fast': 2.0}.get(w) or float(w.rstrip('x'))
    if not 0.25 <= out['speed'] <= 8:
        raise ValueError(text)
    return out


def inset_line(text, at):
    """'second.mp4 | 1:20 | top left small grow' to {'file', 'start', 'corner', 'size', 'way'}"""
    p = [x.strip() for x in text.split('|')]
    try:
        words = ' '.join(p[2].lower().split()) if len(p) > 2 else ''
        corner = next((c for c in CORNERS if c in words), 'bottom right')
        rest = words.replace(corner, '').split()
        size, way = [w for w in rest if w in SIZES], [w for w in rest if w in WAYS]
        if not p[0] or len(p) > 3 or len(size) > 1 or len(way) > 1 or len(size) + len(way) != len(rest):
            raise ValueError
        return {'file': p[0], 'start': seconds(p[1]), 'corner': corner, 'size': (size or ['medium'])[0], 'way': (way or ['fade'])[0]}
    except (ValueError, IndexError):
        raise Problem(f'{at} is not right: inset: {text.strip()}', 'It should look like:  inset: second.mp4 | 1:20 | bottom right medium fade')


def fit_inset(c, info, notes):
    """Check there is enough of the second video for this moment's picture in picture, and say how long it can show."""
    p, text = c.get('inset'), ''
    if not p:
        return c
    i, long = info[p['path']], c['length']
    have = (i['seconds'] - p['start']) / c['speed']
    if info[c['path']].get('photo') or i.get('photo'):
        p, text = None, 'Picture in picture only works with two videos, so it was left off.'
    elif have < min(1, long / 2):
        p, text = None, f'{p["file"]} has ended by {clock(p["start"])}, so its picture in picture was left off {c["file"]} at {clock(c["start"])}. Choose an earlier start for it.'
    else:
        if have < long - .1 and p['way'] != 'fade':
            text = f'{p["file"]} ends too soon to fill the screen, so it fades out instead, on {c["file"]} at {clock(c["start"])}.'
            p = {**p, 'way': 'fade'}
        p = {**p, 'shown': min(long, have)}
    if text and text not in notes:
        notes.append(text)
    return {**c, 'inset': p}


def finish(clips, everywhere, info, photo_zoom=True, notes=None):
    """Apply the effect meant for every moment, fit each one in its video, and add the replays. What was changed is added to notes."""
    out, notes = [], [] if notes is None else notes
    for c in clips:
        if info[c['path']].get('photo'):                    # there is nothing to speed up or play again
            if c['speed'] != 1 or c['replay'] or c.get('steady'):
                notes.append(f'{c["file"]} is a photo, so it is shown without slow, fast, replay or steady. They are only for videos.')
                c = {**c, 'speed': 1.0, 'replay': False, 'steady': False, 'own': c['zoom']}
            out.append(c if c['own'] else {**c, 'zoom': photo_zoom})
            continue
        have = info[c['path']]['seconds']
        if not c['own']:
            c = {**c, **effects(everywhere)}
            spare = c['length'] * c['speed']                # speeding up needs more video: start earlier, or don't speed up
            if c['speed'] > 1 and c['start'] + spare > have:
                c = {**c, 'start': have - spare} if have >= spare else {**c, 'speed': 1.0}
        need = c['length'] * c['speed']
        over = need - (have - c['start'])                   # how far it runs past the end of the video
        if over > .05 and have >= need:
            if over > .25:                                  # less than that can't be seen, so it isn't worth saying
                notes.append(f'{c["file"]} ends at {clock(have)}, so the moment at {clock(c["start"])} starts at {clock(have - need)} instead, to fit its {c["length"]:g} seconds in.')
            c = {**c, 'start': have - need}
        elif over > .05:
            fits = math.floor(have / c['speed'] * 10 + 1e-6) / 10
            if fits < .5:
                notes.append(f'{c["file"]} is only {have:.1f} seconds long, which is too short to use, so it was left out.')
                continue
            notes.append(f'{c["file"]} is only {clock(have)} long, so its moment lasts {fits:g} seconds instead of {c["length"]:g}.')
            c = {**c, 'start': 0, 'length': fits}
        out.append(c)
        if c['replay']:                                     # its own transition comes after the replay
            out[-1] = {**c, 'then': ''}
            out.append({**c, 'length': c['length'] * c['speed'] * 2, 'speed': 0.5, 'caption': 'Replay'})
    return [fit_inset(c, info, notes) for c in out]


def read_plan(path, notes=None):
    """The settings and moments in a plan. With notes, moments whose file is gone are left out and noted there, if others are left."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise Problem(f'Plan not found: {path}', 'Save it from the page again, or choose another.')
    s, clips, where = dict(DEFAULTS), [], []
    for n, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        k, colon, v = line.partition(':')
        if colon and k.strip().lower() == 'where':
            where.append(where_line(v, f'Line {n} of the plan'))
            continue
        if colon and k.strip().lower() in ('then', 'inset'):    # these belong to the moment above them
            k, v = k.strip().lower(), ' '.join(v.split())
            if not clips:
                raise Problem(f'Line {n} of the plan comes before any moment: {line}', 'Put it under the moment it is for.')
            if k == 'inset':
                clips[-1]['inset'] = inset_line(v, f'Line {n} of the plan')
            elif v.lower() in (*CHANGES, 'mix'):
                clips[-1]['then'] = v.lower()
            else:
                raise Problem(f'Line {n} of the plan is not right: {line}', f'Use one of: {", ".join(CHANGES)}')
            continue
        if '|' in line and k.strip().lower() not in s:
            p = [x.strip() for x in line.split('|')]
            try:
                clip = {'file': p[0], 'start': seconds(p[1]), 'length': seconds(p[2]),
                        'caption': '|'.join(line.split('|')[4:]).strip()}
                said = p[3].lower().split() if len(p) > 3 else []
                side, rest = [w for w in said if w in SIDES], [w for w in said if w not in SIDES and w != 'steady']
                clip.update(effects(' '.join(rest)), own=bool(rest), side=side[0] if side else '', steady='steady' in said)
                if len(side) > 1 or not p[0] or clip['length'] < 0.5:
                    raise ValueError
            except (ValueError, IndexError):
                raise Problem(f'Line {n} of the plan is not right: {line}\n'
                              'It should look like: video.mp4 | 2:15 | 5   (then, if you like, | slow, fast, zoom, replay or steady, and | a caption)')
            clips.append(clip)
            continue
        if not colon or k.strip().lower() not in s:
            raise Problem(f'Line {n} of the plan is not understood: {line}', 'Put # in front of the line to leave it out, or check its spelling against "All the settings" in the user guide.')
        s[k.strip().lower()] = v.strip()
    if not clips:
        raise Problem('The plan has no moments in it.', 'Pick at least one on the page, then save the plan or build it again.')
    check(s, path.parent)
    s['where'] = where
    base = (path.parent / Path(s['folder']).expanduser()).resolve()
    if not base.is_dir():
        raise Problem(f'The folder with your videos was not found: {base}', 'If it is on a network or USB drive, check the drive is connected and opens, then try again. If you moved the videos, look through them again, or change the folder line in the plan.')
    for c in clips:
        c['path'] = base / c['file']
        if c.get('inset'):
            c['inset']['path'] = base / c['inset']['file']
    there = {p: p.is_file() for c in clips for p in used(c)}
    gone = [c for c in clips if not there[c['path']]]
    if gone and (notes is None or len(gone) == len(clips)):
        raise Problem(f'{"Photo" if photos.is_photo(gone[0]["path"]) else "Video"} not found: {gone[0]["path"]}', 'Put it back, or take its moments off the clip. If it was renamed or moved, look through the folder again.')
    lost = {p: 'was not found' for p, found in there.items() if not found}
    if lost and notes is None:
        raise Problem(f'Video not found: {next(iter(lost))}', 'Put it back, or take its picture in picture off.')
    return s, without(clips, lost, notes) if lost else clips


def used(c):
    """The files a moment needs."""
    return [c['path'], c['inset']['path']] if c.get('inset') else [c['path']]


def without(clips, bad, notes):
    """The moments that don't come from a bad file. bad is {path: what is wrong with it}."""
    for p, why in bad.items():
        lost = [c for c in clips if c['path'] == p]
        if not lost:                                        # only a picture in picture
            notes.append(f'{p.name} {why}, so its picture in picture was left off.')
            continue
        notes.append(f'{lost[0]["file"]} {why}, so {"its moment was" if len(lost) == 1 else f"its {len(lost)} moments were"} left out.')
    return [{**c, 'inset': None} if c.get('inset') and c['inset']['path'] in bad else c for c in clips if c['path'] not in bad]


# ---------------------------------------------------------------- titles and music

def card(path, big, small='', note='', middle=False, caption=False, plain=False, size=(1920, 1080)):
    Image, ImageDraw, ImageFont, *_ = pillow()
    name = next((f for f in FONTS if Path(f).is_file()), None)
    font = lambda n: ImageFont.truetype(name, n) if name else ImageFont.load_default(n)
    W, H = size
    im = Image.new('RGBA', size)
    # On an upright clip, keep clear of the buttons and names that YouTube and Instagram put over it.
    room, left, top, foot = (1600, 140, 70, 1000) if W > H else (840, 120, 220, H - 440)
    d = ImageDraw.Draw(im)
    if not small:                                       # the date and place take the smaller line's spot
        small, note = note, ''
    size = 58 if caption or plain else 84
    while size > 30 and d.textlength(big, font(size)) > room:
        size -= 4
    sub = 42
    while sub > 20 and d.textlength(small, font(sub)) > room:
        sub -= 2
    tiny = 36
    while tiny > 20 and d.textlength(note, font(tiny)) > room:
        tiny -= 2
    w = max(d.textlength(big, font(size)), d.textlength(small, font(sub)) if small else 0, d.textlength(note, font(tiny)) if note else 0)
    h = 100 if caption or plain else 245 if note else 190 if small else 140
    x = (W - w) / 2 if middle else left
    y = (H - h) / 2 if middle else top if caption else foot - h      # captions sit at the top, clear of the title
    d.rounded_rectangle((x - 50, y, x + w + 50, y + h), 22, (12, 18, 24, 205))
    d.rectangle((x - 50, y + (18 if caption or plain else 24), x - 40, y + h - (18 if caption or plain else 24)), (255, 112, 32, 255))
    d.text((x, y + (50 if caption or plain else 70)), big, (255, 255, 255), font(size), 'lm')
    if small:
        d.text((x, y + 145), small, (205, 211, 219), font(sub), 'lm')
    if note:
        d.text((x, y + 201), note, (255, 160, 100), font(tiny), 'lm')
    im.save(path)
    return x + w + 50                                   # how far across it reaches


def corner(path, text, reach=0, size=(1920, 1080)):
    """A small label at the top right. It goes lower if a caption reaches across to it."""
    Image, ImageDraw, ImageFont, *_ = pillow()
    name = next((f for f in FONTS if Path(f).is_file()), None)
    font = lambda n: ImageFont.truetype(name, n) if name else ImageFont.load_default(n)
    W, H = size
    im = Image.new('RGBA', size)
    d = ImageDraw.Draw(im)
    size, top = 36, 70 if W > H else 220
    while size > 20 and d.textlength(text, font(size)) > 800:
        size -= 2
    x = W - 120 - d.textlength(text, font(size))
    y = top + 120 if reach > x - 50 else top
    d.rounded_rectangle((x - 30, y, W - 90, y + 64), 16, (12, 18, 24, 205))
    d.text((x, y + 32), text, (255, 255, 255), font(size), 'lm')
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


def clip_outlasts(music, total):
    return song_length(music) < total - .5


def medley(path, music, start, total, tmp):
    """Play several tracks one after another, each fading into the next, as far as is needed. Returns how many were."""
    args, g, n, far, last = [], [], 0, 0, ''
    for m in music:
        skip = start if n == 0 else 0
        if m in TUNES:
            if not (tmp / f'{m}.wav').is_file():
                tune(tmp / f'{m}.wav', 60, m)
            m, long = tmp / f'{m}.wav', 60
        else:
            long = song_length(m) - skip
        fade = min(2, long / 4, far / 4)                    # nothing to fade from at the start
        args += ['-ss', f'{skip:.3f}', '-i', m]
        g.append(f'[{n}:a:0]aresample=44100,aformat=sample_fmts=s16:channel_layouts=stereo[a{n}]')
        if n:
            g.append(f'[{last}][a{n}]acrossfade=d={fade:.3f}[m{n}]')
        last, n, far = f'm{n}' if n else 'a0', n + 1, far + long - fade
        if far >= total:
            break
    run([tool('ffmpeg'), '-v', 'error', '-y', *args, '-filter_complex', ';'.join(g), '-map', f'[{last}]', '-t', f'{total:.3f}', path])
    return n


# ---------------------------------------------------------------- make

def free_name(p):
    n, q = 2, p
    while q.exists():
        q, n = p.with_name(f'{p.stem}-{n}{p.suffix}'), n + 1
    return q


def intro(s, found):
    """The date and place line for the start of the clip."""
    want = [k for k in ('date', 'place') if s[k].lower() == 'auto']
    for k in want:
        if not any(f[k] for f in found):
            print(f'No {k} was found in them, so none is shown. You can type one instead.', flush=True)
    note = filmed.line(s['date'], s['place'], found)
    if note:
        print(f'On the intro: {note}', flush=True)
    return note


def in_pieces(lengths, most=8, least=4, videos=None):
    """Split a clip into runs of moments, so a long one needs no more memory than a short one. Returns [(first, after last)].
    videos is how many each moment needs open at once, if it isn't one. Each run lasts long enough to hold the title, or the end title and the fade out."""
    out, a = [], 0
    for b in range(1, len(lengths) + 1):
        if sum(videos[a:b] if videos else [1] * (b - a)) >= most and sum(lengths[a:b]) >= least:
            out.append((a, b))
            a = b
    if a < len(lengths):
        if out and sum(lengths[a:]) < least:
            a = out.pop()[0]
        out.append((a, len(lengths)))
    return out


def make(a):
    notes = []
    s, clips = read_plan(a.plan, notes)
    files = {p for c in clips for p in used(c)}
    print(f'Checking {len(files)} file{"s" * (len(files) > 1)}...', flush=True)
    info, bad = {}, {}
    for p in files:
        try:
            info[p] = probe(p)
        except Problem as e:
            bad[p] = 'could not be opened, as it may be damaged or not finished copying'
            first = e
    if bad and not info:
        raise first
    clips = finish(without(clips, bad, notes), s['effect'], info, s['photo zoom'] == 'on', notes)
    for text in notes:
        print(f'Fixed: {text}', flush=True)                 # the app and the page show these again at the end
    if not clips:
        raise Problem('None of the moments could be used.', 'The lines above say why. Pick others, then build it again.')
    fps = min(60, max(24, round(next((info[c['path']]['fps'] for c in clips if info[c['path']]['fps']), 30))))
    if a.draft:
        fps = min(fps, 25)
    kinds = ['draft'] if a.draft else list(dict.fromkeys(s['for']))
    step = 2 if 'whatsapp' in kinds and fps >= 48 else 1    # WhatsApp gets every second frame of a fast video
    starts, at = [0], 0                                     # in frames, so nothing drifts where pieces are joined
    for c in clips:
        at += c['length']
        starts.append(max(starts[-1] + step, step * round(at * fps / step)))
    clips = [{**c, 'length': (y - x) / fps} for c, x, y in zip(clips, starts, starts[1:])]
    n, total = len(clips), starts[-1] / fps
    W, H = (960, 540) if a.draft else (1920, 1080)
    upright, paper = s['shape'] == 'upright', {}
    if upright:
        W, H, paper = H, W, {'size': (1080, 1920)}
        if total > 180:
            print('This is over 3 minutes, so YouTube will not show it as a Short.', flush=True)
    rate = min(4000, int(15 * 8 * 1000 / total) - 140)      # aim to stay under 16 MB
    if 'whatsapp' in kinds and rate < 300:
        raise Problem(f'This clip is {clock(total)} long, which is too long for WhatsApp.', 'Take moments off until it is under about 4 minutes, or make it for YouTube only.')
    outdir = Path(a.out).expanduser() if a.out else Path(a.plan).expanduser().resolve().parent
    outdir.mkdir(parents=True, exist_ok=True)
    stem = Path(a.plan).stem
    # During a transition the last moment runs on a little, so moments still change on the beat and the length stays the same.
    joins = [c.get('then') or s['transition'] for c in clips[:-1]]
    joins = [MIX[i % len(MIX)] if j == 'mix' else j for i, j in enumerate(joins)]
    missing = {j for j in joins if j != 'cut' and CHANGES[j] not in changes()}
    if missing:
        print(f'Fixed: This FFmpeg is too old for {", ".join(sorted(missing))} between moments, so slide is used instead. A newer FFmpeg has them all.', flush=True)
        joins = ['slide' if j in missing else j for j in joins]
    over = 0 if set(joins) <= {'cut'} else max(1, round(min(0.5, min(c['length'] for c in clips) / 3) * fps)) / fps

    overs = [0 if j == 'cut' else over for j in joins] + [0]
    quick = not getattr(a, 'processor', False) and graphics()        # an NVIDIA graphics card does the slowest parts much faster
    print(f'Using: graphics card ({card_name()})' if quick else 'Using: processor', flush=True)

    cards = []
    each_place = s['place on moments'] == 'on'
    found = {p: when_where(p) for p in dict.fromkeys(c['path'] for c in clips)} if each_place or 'auto' in (s['date'].lower(), s['place'].lower()) else {}
    for p, file in dict.fromkeys((c['path'], c['file']) for c in clips):
        typed = typed_place(s['where'], file)
        if typed and found:
            found[p] = {**found[p], 'place': (typed, '')}
    for top, place in s['where']:
        if not any(covers(top, c['file']) for c in clips):
            print(f'No moment is from "{top}", so its place, {place}, is not used.', flush=True)
    note = intro(s, list(found.values()))
    spots = [filmed.places([found[c['path']]['place']]) if each_place and found[c['path']]['place'] else '' for c in clips]
    lost = sum(not f['place'] for f in found.values())
    if each_place:
        print(f'Place on each moment: {len(found) - lost} of {count(len(found), "file")} have one.' + (' The rest show no place.' if lost else ''), flush=True)
    if lost and (each_place or s['place'].lower() == 'auto'):
        print('To show a place for those, type it on the page, or add a line to the plan such as:  where: . | Woodhill Forest', flush=True)
    if s['title'] or note:
        cards.append((s['title'] or note, s['subtitle'] if s['title'] else '', {'note': note} if s['title'] else {'plain': True}, min(0.5, total / 4), min(3.5, total - 0.5)))
    if s['end']:
        cards.append((s['end'], '', {'middle': True}, max(0, total - 3.5), min(3.5, total)))
    cards += [(c['caption'], '', {'caption': True}, at / fps, c['length']) for c, at in zip(clips, starts) if c['caption']]

    def moment(i, k, tmp):
        """The input for moment i, and the filters that turn input k into its pictures."""
        c = clips[i]
        long = c['length'] + overs[i]
        big = 1 if a.draft else 2                           # zooming a larger picture moves more smoothly
        side = (c['side'] or ('whole' if s['upright fit'] == 'whole' else 'middle')) if upright else 'whole'
        if info[c['path']].get('photo'):
            pic = tmp / f'photo{i}.png'
            if not pic.is_file():
                try:
                    photos.frame(c['path'], pic, (W * big, H * big) if c['zoom'] else (W, H), c['zoom'], side)
                except photos.Unreadable as e:
                    raise Problem(str(e))
            move = (f'zoompan=z=\'1+{photos.GROW - 1:.2f}*min(1,on/{long * fps:.1f})\':x=\'iw/2-iw/zoom/2\':y=\'ih/2-ih/zoom/2\''
                    f':d={math.ceil(long * fps) + 1}:s={W}x{H}:fps={fps}' if c['zoom'] else f'tpad=stop_mode=clone:stop_duration={long + 1:.3f}')
            return ['-i', pic], (f'[{k}:v:0]scale=out_color_matrix=bt709:out_range=tv,format=yuv444p,{move},setsar=1,fps={fps},{LOOKS[s["look"]]},'
                                 f'format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={round(long * fps)}')
        zoom = (f',scale={W * big}:{H * big},zoompan=z=\'1+0.15*min(1,on/{long * fps:.1f})\':x=\'iw/2-iw/zoom/2\':y=\'ih/2-ih/zoom/2\''
                f':d=1:s={W}x{H}:fps={fps}' if c['zoom'] else '')
        source = ['-threads', '2', *(['-hwaccel', 'cuda'] if quick else []), '-ss', f'{c["start"]:.3f}', '-t', f'{long * c["speed"]:.3f}', '-i', c['path']]

        def steadied(size):
            """Filters that take out the shake, for pictures already made this size."""
            if not c.get('steady'):
                return ''
            if steadier() == 'deshake':
                return ',format=yuv420p,deshake=rx=64:ry=64:edge=mirror'
            name = f'steady{i}.trf'                         # FFmpeg runs in tmp, so the name needs no awkward characters
            if not (tmp / name).is_file():
                run([tool('ffmpeg'), '-v', 'error', *source, '-map', '0:v:0', '-vf', f'{size},format=yuv420p,vidstabdetect=shakiness=6:accuracy=15:result={name}', '-f', 'null', '-'], tmp)
            return (f',format=yuv420p,vidstabtransform=input={name}:smoothing={max(5, round(info[c["path"]]["fps"] / 2))}'
                    f':maxshift={min(W, H) // 7}:maxangle=0.15:optzoom=1:interpol=bicubic')

        def laid_out(path, k, side, steadied):
            colours = sdr() if info[path]['hdr'] else ''
            if side != 'whole':                             # fill the screen, and lose what doesn't fit
                across = {'left': '0', 'middle': '(iw-ow)/2', 'right': 'iw-ow'}[side]
                size = f'scale={W}:{H}:force_original_aspect_ratio=increase:force_divisible_by=2'
                return f'{size}{colours}{steadied(size)},crop={W}:{H}:{across}:(ih-oh)/2'
            same = .98 < info[path]['ratio'] / (W / H) < 1.02
            size = f'scale={W}:{H}:force_original_aspect_ratio=decrease' + (':force_divisible_by=2' if c.get('steady') else '')
            return (f'{size}{colours}{steadied(size)},'
                    + (f'pad={W}:{H}:(ow-iw)/2:(oh-ih)/2' if same else backdrop(k, W, H)))
        last = round(long * fps)
        main = f'[{k}:v:0]setpts=(PTS-STARTPTS)/{c["speed"]},{laid_out(c["path"], k, side, steadied)},setsar=1,fps={fps}{zoom}'
        p = c.get('inset')
        if not p:
            return source, f'{main},{LOOKS[s["look"]]},format=yuv420p,tpad=stop_mode=clone:stop_duration=2,trim=end_frame={last}'
        # Picture in picture. The second video is made full size, then shrunk, so it can grow to fill the screen.
        part, soft = SIZES[p['size']], min(.4, c['length'] / 6)
        w, h = 2 * round(W * part / 2), 2 * round(H * part / 2)
        top, left = p['corner'].split()
        x = round(W * .035) if left == 'left' else W - w - round(W * .035)
        y = round(H * (.16 if upright else .06)) if top == 'top' else H - h - round(H * (.2 if upright else .06))      # clear of the buttons on a Short
        line = max(2, round(W / 480 / part))                # a thin white edge, once it is shrunk
        grows = c['length'] / 2
        takes = min(.8, c['length'] / 4)
        far = f'clip((t-{grows:.3f})/{takes:.3f},0,1)'
        far = f'(pow({far},2)*(3-2*{far}))'                 # starts and stops gently
        edge = f"drawbox=x=0:y=0:w=iw:h=ih:color=white@.85:t={line}"
        seen = f'fade=t=in:st={soft / 2:.3f}:d={soft:.3f}:alpha=1'
        second = (f'[{k + 1}:v:0]setpts=(PTS-STARTPTS)/{c["speed"]},{laid_out(p["path"], k + 1, ("middle" if s["upright fit"] == "fill" else "whole") if upright else "whole", lambda size: "")},'
                  f'setsar=1,fps={fps},format=yuv420p,')
        if p['way'] == 'fade':
            gone = max(soft * 2, p['shown'] - soft * 1.5)
            second += f'{edge},scale={w}:{h},format=yuva420p,{seen},fade=t=out:st={gone:.3f}:d={soft:.3f}:alpha=1[i{k}]'
            both = f'[m{k}][i{k}]overlay={x}:{y}:eof_action=pass'
        else:
            second += (f"tpad=stop_mode=clone:stop_duration=2,{edge}:enable='lt(t,{grows:.3f})',format=yuva420p,{seen},"
                       f"scale=w='2*trunc(({w}+{W - w}*{far})/2)':h='2*trunc(({h}+{H - h}*{far})/2)':eval=frame[i{k}]")
            both = f"[m{k}][i{k}]overlay=x='{x}*(1-{far})':y='{y}*(1-{far})':eof_action=pass"
            if p['way'] == 'swap':                          # once the second one fills the screen, the first comes back small
                both = (f'[m{k}]split[m{k}a][m{k}b];[m{k}b]{edge},scale={w}:{h},format=yuva420p,fade=t=in:st={grows + takes:.3f}:d={soft:.3f}:alpha=1[s{k}i];'
                        + both.replace(f'[m{k}]', f'[m{k}a]') + f'[g{k}];[g{k}][s{k}i]overlay={x}:{y}:eof_action=pass')
        return ([*source, '-threads', '2', *(['-hwaccel', 'cuda'] if quick else []), '-ss', f'{p["start"]:.3f}', '-t', f'{long * c["speed"]:.3f}', '-i', p['path']],
                f'{main},format=yuv420p,tpad=stop_mode=clone:stop_duration=2[m{k}];{second};{both},{LOOKS[s["look"]]},format=yuv420p,trim=end_frame={last}')

    def piece(number, first, end, tmp, tell):
        """Build moments first to end - 1. After the first piece, it opens with the last of the moment before, for the transition."""
        early = 1 if first and overs[first - 1] else 0
        args, g, k = [], [], 0
        for i in range(first - early, end):
            c = clips[i]
            source, filters = moment(i, k, tmp)
            args += source
            tail = f',setpts=PTS-STARTPTS,trim=start_frame={round(c["length"] * fps)}' if i < first else ''
            g.append(f'{filters}{tail},setpts=PTS-STARTPTS,settb=AVTB[v{i}]')
            if s['sound'] and i >= first:
                if info[c['path']]['audio'] and c['speed'] == 1:
                    g.append(f'[{k}:a:0]aresample=44100,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,apad,'
                             f'atrim=duration={c["length"]:.6f},afade=t=in:d=0.05,afade=t=out:st={max(0, c["length"] - .05):.3f}:d=0.05[a{i}]')
                else:                                       # sped up or slowed down sound is not worth hearing
                    g.append(f'anullsrc=r=44100:cl=stereo,atrim=duration={c["length"]:.6f}[a{i}]')
            k += sum(x == '-i' for x in source)             # a picture in picture needs two
        if s['sound']:
            g.append(''.join(f'[a{i}]' for i in range(first, end)) + f'concat=n={end - first}:v=0:a=1[cam]')
        if any(overs[first - early:end - 1]):
            last = f'v{first - early}'
            for i in range(first - early + 1, end):
                if not overs[i - 1]:
                    g.append(f'[{last}][v{i}]concat=n=2:v=1:a=0,fps={fps},settb=AVTB[x{i}]')
                    last = f'x{i}'
                    continue
                g.append(f'[{last}][v{i}]xfade=transition={CHANGES[joins[i - 1]]}:duration={over:.6f}:offset={(starts[i] - starts[first]) / fps:.6f}[x{i}]')
                last = f'x{i}'
        else:
            g.append(''.join(f'[v{i}]' for i in range(first, end)) + f'concat=n={end - first}:v=1:a=0[cut]')
            last = 'cut'
        reach = {}
        for j, (top, small, style, at, long) in enumerate(cards):
            if not starts[first] <= at * fps + .01 < starts[end]:
                continue
            at -= starts[first] / fps
            across = card(tmp / f'card{j}.png', top, small, **style, **paper)
            if style.get('caption'):
                reach[round(at * fps) + starts[first]] = across
            soft = min(0.4, long / 4)
            args += ['-loop', '1', '-framerate', fps, '-t', f'{long:.3f}', '-i', tmp / f'card{j}.png']
            g.append(f'[{k}:v]scale={W}:{H},format=rgba,fade=t=in:d={soft:.3f}:alpha=1,'
                     f'fade=t=out:st={long - soft:.3f}:d={soft:.3f}:alpha=1,'
                     f'setpts=PTS+{at:.3f}/TB[t{k}]')
            g.append(f'[{last}][t{k}]overlay=eof_action=pass[o{k}]')
            last, k = f'o{k}', k + 1
        i = first
        while i < end:                                      # moments in a row at the same place share one label, so it doesn't blink
            j = i + 1
            while j < end and spots[j] == spots[i]:
                j += 1
            if spots[i]:
                corner(tmp / f'spot{i}.png', spots[i], max(reach.get(x, 0) for x in starts[i:j]), **paper)
                long, at = (starts[j] - starts[i]) / fps, (starts[i] - starts[first]) / fps
                soft = min(0.4, long / 4)
                fades = '' if i and spots[i - 1] == spots[i] else f',fade=t=in:d={soft:.3f}:alpha=1'
                fades += '' if j < n and spots[j] == spots[i] else f',fade=t=out:st={long - soft:.3f}:d={soft:.3f}:alpha=1'
                args += ['-loop', '1', '-framerate', fps, '-t', f'{long:.6f}', '-i', tmp / f'spot{i}.png']
                g.append(f'[{k}:v]scale={W}:{H},format=rgba{fades},setpts=PTS+{at:.6f}/TB[t{k}]')
                g.append(f'[{last}][t{k}]overlay=eof_action=pass[o{k}]')
                last, k = f'o{k}', k + 1
            i = j
        frames = starts[end] - starts[first]
        ends = ('fade=t=in:d=0.5,' if first == 0 else '') + (f'fade=t=out:st={max(0, frames / fps - .8):.3f}:d=0.8,' if end == n else '')
        g.append(f'[{last}]{ends}fps={fps},tpad=stop_mode=clone:stop=4,format=yuv420p[pic]')
        g.append(f'[pic]split={len(kinds)}' + ''.join(f'[p{i}]' for i in range(len(kinds))))
        outs = []
        for i, kind in enumerate(kinds):
            if kind == 'whatsapp':
                g.append(f'[p{i}]scale={"720:1280" if upright else "1280:720"}{f",framestep={step}" if step > 1 else ""}[q{i}]')
                enc = ['-c:v', 'libx264', '-preset', 'fast', '-b:v', f'{rate}k', '-maxrate', f'{rate}k', '-bufsize', f'{rate}k']
            else:
                g.append(f'[p{i}]null[q{i}]')
                enc = (['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '28'] if a.draft else
                       [*(['-c:v', 'h264_nvenc', '-preset', 'p5', '-tune', 'hq', '-rc', 'vbr', '-cq', '24', '-b:v', '0'] if quick else ['-c:v', 'libx264', '-preset', 'fast', '-crf', '20']),
                        '-maxrate', '20M', '-bufsize', '40M'])
            outs += ['-map', f'[q{i}]', *enc, '-frames:v', frames // (step if kind == 'whatsapp' else 1), '-map_metadata', '-1', tmp / f'{kind}{number}.mp4']
        if s['sound']:
            outs += ['-map', '[cam]', '-c:a', 'pcm_s16le', tmp / f'sound{number}.wav']
        most = frames // (step if kinds[0] == 'whatsapp' else 1)
        run_telling([tool('ffmpeg'), '-v', 'error', '-y', *args, '-filter_complex', ';'.join(g), *outs], lambda done: tell(frames * min(1, done / most)), tmp)

    with tempfile.TemporaryDirectory(prefix='clip_creator_') as tmp:
        tmp = Path(tmp)
        runs = in_pieces([c['length'] for c in clips], videos=[len(used(c)) for c in clips])
        print(f'Building {round(total, 1):g} seconds from {n} moment{"s" * (n > 1)}...', flush=True)
        while True:
            try:
                with Progress(starts[-1]) as far:
                    for number, (first, end) in enumerate(runs):
                        piece(number, first, end, tmp, lambda done: far(starts[first] + done))
                        for i in range(first, end - 1):     # the last one is wanted again by the next piece
                            (tmp / f'photo{i}.png').unlink(missing_ok=True)
                        far(starts[end])
                break
            except Problem as e:                            # such as a card with no room left. All pieces must be made the same way, so start again
                if not quick:
                    for c in clips[first:end]:              # say which one it was, if a video can't be read
                        if not info[c['path']].get('photo') and not way_out(str(e)).startswith('The disk'):
                            try:
                                run([tool('ffmpeg'), '-v', 'error', '-xerror', '-ss', f'{c["start"]:.3f}', '-t', f'{c["length"] * c["speed"]:.3f}', '-i', c['path'], '-map', '0:v:0', '-f', 'null', '-'])
                            except Problem:
                                raise Problem(f'{c["file"]} could not be read at {clock(c["start"])}.', 'Take that moment off the clip, or copy the video from the camera again, then build it again.', str(e)) from None
                    raise
                quick = False
                print('The graphics card could not do this, so the processor is building it instead.\nUsing: processor', flush=True)

        def joined(name, ending, lengths):
            """All the pieces, one after another."""
            text = ''.join(f"file '{name}{i}.{ending}'\nduration {long:.6f}\n" for i, long in enumerate(lengths))
            (tmp / f'{name}.txt').write_text(text, encoding='utf-8')
            return ['-f', 'concat', '-i', tmp / f'{name}.txt']
        lengths = [(starts[end] - starts[first]) / fps for first, end in runs]
        args, g, sounds, k = [], [], [], len(kinds)
        for kind in kinds:
            args += joined(kind, 'mp4', lengths)
        if s['music']:
            m, skip = s['music'][0], s['music start']
            if len(s['music']) > 1:
                played = medley(tmp / 'medley.wav', s['music'], skip, total, tmp)
                m, skip = tmp / 'medley.wav', 0
                print(f'Music: {played} of {len(s["music"])} tracks, one after another' + (', then again from the first.' if clip_outlasts(m, total) else '.'), flush=True)
            elif m in TUNES:
                tune(tmp / 'tune.wav', total, m)
                m = tmp / 'tune.wav'
            args += ['-stream_loop', '-1', '-ss', f'{skip:.3f}', '-i', m]
            g.append(f'[{k}:a:0]aresample=44100,aformat=channel_layouts=stereo,atrim=duration={total:.3f},volume=0.8[mus]')
            sounds.append('[mus]')
            k += 1
        if s['sound']:
            args += joined('sound', 'wav', lengths)
            g.append(f'[{k}:a:0]volume={s["sound"]:.2f}[camq]')
            sounds.append('[camq]')
        if sounds:
            mix = f'{"".join(sounds)}amix=inputs={len(sounds)}:duration=first:normalize=0,' if len(sounds) > 1 else sounds[0]
            g.append(f'{mix}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,'
                     f'afade=t=in:d=0.3,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5,atrim=duration={total:.3f},asplit={len(kinds)}' + ''.join(f'[s{i}]' for i in range(len(kinds))))
        outs, names = [], []
        for i, kind in enumerate(kinds):
            names.append((tmp / f'{kind}.mp4', free_name(outdir / f'{stem}-{kind}{"-upright" if upright else ""}.mp4')))
            outs += ['-map', f'{i}:v:0', '-c:v', 'copy'] + (['-map', f'[s{i}]', '-c:a', 'aac', '-b:a', '128k' if kind == 'whatsapp' else '192k'] if sounds else [])
            outs += ['-map_metadata', '-1', '-movflags', '+faststart', names[-1][0]]
        print('Adding the sound...' if sounds else 'Finishing...', flush=True)
        run([tool('ffmpeg'), '-v', 'error', '-y', *args, *(['-filter_complex', ';'.join(g)] if g else []), *outs])
        made = []
        for part, final in names:                       # only finished files reach your folder
            got = probe(part)['seconds']
            if abs(got - total) > 0.5:
                raise Problem(f'The finished video is {got:.1f} seconds, not {total:.1f}, so it was not saved.', way_out(''))
            hand_over(part, final)
            made.append(final)
            print(f'Saved {final}  ({final.stat().st_size / 1e6:.1f} MB)')
    return made


# ---------------------------------------------------------------- watch

WATCH = {'focus': '', 'avoid': '', 'length': '60', 'moment': '4', 'longest moment': '15', 'clips': 'one', 'photos': 'some', 'photo time': '3'}
STARTER = """# What to make from videos and photos put in this folder, or in folders inside it. Change it whenever you like; it is read again each time.

# What should the clip be about? Examples: rc cars   or   horses   or   person, dog
# Leave it empty to pick the liveliest moments.
focus: {focus}

# What should be left out? Examples: walking behind a person   or   legs and feet, a blurry photo
avoid:

# How long the clip should be, and each moment in it, in seconds
length: 60
moment: 4

# When the action goes on for longer, stay with it until it breaks, for up to this many seconds. off = keep every moment the same length.
longest moment: 15

# one = a single clip from all the videos added together. each = a clip for every video.
clips: one

# Photos: none, some to mix in a few at random between the video moments, or all to use as many as fit.
# They need clips: one. Each is shown for this many seconds, with a slow zoom if that is on.
photos: some
photo time: 3
photo zoom: on

# Words on the clip. Leave empty for none.
title:
subtitle:
end: Thanks for watching

# When and where it was filmed, shown at the start. auto = found in the videos and photos (the nearest town, never the exact spot).
# You can also type your own, or put none.
date: none
place: none

# on = also show the nearest town in the top right corner of every moment, if the video or photo says where it was taken.
place on moments: off

# Type a place yourself for a file or folder, one to a line. It is used instead of the one found. For example:
# where: Sunday crawl | Woodhill Forest

# auto, calm, driving, none, or the path to a music file.
# For a long clip, give several with | between them, or a folder of music. Each plays to its end, then the next one starts.
music: auto
music start: 0:00

# The camera's own sound, 0 to 100
sound: 0

# How it looks: vivid, plain, film, warm, cool, vintage, black and white
look: vivid

# Between moments: cut, fade, black, white, wipe, slide, circle, zoom, blur, cover, reveal, clock, dissolve, pixels, doors, diagonal,
# wipe or slide with right, up or down, such as: slide up. Or mix for fade, slide, circle and wipe in turn
transition: cut

# On every moment: none, zoom, slow, fast, slow zoom
effect: none

# wide for a normal video, or upright for YouTube Shorts and Instagram Reels
shape: wide

# In an upright clip: fill the screen, which loses the sides of wide videos, or show the whole picture over a blurred copy
upright fit: fill

# youtube, whatsapp, or both
for: youtube
"""


def read_request(path):
    s = {**DEFAULTS, **WATCH}
    del s['folder']
    where = []
    for n, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = line.strip()
        k, colon, v = line.partition(':')
        k = k.strip().lower()
        if not line or line.startswith('#'):
            continue
        if colon and k == 'where':
            where.append(where_line(v, f'Line {n} of {path.name}'))
            continue
        if not colon or k not in s:
            raise Problem(f'Line {n} of {path.name} is not understood: {line}', 'Put # in front of the line to leave it out, or check its spelling.')
        s[k] = v.strip() or (s[k] if k in ('length', 'moment', 'longest moment', 'clips', 'photos', 'photo time', 'photo zoom', 'sound', 'look', 'transition', 'effect', 'for', 'music start', 'place on moments', 'shape', 'upright fit') else '')
    raw = dict(s)
    check(s, path.parent)
    try:
        length, moment, photo = seconds(s['length']), seconds(s['moment']), seconds(s['photo time'])
    except ValueError:
        raise Problem('length, moment and photo time must be in seconds, such as 60, 4 and 3')
    try:
        longest = 0 if s['longest moment'].lower() in ('off', 'none') else seconds(s['longest moment'])
        if not 0 <= longest <= 120:
            raise ValueError
    except ValueError:
        raise Problem('longest moment must be from 0 to 120 seconds, or off')
    apart(s['focus'], s['avoid'])
    if not 1 <= moment <= length <= 1800:
        raise Problem('moment must be at least 1 second, and length must be longer than moment and no more than 30 minutes')
    if s['clips'].lower() not in ('one', 'each'):
        raise Problem('clips must be one or each')
    if s['photos'].lower() not in ('none', 'some', 'all'):
        raise Problem('photos must be none, some or all')
    if not 1 <= photo <= 60:
        raise Problem('photo time must be from 1 to 60 seconds')
    raw.update(length=length, moment=moment, clips=s['clips'].lower(), photos=s['photos'].lower(), **{'photo time': photo, 'longest moment': longest}, **{k: ', '.join(focus.words(s[k])) for k in ('focus', 'avoid')})
    raw['music'] = ' | '.join(map(str, s['music'])) or 'none'
    raw['where'] = where
    return raw


def apart(focus_on, avoid):
    both = {w.lower() for w in focus.words(focus_on)} & {w.lower() for w in focus.words(avoid)}
    if both:
        raise Problem(f'"{min(both)}" is both what to look for and what to avoid. Take it out of one.')


def running_order(path):
    """GoPro splits long videos: GOPR0012, GP010012, GP020012. Keep those together and in order."""
    m = re.fullmatch(r'(?:GOPR|G[PHXL](\d\d))(\d{4})', path.stem, re.I)
    return (0, m[2], m[1] or '00', path.name) if m else (1, path.name.lower(), '', path.name)


def in_turn(shots):
    """Every picture with a score, best first, as (video number, picture number). Many can have the same score,
    so those are taken from each video in turn, and from all through it."""
    order = []
    for n, row in enumerate(shots):
        same = {}
        for i in sorted(range(len(row)), key=lambda i: (i * .618034 + n * .41 + .5) % 1):
            s = row[i]['score']
            if s > 0:
                order.append((-s, same.get(s, 0), n * .618034 % 1, n, i))
                same[s] = same.get(s, 0) + 1
    return [x[3:] for x in sorted(order)]


def choose(rows, length, moment, focus_on=False, stay=None, speed=1):
    """Pick the best moments, spread out, in the order they were filmed. Returns [(file, start, length, shot)].
    stay(file, shot) says how long to stay with each, as follow() does. At double speed, a moment uses twice as much video."""
    want = max(1, round(length / moment))
    spread = min(30, sum(r[1] for r in rows) / (want * 3))
    options = [(i, rows[i][2][k]) for i, k in in_turn([r[2] for r in rows])]
    options = [(i, s) for i, s in options if not focus_on or s['match'] >= 0.5]

    def pick(options):
        got = []
        for gap in (max(spread, moment * 1.25), moment * 1.25):     # come closer together only if there aren't enough
            for i, shot in options:
                total = rows[i][1]
                long = min(moment, math.floor(total * 10) / 10)
                start = max(0, min(math.floor((shot['t'] - moment * .4) * 10) / 10, math.floor((total - long) * 10) / 10))
                if len(got) < want and long >= 0.5 and all(g[0] != i or abs(g[1] - start) >= gap for g in got):
                    got.append((i, start, long, shot))
        return got

    def pick_staying(options, tell):
        got, left = [], length
        for gap in (max(spread - moment, moment * .25), moment * .25):
            for i, shot in options:
                if left < moment / 2:
                    return got
                used = [(s, s + long * speed) for n, s, long, _ in got if n == i]
                if any(s - gap <= shot['t'] <= e + gap for s, e in used):
                    continue
                found = unused(stay(rows[i][0], shot), shot['t'], used, min(moment, 2) * speed)
                if not found:
                    continue
                start, long = found
                if long > left * speed:                             # the last one: keep the part around the picture
                    long = math.floor(left * speed * 10) / 10
                    start = round(max(start, min(shot['t'] - long * .4, start + found[1] - long)), 1)
                got.append((i, start, round(long / speed, 1), shot))
                left -= long / speed
                tell(length - left)
        return got
    if stay:
        total = lambda got: sum(g[2] for g in got)
        with Progress(round(length), 'seconds chosen') as far:
            got = pick_staying(options, lambda s: far(round(s)))
        if total(got) < length - moment / 2:
            got = max(got, pick_staying(sorted(options, key=lambda o: (-o[1]['score'], o[0], o[1]['t'])), lambda s: None), key=total)
        return [(rows[i][0], start, long, shot) for i, start, long, shot in sorted(got, key=lambda g: g[:2])]
    got = pick(options)
    if len(got) < want:                                             # going through in time order can fit more in
        got = max(got, pick(sorted(options, key=lambda o: (-o[1]['score'], o[0], o[1]['t']))), key=len)
    return [(rows[i][0], start, long, shot) for i, start, long, shot in sorted(got, key=lambda g: g[:2])]


def scatter(moments, shown):
    """Put photos at random places between the moments, which stay in order. Each photo gets its own stretch of the clip,
    so they don't bunch up, and the clip starts with a moment. pick.html does the same."""
    n, gaps = len(shown), len(moments) - (len(shown) < len(moments))        # the end is used only when every other gap is
    after = {}
    for k, p in enumerate(random.sample(shown, n)):
        low = k * gaps // n
        after.setdefault(random.randrange(low, max(low + 1, (k + 1) * gaps // n)), []).append(p)
    return [x for i, m in enumerate(moments) for x in (m, *after.get(i, []))] if moments else [p for v in after.values() for p in v]


def mix_in(rows, stills, ask, stay=None, speed=1):
    """Pick video moments and photos, and mix the photos in. Returns the same as choose()."""
    stills = [r for r in stills if not r[2][0].get('avoid')]
    length, moment, each, focus_on = ask['length'], ask['moment'], min(ask['photo time'], ask['length']), bool(ask['focus'])
    fit = max(1, int(length / each))
    good = [r for r in stills if ask['photos'] == 'all' or (r[2][0]['score'] > 0 and (not focus_on or r[2][0]['match'] >= 0.5))]
    good = sorted(good, key=lambda r: -r[2][0]['score'])[:fit]
    n = len(good) if ask['photos'] == 'all' else min(len(good), round(length / 4 / each))      # some: about a quarter of the clip
    left = length - n * each
    picks = choose(rows, left, moment, focus_on, stay, speed) if rows and left >= moment / 2 else []
    if ask['photos'] == 'some':                                 # few good video moments: let photos fill in, up to half
        spare = int((left - sum(p[2] for p in picks)) / each)
        n = min(len(good), max(n, min(n + spare, len(picks)))) if picks else len(good)
    best = {id(r) for r in good[:n]}
    shown = [(f, 0, each, shots[0]) for f, _, shots in (r for r in stills if id(r) in best)]

    def when(p):                                        # cameras that filmed at the same time take turns
        try:
            began = noted(p[0])['began']
        except OSError:
            began = None
        return began is None, (began or 0) + p[1] if began is not None else 0
    return scatter(sorted(picks, key=when), shown)


def auto_clip(files, home, ask, say, page=None):
    """Make a clip from these videos and photos, following the request. With page, the folder for a page, let the person check it first."""
    files = in_order(files)
    pics = [f for f in files if photos.is_photo(f)]
    films = files[:len(files) - len(pics)]
    total = sum(probed(f)['seconds'] for f in films)
    every = next((n for n in (1, 2, 3, 4, 6, 8) if n >= total / 900), 10)       # whole steps, so adding a video seldom means starting again
    rows = look(films, every, 4, ask['focus'], ask['avoid']) if films else []
    stills = look_at_photos(pics, 4, ask['focus'], ask['avoid']) if pics else []
    stay, speed, moment = None, effects(ask['effect'])['speed'], ask['moment']
    if rows and (ask['longest moment'] > moment or ask['avoid']):
        longest = max(moment, ask['longest moment']) * speed
        likely = choose(rows, ask['length'], moment, bool(ask['focus']))
        fetch_all([(p[0], p[3]) for p in likely], longest, 4)
        stay = lambda f, shot: follow(f, shot, moment * speed, longest, ask['focus'], ask['avoid'])
    picks = mix_in(rows, stills, ask, stay, speed)
    if not picks:
        why = f'Nothing that looks like "{ask["focus"]}" was found.' if ask['focus'] else 'No clear moments were found.'
        if any(s.get('avoid') for r in rows + stills for s in r[2]):
            why += f' Some was left out because it looks like "{ask["avoid"]}".'
        raise Problem(why, 'Try simpler words, or leave focus and avoid empty.' if ask['focus'] or ask['avoid'] else 'Use brighter or livelier videos, or pick the moments yourself.')
    longer = sum(p[2] > moment for p in picks if not photos.is_photo(p[0]))
    if longer:
        print(f'Stayed with the action for longer in {count(longer, "moment")}', flush=True)
    if ask['focus'] and max(p[3]['match'] for p in picks) < 0.65:
        say(f'Not sure these moments show "{ask["focus"]}". Check the clip.')
    if page:
        settings = {k: ask[k] for k in DEFAULTS if k != 'folder'}
        settings.update({k: ' '.join(ask[k].lower().split()) for k in ('look', 'transition', 'effect', 'photo zoom', 'place on moments', 'shape', 'upright fit')}, sound=ask['sound'].rstrip('%'), where=ask['where'],
                        **{'for': ' '.join(sorted(ask['for'].lower().replace(',', ' ').split(), reverse=True))})
        every_row, chosen = rows + stills, {id(p[3]) for p in picks}
        stars = [(n, i) for n, r in enumerate(every_row) for i, s in enumerate(r[2]) if id(s) in chosen]
        return write_page(page, home, every_row, stars, ask['focus'], [Path(__file__).resolve().parent / 'music'], picks, settings, ask['avoid'])
    remember.tidy()
    done = home / 'clips'
    done.mkdir(exist_ok=True)
    name = re.sub(r'[^\w-]+', '-', ask['title'] or files[0].stem).strip('-').lower()[:60] or 'clip'
    plan = free_name(done / f'{time.strftime("%Y-%m-%d")}-{name}.txt')
    lines = [f'{k}: {ask[k]}' for k in DEFAULTS if k != 'folder']
    lines += [f'where: {top} | {place}' for top, place in ask['where'] if any(covers(top, p[0].relative_to(home).as_posix()) for p in picks)]

    def written(f):                                     # so a name such as "#1.mp4" isn't taken for a note or a setting
        name = f.relative_to(home).as_posix()
        return './' + name if name[0] in '# ' or ':' in name else name
    plan.write_text('\n'.join(['# Made by the watch folder. Change it and run: clip.py make ' + plan.name, 'folder: ..', *lines, '',
                               *(f'{written(f)} | {clock(start)} | {long:g}' for f, start, long, _ in picks)]) + '\n', encoding='utf-8')
    return make(argparse.Namespace(plan=str(plan), out=None, draft=False))


def watch(a):
    home = Path(a.folder).expanduser().resolve()
    if home.parent.is_dir():
        home.mkdir(exist_ok=True)
    if not home.is_dir():
        raise Problem(f'Folder not found: {home}')
    a.once = a.once or a.check
    pillow(), tool('ffmpeg'), tool('ffprobe')
    request, memory = home / 'clip.txt', home / '.clip_creator.json'
    if not request.is_file():
        request.write_text(STARTER.format(focus=a.focus), encoding='utf-8')
        print(f'Made {request}. Open it to say what you want.')

    def say(text):
        print(text, flush=True)
        (home / 'clips').mkdir(exist_ok=True)
        with open(home / 'clips' / 'log.txt', 'a', encoding='utf-8') as f:
            f.write(f'{time.strftime("%Y-%m-%d %H:%M")}  {text}\n')

    try:
        seen = {} if a.redo else json.loads(memory.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        seen = {}
    steady, told, aside = {}, None, ''
    inside = lambda p: p.relative_to(home).as_posix()
    # Leave out the finished clips, and folders inside that are watch folders themselves.
    leave_out = lambda d: d == home / 'clips' or (d / 'clip.txt').is_file()
    print(f'Watching {home}' + ('' if a.once else '\nPress Ctrl+C to stop.'), flush=True)
    while True:
        try:
            asked = request.read_text(encoding='utf-8-sig') if request.is_file() else ''
            new = {}
            for p in videos(home, leave_out, VIDEO | photos.KINDS):
                mark = [p.stat().st_size, int(p.stat().st_mtime)]
                old = seen.get(inside(p))
                # Skip finished videos. Try failed ones again once the video or the request changes.
                if not old or old['mark'] != mark or (not old['ok'] and old['asked'] != asked):
                    new[p] = mark
            now = time.monotonic()
            steady = {p: (m, steady[p][1] if p in steady and steady[p][0] == m else now) for p, m in new.items()}
            if a.once and not new:
                print('There is nothing new to use. Add --redo to use everything again.', flush=True)
            ready = bool(new) and (a.once or all(now - since >= a.wait for _, since in steady.values()))     # still copying?
            if ready:
                try:
                    ask = read_request(request)
                except (Problem, OSError) as e:
                    if a.once:
                        raise Problem(str(e))
                    if told != str(e):
                        told = str(e)
                        say(f'Waiting: {told}')
                    ready = False
            if ready and a.check and ask['clips'] == 'each':
                raise Problem('Moments can only be checked first when one clip is made from all the videos.', 'Set clips to one, or untick "Let me check the moments".')
            if ready:
                pics, why = [p for p in new if photos.is_photo(p)], ''
                if ask['clips'] == 'each':
                    why = 'Photos are left out, because they need "clips: one".'
                elif len(pics) == len(new) and ask['photos'] == 'some':
                    why = 'Photos are waiting for some videos to go with. To make a clip of photos alone, put "photos: all".'
                if pics and (why or ask['photos'] == 'none'):
                    if why and why != aside and ask['photos'] != 'none':
                        say(why)
                    new = {p: m for p, m in new.items() if p not in set(pics)}
                    ready = bool(new)
                aside = why if pics else ''
            if ready:
                told, good = None, []

                def note(files, ok):
                    for p in files:
                        seen[inside(p)] = {'mark': new[p], 'ok': ok, 'asked': asked}
                    memory.write_text(json.dumps(seen, indent=1), encoding='utf-8')
                named = []
                for p in new:
                    if '|' in inside(p) or not inside(p).isprintable():      # a plan couldn't hold it
                        say(f'{inside(p)!r} was left out. Take the | or odd characters out of its name.')
                        note([p], False)
                        continue
                    named.append(p)

                def opens(p):
                    try:
                        return bool(probed(p))
                    except Problem:
                        return False
                for p, fine in zip(named, each(opens, named, 4, 'files opened')):
                    if fine:
                        good.append(p)
                    else:
                        say(f'{inside(p)} can\'t be read as a {"photo" if photos.is_photo(p) else "video"}, so it was left out.')
                        note([p], False)
                if ask['photos'] == 'some' and all(photos.is_photo(p) for p in good):
                    good = []                           # keep them for when there are videos
                good = in_order(good)
                good, copies = remember.no_repeats(good) if ask['clips'] == 'one' else (good, [])
                if copies:
                    say(f'Left out {count(len(copies), "exact repeat")}: {few([inside(p) for p in copies])}')
                    note(copies, True)
                for group in ([good] if ask['clips'] == 'one' else [[p] for p in good]):
                    if not group:
                        continue
                    stills = sum(photos.is_photo(p) for p in group)
                    what = ' and '.join(count(n, k) for n, k in ((len(group) - stills, 'video'), (stills, 'photo')) if n)
                    say(f'{"Choosing moments" if a.check else "Making a clip"} from {what}: {few([inside(p) for p in group])}')
                    try:
                        if a.check:
                            page = auto_clip(group, home, ask, say, Path(a.page))
                            print(f'\nThe chosen moments are on this page. Check them, then press Save plan:\n  {page}', flush=True)
                            note(group, True)
                            continue
                        for made in auto_clip(group, home, ask, say):
                            say(f'Finished: clips/{made.name}')
                        note(group, True)
                    except Problem as e:
                        say(f'No clip made. {e}')
                        note(group, False)
        except OSError as e:                            # a network folder can come and go
            if a.once:
                raise Problem(str(e))
            if told != str(e):
                told = str(e)
                print(f'Waiting: {told}', flush=True)
        if a.once:
            return
        time.sleep(min(5, max(.2, a.wait / 3)))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):             # Windows consoles can't show every file name
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--version', action='version', version=f'clip_creator {VERSION}')
    sub = p.add_subparsers(dest='cmd', required=True)
    q = sub.add_parser('scan', help='look through videos and photos and build a page to pick from')
    q.add_argument('folder', help='the folder your videos and photos are in')
    q.add_argument('--out', default='work', metavar='FOLDER', help='where to put the page and pictures (default: work)')
    q.add_argument('--focus', default='', metavar='WORDS', help='star moments that show this, such as "rc cars" or "horses, person"')
    q.add_argument('--avoid', default='', metavar='WORDS', help='never star moments that show this, such as "walking behind a person"')
    q.add_argument('--longest', type=float, metavar='SECONDS', default=15, help='stay with the action in a starred moment for up to this long; 0 keeps them all at 4 seconds (default: 15)')
    q.add_argument('--music', metavar='FOLDER', help='a folder of your own music to choose from')
    q.add_argument('--every', type=float, metavar='SECONDS', default=6, help='seconds between pictures (default: 6)')
    q.add_argument('--only', nargs='+', metavar='NAME', help='only videos with this in their name')
    q.add_argument('--photos', choices=('yes', 'no'), default='yes', help='show photos as well as videos (default: yes)')
    q.add_argument('--suggest', type=int, metavar='NUMBER', default=20, help='how many moments to star (default: 20)')
    q.add_argument('--jobs', type=int, metavar='NUMBER', default=4, help='how many pictures to take at once (default: 4)')
    q.set_defaults(go=scan)
    q = sub.add_parser('make', help='build the clip from a plan')
    q.add_argument('plan', help='the plan the page saved, such as plan.txt')
    q.add_argument('--out', metavar='FOLDER', help='folder for the finished clip (default: next to the plan)')
    q.add_argument('--draft', action='store_true', help='quick small version to check the cuts')
    q.add_argument('--processor', action='store_true', help="build with the processor only, even if there is an NVIDIA graphics card")
    q.set_defaults(go=make)
    q = sub.add_parser('watch', help='make clips by itself from videos and photos put in a folder')
    q.add_argument('folder', help='the folder to put videos and photos in; it is made if it is not there')
    q.add_argument('--focus', default='', metavar='WORDS', help='what clips should show; used when clip.txt is first made')
    q.add_argument('--once', action='store_true', help='deal with what is there now, then stop')
    q.add_argument('--redo', action='store_true', help='make clips again from videos already dealt with')
    q.add_argument('--check', action='store_true', help='choose moments from what is there now, then make a page to check and change them on, instead of building the clip')
    q.add_argument('--page', default='work', metavar='FOLDER', help='where --check puts the page (default: work)')
    q.add_argument('--wait', type=float, metavar='SECONDS', default=30, help='seconds a video must stay unchanged before it is used (default: 30)')
    q.set_defaults(go=watch)
    a = p.parse_args(argv)
    if a.cmd == 'scan' and (a.every < 0.5 or a.jobs < 1 or a.suggest < 0):
        p.error('--every must be at least 0.5, --jobs at least 1 and --suggest not below 0')
    if a.cmd == 'scan' and not 0 <= a.longest <= 120:
        p.error('--longest must be from 0 to 120')
    try:
        if a.cmd == 'scan':
            apart(a.focus, a.avoid)
        a.go(a)
    except Problem as e:
        sys.exit(f'Problem: {e}')
    except OSError as e:
        sys.exit(f'Problem: {Problem(e, way_out(str(e)))}')
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
