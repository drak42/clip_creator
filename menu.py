#!/usr/bin/env python3
"""A menu for clip_creator. It asks what you want, then runs clip.py with the right switches.

Start it with: python3 menu.py   (or double-click menu.command on a Mac, menu.bat on Windows)
"""
import json, os, re, shlex, subprocess, sys, time, venv, webbrowser
from pathlib import Path

import clip

HERE = Path(__file__).resolve().parent
MEMORY = HERE / 'work' / 'menu.json'            # remembers your last answers; Git ignores this folder
PYTHON = HERE / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
CHANGES = {'cut': 'straight cut', 'fade': 'fade into each other', 'black': 'fade through black', 'white': 'flash of white',
           'wipe': 'wipe', 'slide': 'slide', 'circle': 'opening circle',
           'zoom': 'zoom in',
           'blur': 'quick blur',
           'cover': 'slide over the top',
           'reveal': 'slide off to reveal',
           'clock': 'sweep round like a clock',
           'dissolve': 'dissolve into specks',
           'pixels': 'break into blocks',
           'doors': 'open like doors',
           'wipe right': 'wipe to the right',
           'wipe up': 'wipe up',
           'wipe down': 'wipe down',
           'slide right': 'slide to the right',
           'slide up': 'slide up',
           'slide down': 'slide down',
           'diagonal': 'wipe from the corner',
           'mix': 'a mix'}
EFFECTS = {'none': 'no effect', 'zoom': 'slow zoom in', 'slow': 'slow motion', 'slow zoom': 'slow motion and zoom', 'fast': 'double speed'}
DETAILS = {'none': 'No', 'auto': 'Yes, found automatically'}
PHOTOS = {'some': 'Put a few between the video moments', 'all': 'Use as many as fit', 'none': 'No photos'}
CORNER = {'off': 'No', 'on': 'Yes, in the top right corner'}
ZOOM = {'on': 'Yes, a slow zoom in', 'off': 'No, keep them still'}
SHAPES = {'wide': 'Wide, a normal video', 'upright': 'Upright, for Shorts and Reels'}
FITS = {'fill': 'Fill the screen, losing the sides of wide videos', 'whole': 'Show it all, over a blurred copy'}
TARGETS = {'youtube': 'YouTube', 'whatsapp': 'WhatsApp', 'youtube whatsapp': 'both'}


class Back(Exception):
    """Return to the main menu."""


# ---------------------------------------------------------------- asking

def ask(question, usual=''):
    hint = f' [{usual}]' if usual else ''
    try:
        return input(f'{question}{hint}: ').strip() or usual
    except (EOFError, KeyboardInterrupt):
        print()
        raise Back


def words(question, usual=''):
    """Like ask, but typing - gives an empty answer."""
    got = ask(question + (' (- for none)' if usual else ''), usual)
    return '' if got == '-' else got


def yes(question, usual=False):
    while True:
        got = ask(f'{question} (y/n)', 'y' if usual else 'n').lower()
        if got in ('y', 'yes', 'n', 'no'):
            return got[0] == 'y'
        print('  Please type y or n.')


def number(question, usual, low, high=None):
    while True:
        got = ask(question, f'{usual:g}')
        try:
            n = float(got)
            if n >= low and (high is None or n <= high):
                return n
        except ValueError:
            pass
        print(f'  Please type a number from {low:g}' + (f' to {high:g}.' if high is not None else ' up.'))


def pick(question, options, usual=None):
    """options is {value: words to show}. Returns a value."""
    keys = list(options)
    print(f'\n{question}')
    for i, k in enumerate(keys, 1):
        print(f'  {i}. {options[k]}' + ('  (now)' if k == usual else ''))
    while True:
        got = ask('Number', str(keys.index(usual) + 1) if usual in keys else '')
        if got.isdecimal() and 1 <= int(got) <= len(keys):
            return keys[int(got) - 1]
        print(f'  Please type a number from 1 to {len(keys)}.')


def tidy(text):
    """A path as typed, pasted, or dragged into the terminal."""
    text = text.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in '"\'':
        text = text[1:-1]
    elif os.name != 'nt' and '\\' in text:
        try:
            text = ' '.join(shlex.split(text))
        except ValueError:
            pass
    return Path(text).expanduser()


def path(question, usual='', kind='folder', make=False):
    while True:
        got = ask(question, str(usual or ''))
        if not got:
            print('  Please type it, or drag it into this window. Press Ctrl+C to go back.')
            continue
        p = tidy(got)
        if (p.is_dir() if kind == 'folder' else p.is_file()) or (make and p.parent.is_dir() and not p.exists()):
            return p.resolve()
        print(f'  That {kind} was not found: {p}')


# ---------------------------------------------------------------- doing

def recall():
    try:
        got = json.loads(MEMORY.read_text(encoding='utf-8'))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(**new):
    try:
        MEMORY.parent.mkdir(exist_ok=True)
        MEMORY.write_text(json.dumps({**recall(), **{k: str(v) for k, v in new.items()}}, indent=1), encoding='utf-8')
    except OSError:
        pass                                    # only a convenience


def run(command):
    """Run a command, letting Ctrl+C stop it and come back to the menu. Returns True if it worked."""
    job = subprocess.Popen([str(c) for c in command], cwd=HERE)
    while True:
        try:
            return job.wait() == 0
        except KeyboardInterrupt:
            continue


def go(*args):
    shown = ' '.join(f'"{a}"' if re.search(r'[^\w./:\\~-]', str(a)) else str(a) for a in args)
    print(f'\nRunning: clip.py {shown}\n', flush=True)
    return run([PYTHON, HERE / 'clip.py', *args])


def show(p):
    """Open a file or folder in its usual program."""
    if os.name == 'nt':
        os.startfile(p)
    else:
        subprocess.run(['open' if sys.platform == 'darwin' else 'xdg-open', str(p)], check=False)


def reveal(p):
    """Show a file in its folder, picked out so it is easy to drag."""
    if sys.platform == 'darwin':
        subprocess.run(['open', '-R', str(p)], check=False)
    elif os.name == 'nt':
        subprocess.run(f'explorer /select,"{p}"', check=False)
    else:
        show(Path(p).parent)


def has(*modules):
    return PYTHON.is_file() and subprocess.run([str(PYTHON), '-c', 'import ' + ', '.join(modules)], capture_output=True).returncode == 0


def ready(focus=''):
    """Offer to install anything missing. Goes back to the menu if the person says no."""
    if not has('PIL', 'pillow_heif'):
        if not yes('\nclip_creator needs some parts installing first. Do it now?', True):
            raise Back
        if not PYTHON.is_file():
            print('Making its own Python folder (.venv)...', flush=True)
            venv.create(HERE / '.venv', with_pip=True)
        if not run([PYTHON, '-m', 'pip', 'install', '-q', '-r', HERE / 'requirements.txt']):
            print('That did not work. Check your internet connection and try again.')
            raise Back
    try:
        clip.tool('ffmpeg'), clip.tool('ffprobe')
    except clip.Problem as e:
        print(f'\n{e}\nThe README says how, for each system.')
        raise Back
    if focus and not has('cv2', 'certifi'):
        if not yes('\nLooking for something in particular needs one more part. Install it now?', True):
            raise Back
        if not run([PYTHON, '-m', 'pip', 'install', '-q', '-r', HERE / 'requirements-focus.txt']):
            print('That did not work. Check your internet connection and try again.')
            raise Back


# ---------------------------------------------------------------- the menu's choices

def scan():
    last = recall()
    folder = path('\nFolder your videos and photos are in (you can drag it here)', last.get('videos', ''))
    only = words('Only those with this in the name, such as 3885. Leave empty for all')
    focus = words('Star moments that show, such as rc cars or horses, person. Leave empty for the liveliest')
    avoid = words('Never star moments that show, such as walking behind a person. Leave empty for nothing')
    args, out = [], HERE / 'work'
    if yes('Change anything else? Most people can say no'):
        args += ['--every', f'{number("Seconds between pictures", 6, .5):g}']
        args += ['--suggest', f'{number("How many moments to star", 20, 0):.0f}']
        args += ['--longest', f'{number("Stay with the action in a moment for up to how many seconds? 0 keeps them all at 4", 15, 0, 120):g}']
        args += ['--jobs', f'{number("Pictures to take at once", 4, 1, 16):.0f}']
        if not yes('Show photos as well as videos?', True):
            args += ['--photos', 'no']
        if yes('List songs from a folder of your own?'):
            args += ['--music', path('Music folder', last.get('music', ''))]
            remember(music=args[-1])
        out = path('Where to put the page', out, make=True)
    ready(focus or avoid)
    remember(videos=folder)
    args = ['scan', folder, *(['--only', *shlex.split(only.replace(',', ' ').replace("'", "\\'"))] if only else []),
            *(['--focus', focus] if focus else []), *(['--avoid', avoid] if avoid else []), *args, '--out', out]
    if go(*args):
        webbrowser.open((out / 'pick.html').as_uri())
        print('\nThe page should open in your browser. Click the moments you want and press Save plan.'
              '\nThen come back here and choose "Build a clip".')


def plans():
    """Plans that were saved lately, newest first."""
    last = recall()
    places = [Path.home() / 'Downloads']
    if last.get('watch'):
        places.append(Path(last['watch']) / 'clips')
    found = {p for d in places if d.is_dir() for p in d.glob('*.txt')
             if p.name != 'log.txt' and (p.name.startswith('plan') or d.name == 'clips')}
    if last.get('plan') and Path(last['plan']).is_file():
        found.add(Path(last['plan']))
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)[:9]


def make():
    options = {str(p): f'{p.name}   ({p.parent.name}, {time.strftime("%d %b %H:%M", time.localtime(p.stat().st_mtime))})' for p in plans()}
    chosen = pick('Which plan?', {**options, '': 'Another one'}) if options else ''
    plan = Path(chosen) if chosen else path('Plan file (you can drag it here)', kind='file')
    ready()
    remember(plan=plan)
    draft = pick('Which version?', {'draft': 'Quick draft, to check it', 'full': 'The real one'}, 'draft') == 'draft'
    out = plan.parent
    if not yes(f'Save it in {out}?', True):
        out = path('Folder for the clip', make=True)
    while True:
        started = time.time() - 2
        if not go('make', plan, '--out', out, *(['--draft'] if draft else [])):
            return
        new = [p for p in out.glob(f'{glob_safe(plan.stem)}-*.mp4') if p.stat().st_mtime >= started]
        if new and yes('\nWatch it now?', True):
            for p in new:
                show(p)
        if not draft or not yes('Build the real one now?'):
            return
        draft = False


def glob_safe(text):
    return re.sub(r'([*?[])', r'[\1]', text)


def request_file():
    """The watch folder, with a clip.txt in it."""
    home = path('\nWatch folder. Any folder will do, and a new one is made for you', recall().get('watch', ''), make=True)
    home.mkdir(exist_ok=True)
    remember(watch=home)
    file = home / 'clip.txt'
    if file.is_file():
        return home, file, False
    file.write_text(clip.STARTER.format(focus=''), encoding='utf-8')
    return home, file, True


def with_settings(text, new):
    """Change settings in the text of a clip.txt, keeping its notes and layout."""
    for k, v in new.items():
        line = f'{k}: {v}'.rstrip()
        text, n = re.subn(rf'(?mi)^[ \t]*{re.escape(k)}[ \t]*:.*$', lambda _: line, text)
        if not n:
            text = text.rstrip('\n') + f'\n{line}\n'
    return text


def current(file):
    """What a clip.txt says now, even if something in it needs fixing."""
    now = {**clip.DEFAULTS, **clip.WATCH}
    for line in file.read_text(encoding='utf-8-sig').splitlines():
        k, colon, v = line.partition(':')
        if colon and not line.lstrip().startswith('#') and k.strip().lower() in now:
            now[k.strip().lower()] = v.strip() or now[k.strip().lower()]
    return now


def songs(home, now):
    """One or more songs or folders of music, to play one after another."""
    print('\nFor a long clip, give several songs with | between them, or a folder of music. Each plays to its end, then the next.')
    while True:
        got = ask('Music (you can drag it here)', now)
        new = ' | '.join(x if x.lower() in clip.TUNES else str((home / tidy(x)).resolve()) for x in map(str.strip, got.split('|')) if x)
        try:
            if clip.tracks(new, home):
                return new
            print('  Please type it, or drag it into this window. Press Ctrl+C to go back.')
        except clip.Problem as e:
            print(f'  {e}')


def settings(file):
    text, now = file.read_text(encoding='utf-8-sig'), current(file)
    new = {}
    print('\nPress Enter to keep what is in brackets.')
    new['focus'] = words('What should clips be about, such as rc cars or horses, person. Leave empty for the liveliest moments', now['focus'])
    new['avoid'] = words('What should be left out, such as walking behind a person. Leave empty for nothing', now['avoid'])
    as_number = lambda k: float(now[k]) if re.fullmatch(r'\d+(\.\d+)?', now[k]) else float(clip.WATCH[k])
    new['length'] = f'{number("Length of the clip, in seconds", as_number("length"), 1, 1800):g}'
    new['moment'] = f'{number("Length of each moment, in seconds", min(as_number("moment"), float(new["length"])), 1, float(new["length"])):g}'
    longest = f'{number("Stay with the action for up to, in seconds. 0 keeps every moment the same length", 0 if now["longest moment"].lower() in ("off", "none") else as_number("longest moment"), 0, 120):g}'
    new['longest moment'] = 'off' if longest == '0' else longest
    new['clips'] = pick('How many clips?', {'one': 'One from all the videos added together', 'each': 'One for every video'}, now['clips'])
    new['photos'] = pick('Photos?', PHOTOS, now['photos'].lower()) if new['clips'] == 'one' else now['photos']
    if new['clips'] == 'one' and new['photos'] != 'none':
        new['photo time'] = f'{number("Seconds to show each photo", as_number("photo time"), 1, 60):g}'
        new['photo zoom'] = pick('Zoom in slowly on photos?', ZOOM, now['photo zoom'].lower())
    new['title'] = words('\nTitle', now['title'])
    new['subtitle'] = words('Smaller line under it', now['subtitle']) if new['title'] else ''
    new['end'] = words('End title', now['end'])
    for k, name in (('date', 'date it was filmed'), ('place', 'place it was filmed')):
        usual = now[k].lower() if now[k].lower() in DETAILS else 'own'
        new[k] = pick(f'Show the {name} at the start?', {**DETAILS, 'own': 'Type my own'}, usual)
        if new[k] == 'own':
            new[k] = words(f'The {name}', now[k] if usual == 'own' else '') or 'none'
    new['place on moments'] = pick('Show where each moment was filmed, while it plays?', CORNER, now['place on moments'].lower())
    own = now['music'].lower() not in (*clip.TUNES, 'none')
    music = pick('Music?', {**{k: f'{v} (made by clip_creator)' for k, v in clip.TUNES.items()}, 'file': 'My own, one or more', 'none': 'No music'},
                 'file' if own else now['music'].lower())
    if music == 'file':
        new['music'] = songs(file.parent, now['music'] if own else '')
        new['music start'] = ask('Start the music at', now['music start'] if own else '0:00')
    else:
        new['music'] = music
    new['sound'] = f'{number("Sound from the camera, 0 to 100", float(now["sound"]) if now["sound"].isdecimal() else 0, 0, 100):g}'
    new['look'] = pick('Look?', {k: k.capitalize() for k in clip.LOOKS}, now['look'].lower())
    new['transition'] = pick('Between moments?', {k: v.capitalize() for k, v in CHANGES.items()}, now['transition'].lower())
    new['effect'] = pick('On every moment?', {k: v.capitalize() for k, v in EFFECTS.items()}, now['effect'].lower())
    new['shape'] = pick('Shape?', SHAPES, now['shape'].lower())
    if new['shape'] == 'upright':
        new['upright fit'] = pick('How should wide videos fit?', FITS, now['upright fit'].lower())
    new['for'] = pick('Make it for?', TARGETS, now['for'].lower())
    file.write_text(with_settings(text, new), encoding='utf-8')
    try:
        clip.read_request(file)
        print(f'\nSaved in {file}')
    except clip.Problem as e:
        print(f'\nSaved in {file}, but something needs changing: {e}')
    return new


def watch():
    home, file, fresh = request_file()
    if fresh or yes('Change what it makes?'):
        settings(file)
    how = pick('What now?', {'on': 'Keep watching, until I press Ctrl+C', '--once': 'Make a clip from what is there now, then stop',
                             '--redo': 'Do that again with everything, even those already used', '': 'Nothing, back to the menu'}, 'on')
    if not how:
        return
    try:
        asked = clip.read_request(file)
        focus = asked['focus'] or asked['avoid']
    except clip.Problem as e:
        print(f'\nPlease fix {file.name} first: {e}')
        return
    ready(focus)
    if how == 'on':
        print(f'\nCopy videos and photos into {home}\nClips will appear in {home / "clips"}')
        go('watch', home)
        return
    redo = ['--redo'] if how == '--redo' else []
    if asked['clips'] == 'one' and yes('Check the moments and words on a page first?', True):
        page, began = HERE / 'work' / 'pick.html', time.time() - 2
        if go('watch', home, '--once', *redo, '--check', '--page', page.parent) and page.is_file() and page.stat().st_mtime >= began:
            webbrowser.open(page.as_uri())
            print('\nThe page should open in your browser. Check the moments and words, and press Save plan.'
                  '\nThen come back here and choose "Build a clip".')
        return
    if go('watch', home, '--once', *redo) and (home / 'clips').is_dir() and yes('\nOpen the clips folder?', True):
        show(home / 'clips')


def change():
    settings(request_file()[1])


def guide():
    show(HERE / 'docs' / 'user-guide.md')


def app():
    print('\nThe app opens in its own window. Close it to come back here.')
    run([PYTHON if PYTHON.is_file() else sys.executable, HERE / 'app.py'])


def check():
    ready()
    print('\nReady to use. ' + ('It can look for particular things too.' if has('cv2', 'certifi') else ''))
    if not has('cv2', 'certifi') and yes('Also install the part that looks for particular things, such as rc cars?', True):
        ready('focus')
        print('Done.')


CHOICES = [('Pick moments from my videos', scan), ('Build a clip from a plan I saved', make),
           ('Watch folder: make clips for me', watch), ('Change what a watch folder makes', change),
           ('Set up, or check it is ready', check), ('Open the user guide', guide), ('Open the app, with buttons instead', app)]


def main():
    while True:
        print(f'\n=== clip_creator {clip.VERSION} ===\n')
        for i, (name, _) in enumerate(CHOICES, 1):
            print(f'  {i}. {name}')
        print('  q. Quit\n')
        try:
            got = ask('Choose').lower()
        except Back:
            return
        if got in ('q', 'quit', 'exit'):
            return
        if not (got.isdecimal() and 1 <= int(got) <= len(CHOICES)):
            print(f'Please type a number from 1 to {len(CHOICES)}, or q.')
            continue
        try:
            CHOICES[int(got) - 1][1]()
        except Back:
            print('Back to the menu.')
        except OSError as e:
            print(f'That did not work: {e}')


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    main()
