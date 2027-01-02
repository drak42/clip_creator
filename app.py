#!/usr/bin/env python3
"""clip_creator in a window. It does the same jobs as menu.py, and runs clip.py in the same way.

Start it with: python3 app.py   (or double-click app.command on a Mac, app.bat on Windows)
"""
import io, os, queue, re, signal, subprocess, sys, threading, time, webbrowser
from pathlib import Path
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    sys.exit('The app needs Tk, which this Python does not have. On Debian or Ubuntu: sudo apt install python3-tk'
             '\nWith Homebrew: brew install python-tk\nOr use the menu instead: python3 menu.py')

import clip, menu, serve

OWN = 'A file of my own'
MUSIC = {**{k: v for k, v in clip.TUNES.items()}, 'none': 'No music', 'file': OWN}
CLIPS = {'one': 'One from all the videos added', 'each': 'One for every video'}
LOOKS = {k: k.capitalize() for k in clip.LOOKS}
CHANGES = {k: v.capitalize() for k, v in menu.CHANGES.items()}
EFFECTS = {k: v.capitalize() for k, v in menu.EFFECTS.items()}
DETAILS = {'none': 'Not shown', 'auto': 'Found automatically'}
PHOTOS = {'some': 'A few between the moments', 'all': 'As many as fit', 'none': 'No photos'}
CORNER = {'off': 'Not shown', 'on': 'Top right corner'}
ZOOM = {'on': 'Slow zoom in', 'off': 'Keep still'}
SHAPES = {'wide': 'Wide', 'upright': 'Upright, for Shorts and Reels'}
FITS = {'fill': 'Fill the screen', 'whole': 'Show it all, over a blur'}
SITES = {'youtube': ('YouTube', 'https://www.youtube.com/upload'), 'instagram': ('Instagram', 'https://www.instagram.com/')}
TARGETS = {**menu.TARGETS, 'youtube whatsapp': 'Both'}
START = {'focus': '', 'avoid': '', 'length': '60', 'moment': '4', 'longest moment': '15', 'clips': 'one', 'photos': 'some', 'photo time': '3', 'photo zoom': 'on', 'title': '', 'subtitle': '', 'date': 'none', 'place': 'none', 'place on moments': 'off', 'end': 'Thanks for watching', 'music': 'auto',
         'music start': '0:00', 'sound': '0', 'look': 'vivid', 'transition': 'cut', 'effect': 'none', 'shape': 'wide', 'upright fit': 'fill', 'for': 'youtube'}


class App:
    def __init__(self, root):
        self.root, self.job, self.steps, self.lines, self.loaded = root, None, [], queue.Queue(), None
        self.over = self.stopping = self.from_page = False
        self.pages, self.jobs_done, self.why, self.fixed, self.using, self.made, self.saved = serve.Pages(), 0, '', [], '', None, None
        last = menu.recall()
        root.title(f'clip_creator {clip.VERSION}')
        root.minsize(720, 640)
        if root.tk.call('tk', 'windowingsystem') == 'x11':
            ttk.Style().theme_use('clam')            # the plain Linux one looks very old
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        self.tabs = ttk.Notebook(root)
        self.tabs.grid(row=0, column=0, sticky='ew', padx=12, pady=(12, 6))
        self.buttons = []
        self.scan_tab(last)
        self.make_tab(last)
        self.watch_tab(last)
        self.tabs.bind('<<NotebookTabChanged>>', lambda e: self.list_plans())
        low = ttk.Frame(root)
        low.grid(row=1, column=0, sticky='nsew', padx=12, pady=(0, 12))
        low.columnconfigure(0, weight=1)
        low.rowconfigure(2, weight=1)
        self.status = tk.StringVar(value='Ready')
        ttk.Label(low, textvariable=self.status).grid(row=0, column=0, sticky='w')
        self.stop_button = ttk.Button(low, text='Stop', command=self.stop, state='disabled')
        self.stop_button.grid(row=0, column=1, padx=6)
        b = ttk.Button(low, text='Set up', command=self.set_up)
        b.grid(row=0, column=2)
        self.buttons.append(b)
        ttk.Button(low, text='Guide', command=lambda: menu.show(menu.HERE / 'docs' / 'app.md')).grid(row=0, column=3, padx=(6, 0))
        ttk.Button(low, text='☕ Buy me a coffee', command=lambda: webbrowser.open(clip.COFFEE)).grid(row=0, column=4, padx=(6, 0))
        self.log = tk.Text(low, height=9, wrap='word', state='disabled', relief='flat', padx=8, pady=6, bg='#14181d', fg='#dfe4ea')
        self.log.grid(row=2, column=0, columnspan=5, sticky='nsew', pady=(6, 0))
        self.bar = ttk.Progressbar(low, maximum=100)
        self.bar.grid(row=1, column=0, columnspan=5, sticky='ew', pady=(6, 0))
        self.tick = root.after(100, self.poll)

    # ---- building the window

    def page(self, name, intro):
        f = ttk.Frame(self.tabs, padding=12)
        f.columnconfigure(1, weight=1)
        self.tabs.add(f, text=name)
        ttk.Label(f, text=intro, wraplength=640, justify='left').grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 8))
        return f

    def entry(self, f, row, label, value='', browse=None, width=None):
        v = tk.StringVar(value=value)
        ttk.Label(f, text=label).grid(row=row, column=0, sticky='w', padx=(0, 10), pady=3)
        e = ttk.Entry(f, textvariable=v, width=width or 20)
        e.grid(row=row, column=1, sticky='w' if width else 'ew', pady=3)
        if browse:
            ttk.Button(f, text='Choose...', command=lambda: browse(v)).grid(row=row, column=2, padx=(6, 0))
        return v, e

    def choice(self, f, row, label, options, value, typed=False):
        v = tk.StringVar(value=options[value])
        ttk.Label(f, text=label).grid(row=row, column=0, sticky='w', padx=(0, 10), pady=3)
        ttk.Combobox(f, textvariable=v, values=list(options.values()), state='normal' if typed else 'readonly', width=28).grid(row=row, column=1, sticky='w', pady=3)
        return v

    def row_of_buttons(self, f, row, *items):
        bar = ttk.Frame(f)
        bar.grid(row=row, column=0, columnspan=3, sticky='w', pady=(10, 0))
        for text, do, always in items:
            b = ttk.Button(bar, text=text, command=lambda do=do: self.safely(do))
            b.pack(side='left', padx=(0, 8))
            if not always:
                self.buttons.append(b)

    def scan_tab(self, last):
        f = self.page('1. Pick moments', 'Look through a folder of videos and photos. A page then opens in your browser, where you pick the moments, wording, music and effects, and build the clip.')
        self.videos, _ = self.entry(f, 1, 'Folder of videos', last.get('videos', ''), self.folder)
        self.only, _ = self.entry(f, 2, 'Only names with')
        self.star, _ = self.entry(f, 3, 'Star moments showing')
        self.shun, _ = self.entry(f, 4, 'Avoid')
        ttk.Label(f, text='You can leave these three empty. Examples: 3885 3886, then rc cars, then walking behind a person').grid(row=5, column=1, columnspan=2, sticky='w')
        self.every, _ = self.entry(f, 6, 'Seconds between pictures', '6', width=8)
        self.suggest, _ = self.entry(f, 7, 'Moments to star', '20', width=8)
        self.longest, _ = self.entry(f, 8, 'Stay with action, seconds', '15', width=8)
        self.jobs, _ = self.entry(f, 9, 'Pictures at once', '4', width=8)
        self.stills = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text='Show photos as well', variable=self.stills).grid(row=10, column=1, sticky='w', pady=3)
        self.songs, _ = self.entry(f, 11, 'My music folder', last.get('music', ''), self.folder)
        self.page_folder, _ = self.entry(f, 12, 'Put the page in', str(menu.HERE / 'work'), self.folder)
        self.row_of_buttons(f, 13, ('Look through the videos', self.scan, False), ('Open the page again', self.open_page, True))

    def make_tab(self, last):
        f = self.page('2. Build a clip', 'You can build from the page itself. Or choose a plan you saved from it here. The newest is first. Try a quick draft before the real one.')
        self.plans, self.extra = [], None
        box = ttk.Frame(f)
        box.grid(row=1, column=0, columnspan=3, sticky='ew')
        box.columnconfigure(0, weight=1)
        self.list = tk.Listbox(box, height=8, exportselection=False)
        self.list.grid(row=0, column=0, sticky='ew')
        self.save_in, _ = self.entry(f, 2, 'Save the clip in', '', self.folder)
        ttk.Label(f, text='Leave this empty to save it next to the plan.').grid(row=3, column=1, sticky='w')
        self.row_of_buttons(f, 4, ('Quick draft', lambda: self.make(True), False), ('Build the clip', lambda: self.make(False), False),
                            ('Choose another plan...', self.other_plan, True))
        self.row_of_buttons(f, 5, *((f'Put it on {name}...', lambda site=site: self.share(site), True) for site, (name, _) in SITES.items()))
        self.list_plans()

    def watch_tab(self, last):
        f = self.page('Watch folder', 'Have clips made for you from any videos and photos you put in a folder. Any folder will do, and a new one is made if you type its name.')
        self.home, e = self.entry(f, 1, 'Watch folder', last.get('watch', ''), lambda v: self.folder(v) and self.load())
        for event in ('<Return>', '<FocusOut>'):
            e.bind(event, lambda _: self.safely(self.load))
        sides = ttk.Frame(f)
        sides.grid(row=2, column=0, columnspan=3, sticky='ew', pady=(6, 0))
        a, b = ttk.Frame(sides), ttk.Frame(sides)
        for i, side in enumerate((a, b)):
            sides.columnconfigure(i, weight=1, uniform='x')
            side.grid(row=0, column=i, sticky='new', padx=(0, 0) if i else (0, 16))
            side.columnconfigure(1, weight=1)
        s = self.set = {}
        s['focus'], _ = self.entry(a, 0, 'Clips about')
        s['avoid'], _ = self.entry(a, 1, 'Avoid')
        s['length'], _ = self.entry(a, 2, 'Clip length, seconds', width=8)
        s['moment'], _ = self.entry(a, 3, 'Each moment, seconds', width=8)
        s['longest moment'], _ = self.entry(a, 4, 'Stay with action, up to', width=8)
        s['clips'] = self.choice(a, 5, 'How many clips', CLIPS, 'one')
        s['title'], _ = self.entry(a, 6, 'Title')
        s['subtitle'], _ = self.entry(a, 7, 'Smaller line')
        s['end'], _ = self.entry(a, 8, 'End title')
        s['date'] = self.choice(a, 9, 'Date on intro', DETAILS, 'none', typed=True)
        s['place'] = self.choice(a, 10, 'Place on intro', DETAILS, 'none', typed=True)
        s['place on moments'] = self.choice(a, 11, 'Place on each moment', CORNER, 'off')
        s['music'] = self.choice(b, 0, 'Music', MUSIC, 'auto')
        self.song, _ = self.entry(b, 1, 'My music', '', self.song_file)
        s['music start'], _ = self.entry(b, 2, 'Start my music at', width=8)
        s['sound'], _ = self.entry(b, 3, 'Camera sound, 0-100', width=8)
        s['look'] = self.choice(b, 4, 'Look', LOOKS, 'vivid')
        s['transition'] = self.choice(b, 5, 'Between moments', CHANGES, 'cut')
        s['effect'] = self.choice(b, 6, 'On every moment', EFFECTS, 'none')
        s['photos'] = self.choice(b, 7, 'Photos', PHOTOS, 'some')
        s['photo time'], _ = self.entry(b, 8, 'Each photo, seconds', width=8)
        s['photo zoom'] = self.choice(b, 9, 'Photo movement', ZOOM, 'on')
        s['shape'] = self.choice(b, 10, 'Shape', SHAPES, 'wide')
        s['upright fit'] = self.choice(b, 11, 'Wide videos, if upright', FITS, 'fill')
        s['for'] = self.choice(a, 12, 'Make it for', TARGETS, 'youtube')
        self.fill(START)
        self.first = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text='Let me check the moments and words before a clip is built (not used by Start watching)', variable=self.first).grid(
            row=3, column=0, columnspan=3, sticky='w', pady=(8, 0))
        self.row_of_buttons(f, 4, ('Start watching', lambda: self.watch(), False), ('Make a clip now', lambda: self.watch('--once'), False),
                            ('Do them all again', lambda: self.watch('--once', '--redo'), False), ('Save settings', self.save, True),
                            ('Open clips', self.open_clips, True))
        if self.home.get():
            self.safely(self.load)

    # ---- small helpers

    def safely(self, do):
        try:
            do()
        except (clip.Problem, OSError, UnicodeError) as e:
            messagebox.showwarning('clip_creator', str(e))

    def folder(self, v):
        got = filedialog.askdirectory(initialdir=v.get() or str(Path.home()))
        if got:
            v.set(got)
        return bool(got)

    def song_file(self, v):
        got = filedialog.askopenfilenames(title='Choose one or more songs')
        if got:
            v.set(' | '.join(got))
            self.set['music'].set(OWN)

    def existing(self, v, what):
        p = menu.tidy(v.get())
        if not v.get().strip() or not p.is_dir():
            raise clip.Problem(f'Choose the {what} first.' if not v.get().strip() else f'That folder was not found: {p}')
        return p.resolve()

    @staticmethod
    def number(v, what, low, high=None):
        try:
            n = float(v.get())
            if n >= low and (high is None or n <= high):
                return f'{n:g}'
        except ValueError:
            pass
        raise clip.Problem(f'{what} must be a number from {low:g}' + (f' to {high:g}.' if high is not None else ' up.'))

    def say(self, text, replace=False):
        self.log.configure(state='normal')
        if replace:
            self.log.delete('end-1c linestart', 'end-1c')
        self.log.insert('end', text)
        self.log.see('end')
        self.log.configure(state='disabled')

    # ---- running clip.py, one job at a time

    def missing(self, focus):
        """The commands that would set up whatever is not there yet."""
        steps, pip = [], [menu.PYTHON, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r']
        if not menu.PYTHON.is_file():
            steps.append([sys.executable, '-m', 'venv', menu.HERE / '.venv'])
        if not menu.has('PIL', 'pillow_heif'):
            steps.append([*pip, menu.HERE / 'requirements.txt'])
        if focus and not menu.has('cv2', 'certifi'):
            steps.append([*pip, menu.HERE / 'requirements-focus.txt'])
        return steps

    def start(self, args, name, done=None, focus=False, ask=True):
        """Run clip.py with args, setting things up first if needed. done() is called if it all works."""
        if self.job or self.steps:
            raise clip.Problem('Something is already running. Wait for it, or press Stop.')
        clip.tool('ffmpeg'), clip.tool('ffprobe')
        steps = self.missing(focus)
        if steps and ask and not messagebox.askyesno('clip_creator', 'This needs a few parts installing first, from the internet. Do it now?'):
            return
        self.steps = [('Setting up', s) for s in steps]
        if args:
            self.steps.append((name, [menu.PYTHON, menu.HERE / 'clip.py', *args]))
        self.done, self.stopping, self.why, self.fixed, self.using = done, False, '', [], ''
        for b in self.buttons:
            b.configure(state='disabled')
        self.stop_button.configure(state='normal')
        self.next()

    def next(self):
        name, command = self.steps.pop(0)
        self.doing = name
        self.status.set(name + '...')
        self.bar['value'] = 0
        self.say(f'\n{name}\n')
        extra = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
        try:
            self.job = subprocess.Popen([str(c) for c in command], cwd=menu.HERE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT,
                                        env={**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8'}, **extra)
        except OSError as e:
            self.say(f'{e}\n')
            self.finish(False)
            return
        threading.Thread(target=self.read, args=(self.job,), daemon=True).start()

    def read(self, job):
        with io.TextIOWrapper(job.stdout, encoding='utf-8', errors='replace', newline='') as out:      # keeps \r, used for progress
            for line in out:
                if line.strip() != 'Press Ctrl+C to stop.':        # there is a button for that here
                    self.lines.put(line)
        self.lines.put(job.wait())

    def answer(self):
        """Do what the page in the browser asks."""
        try:
            while True:
                what, details, answer = self.pages.asks.get_nowait()
                if answer.late:
                    continue
                try:
                    answer.put(self.build_from_page(details) if what == 'build' else self.share(details.get('site'), True))
                except (clip.Problem, OSError, UnicodeError) as e:
                    answer.put({'problem': str(e)})
        except queue.Empty:
            pass

    def tell_page(self, state, **more):
        self.pages.status = {'job': self.jobs_done, 'state': state, 'text': self.status.get(), 'percent': float(self.bar['value']), **more}

    def poll(self):
        self.answer()
        try:
            while True:
                got = self.lines.get_nowait()
                if isinstance(got, int):
                    self.job = None
                    if got == 0 and self.steps and not self.stopping:
                        self.next()
                    else:
                        self.finish(got == 0)
                    continue
                if got.startswith('Using: '):
                    self.using = got[7:].strip()
                if got.startswith('Fixed: '):
                    self.fixed.append(got[7:].strip())
                if got.startswith('Problem: ') or self.why:
                    self.why = (self.why + got.replace('\r\n', '\n'))[:1000]
                far = re.match(r'\s+(\d[\d,]*/\d[\d,]* .*?, )?(\d+)%(.*)', got)
                if far and not self.stopping:
                    self.bar['value'] = int(far[2])
                    self.status.set(f'{self.doing}: {far[1] or ""}{far[2]}%{far[3].rstrip()}' + (f'   (using the {self.using.split(" (")[0]})' if self.using else ''))
                self.say(got.rstrip('\r\n') + ('' if got.endswith('\r') else '\n'), self.over)
                self.over = got.endswith('\r')      # the next line replaces this one, as in a terminal
        except queue.Empty:
            pass
        if self.from_page:
            self.tell_page('running')
        self.tick = self.root.after(100, self.poll)

    def finish(self, worked):
        self.steps, self.over = [], False
        self.bar['value'] = 100 if worked and not self.stopping else 0
        self.status.set('Stopped' if self.stopping else 'Done' + (f'. {clip.count(len(self.fixed), "thing")} had to change: see "Fixed" below' if self.fixed else '') if worked else 'That did not work. What to do is below.')
        for b in self.buttons:
            b.configure(state='normal')
        self.stop_button.configure(state='disabled')
        if worked and not self.stopping and self.done:
            self.safely(self.done)
        if self.from_page:
            self.from_page = False
            good = worked and not self.stopping
            self.tell_page('done' if good else 'failed', files=[p.name for p in self.latest] if good else [], fixed=self.fixed if good else [],
                           text='' if good else 'Stopped.' if self.stopping else self.why.removeprefix('Problem: ').partition('\nDetails: ')[0].strip() or 'That did not work. The app says why.')
        self.list_plans()

    def stop(self):
        job, self.stopping = self.job, True
        if not job:
            return
        self.status.set('Stopping...')
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(job.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(job.pid, signal.SIGINT)       # the same as Ctrl+C in a terminal
            except ProcessLookupError:
                pass
            self.root.after(3000, lambda: self.job is job and self.end(job))

    @staticmethod
    def end(job):
        """For a job that takes no notice of Ctrl+C."""
        try:
            os.killpg(job.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    def close(self):
        if self.job:
            if not messagebox.askyesno('clip_creator', 'Something is still running. Stop it and close?'):
                return
            job = self.job
            if job:
                self.stop()
                try:
                    job.wait(3)
                except subprocess.TimeoutExpired:
                    job.kill() if os.name == 'nt' else self.end(job)
        self.pages.close()
        self.root.after_cancel(self.tick)           # a timer left waiting can crash Tk on a Mac
        self.root.destroy()

    # ---- the jobs

    def set_up(self):
        def go():
            if self.missing(True):
                self.start([], '', lambda: self.say('Everything is installed.\n'), focus=True)
            else:
                clip.tool('ffmpeg'), clip.tool('ffprobe')
                self.say('\nEverything is installed.\n')
        self.safely(go)

    def scan(self):
        folder, out = self.existing(self.videos, 'folder of videos'), menu.tidy(self.page_folder.get() or str(menu.HERE / 'work')).resolve()
        only, focus = self.only.get().replace(',', ' ').split(), self.star.get().strip()
        avoid = self.shun.get().strip()
        args = ['scan', folder, *(['--only', *only] if only else []), *(['--focus', focus] if focus else []), *(['--avoid', avoid] if avoid else []),
                '--every', self.number(self.every, 'Seconds between pictures', .5), '--suggest', self.whole(self.suggest, 'Moments to star', 0),
                '--longest', self.number(self.longest, 'Stay with action', 0, 120),
                '--jobs', self.whole(self.jobs, 'Pictures at once', 1, 16), *([] if self.stills.get() else ['--photos', 'no'])]
        menu.remember(videos=folder)
        if self.songs.get().strip():
            args += ['--music', self.existing(self.songs, 'music folder')]
            menu.remember(music=args[-1])

        def done():
            self.open_page()
            self.say('The page should open in your browser. Pick your moments, then press Quick draft or Build the clip there.\n')
        self.start([*args, '--out', out], 'Looking through the videos', done, bool(focus or avoid))

    def whole(self, v, what, low, high=None):
        return f'{float(self.number(v, what, low, high)):.0f}'

    def open_page(self):
        page = menu.tidy(self.page_folder.get()).resolve() / 'pick.html'
        if not page.is_file():
            raise clip.Problem('There is no page yet. Look through some videos first.')
        self.show_page(page.parent)

    def show_page(self, folder):
        try:
            webbrowser.open(self.pages.url(folder))
        except OSError:                             # it still works as a plain file, with Save plan
            webbrowser.open((folder / 'pick.html').as_uri())

    def list_plans(self):
        chosen = self.chosen()
        found = menu.plans()
        if self.extra and self.extra.is_file() and self.extra not in found:
            found.insert(0, self.extra)
        self.plans = found
        self.list.delete(0, 'end')
        for p in found:
            self.list.insert('end', f'{p.name}   ({p.parent.name}, {time.strftime("%d %b %H:%M", time.localtime(p.stat().st_mtime))})')
        if found:
            self.list.selection_set(found.index(chosen) if chosen in found else 0)

    def chosen(self):
        at = self.list.curselection()
        return self.plans[at[0]] if at and at[0] < len(self.plans) else None

    def other_plan(self):
        got = filedialog.askopenfilename(filetypes=[('Plans', '*.txt')])
        if got:
            self.extra = Path(got).resolve()
            self.list_plans()
            self.list.selection_clear(0, 'end')
            self.list.selection_set(self.plans.index(self.extra))

    def make(self, draft):
        plan = self.chosen()
        if not plan:
            raise clip.Problem('There are no plans yet. Save one from the page, or choose one.')
        self.build(plan, draft)

    def build(self, plan, draft):
        out = menu.tidy(self.save_in.get()).resolve() if self.save_in.get().strip() else plan.parent
        menu.remember(plan=plan)
        before = {*out.glob('*.mp4')}

        def done():
            self.latest = sorted(p for p in out.glob(f'{menu.glob_safe(plan.stem)}-*.mp4') if p not in before)
            if self.latest and not draft:           # the YouTube one, if there is a WhatsApp one too
                self.made = next((p for p in self.latest if '-youtube' in p.name), self.latest[0]), title
            for p in self.latest:
                menu.show(p)
        self.latest, title = [], next((line.partition(':')[2].strip() for line in plan.read_text(encoding='utf-8-sig').splitlines() if line.lower().startswith('title:')), '')
        self.start(['make', plan, '--out', out, *(['--draft'] if draft else [])], 'Building a draft' if draft else 'Building the clip', done)

    def build_from_page(self, details):
        """Save the plan the page sent, and build it."""
        text, draft = details.get('plan'), bool(details.get('draft'))
        if not isinstance(text, str):
            raise clip.Problem('The page did not send a plan.')
        if self.job or self.steps:
            raise clip.Problem('The app is busy with something else. Wait for it, or press Stop there.')
        if self.missing(False):
            raise clip.Problem('Press Set up in the app first.')
        if not (self.saved and self.saved.is_file() and self.saved.read_text(encoding='utf-8') == text):      # a draft, then the real one: one plan
            home = Path.home() / 'Downloads'
            self.saved = clip.free_name((home if home.is_dir() else Path.home()) / 'plan.txt')
            self.saved.write_text(text, encoding='utf-8')
        self.jobs_done += 1
        self.from_page = True                       # first, as it can fail straight away
        self.tell_page('running')
        try:
            self.build(self.saved, draft)
        except Exception:
            self.from_page = False
            raise
        return {'job': self.jobs_done}

    def share(self, site, from_page=False):
        """Get the finished clip ready to upload: show the file, copy its title, and open the website."""
        if site not in SITES:
            raise clip.Problem('That website is not known.')
        name, address = SITES[site]
        file, title = self.made or (None, '')
        if not file or not file.is_file():
            if from_page:
                raise clip.Problem('Build the clip first. A draft is too small to share.')
            got = filedialog.askopenfilename(title=f'Which clip should go on {name}?', filetypes=[('Clips', '*.mp4')])
            if not got:
                return
            file, title = Path(got), ''
        if title:
            self.root.clipboard_clear()
            self.root.clipboard_append(title)
        webbrowser.open(address)
        menu.reveal(file)
        text = f'Drag {file.name} from its folder onto the {name} page.' + (' Its title is copied, ready to paste.' if title else '')
        self.say(f'\n{text}\n')
        return {'text': text}

    # ---- the watch folder

    def fill(self, values):
        shown = {'date': DETAILS, 'place': DETAILS, 'place on moments': CORNER, 'clips': CLIPS, 'look': LOOKS, 'transition': CHANGES, 'effect': EFFECTS, 'photos': PHOTOS, 'photo zoom': ZOOM, 'shape': SHAPES, 'upright fit': FITS, 'for': TARGETS}
        for k, v in values.items():
            if k == 'music':
                known = v.lower() in MUSIC and v.lower() != 'file'
                self.set[k].set(MUSIC[v.lower()] if known else OWN)
                self.song.set('' if known else v)
            elif k in shown:
                self.set[k].set(shown[k].get(' '.join(sorted(v.lower().replace(',', ' ').split(), reverse=True)) if k == 'for' else v.lower(), v))
            elif k in self.set:
                self.set[k].set(v)

    def load(self):
        """Show the settings of the folder that is typed in, if it has any."""
        if not self.home.get().strip():
            return
        home = menu.tidy(self.home.get()).resolve()
        if home != self.loaded and (home / 'clip.txt').is_file():
            self.fill(menu.current(home / 'clip.txt'))
            self.loaded = home

    def save(self):
        if not self.home.get().strip():
            raise clip.Problem('Choose the watch folder first.')
        home = menu.tidy(self.home.get()).resolve()
        file = home / 'clip.txt'
        if home != self.loaded and file.is_file():
            self.load()
            raise clip.Problem('That folder already has settings, so they are shown now. Check them, then press the button again.')
        key = lambda options, k: next((a for a, b in options.items() if b == self.set[k].get()), self.set[k].get())
        new = {k: ' '.join(v.get().split()) for k, v in self.set.items()}
        new.update(length=self.number(self.set['length'], 'Clip length', 1, 1800), sound=self.number(self.set['sound'], 'Camera sound', 0, 100))
        new['moment'] = self.number(self.set['moment'], 'Each moment', 1, float(new['length']))
        new['longest moment'] = 'off' if new['longest moment'].lower() in ('', '0', 'off') else self.number(self.set['longest moment'], 'Stay with action', 1, 120)
        new['photo time'] = self.number(self.set['photo time'], 'Each photo', 1, 60)
        for k, options in (('date', DETAILS), ('place', DETAILS), ('place on moments', CORNER), ('clips', CLIPS), ('music', MUSIC), ('look', LOOKS), ('transition', CHANGES), ('effect', EFFECTS), ('photos', PHOTOS), ('photo zoom', ZOOM), ('shape', SHAPES), ('upright fit', FITS), ('for', TARGETS)):
            new[k] = key(options, k)
        if new['music'] == 'file':
            new['music'] = ' | '.join(x if x.lower() in clip.TUNES else str(menu.tidy(x)) for x in map(str.strip, self.song.get().split('|')) if x)
            if not clip.tracks(new['music'], home):
                raise clip.Problem('Choose your music file, or pick other music.')
        else:
            new['music start'] = '0:00'
        if new['subtitle'] and not new['title']:
            raise clip.Problem('The smaller line needs a title above it.')
        home.mkdir(parents=True, exist_ok=True)
        old = file.read_text(encoding='utf-8-sig') if file.is_file() else clip.STARTER.format(focus='')
        file.write_text(menu.with_settings(old, new), encoding='utf-8')
        self.loaded = home
        menu.remember(watch=home)
        clip.read_request(file)             # says what is wrong, if anything is
        self.say(f'Settings saved in {file}\n')
        return home

    def watch(self, *switches):
        home = self.save()
        if not switches:
            self.say(f'Copy videos and photos into {home}\nClips will appear in {home / "clips"}. Press Stop when you have finished.\n')
        focus = bool(self.set['focus'].get().strip() or self.set['avoid'].get().strip())
        if switches and self.first.get() and self.set['clips'].get() == CLIPS['one']:
            out = menu.tidy(self.page_folder.get() or str(menu.HERE / 'work')).resolve()
            began = time.time() - 2

            def check():
                if (out / 'pick.html').is_file() and (out / 'pick.html').stat().st_mtime >= began:
                    self.show_page(out)
                    self.say('The page should open in your browser. Check the moments and words, then press Quick draft or Build the clip there.\n')
                else:
                    self.status.set('There was nothing to check. The reason is below.')
            self.start(['watch', home, *switches, '--check', '--page', out], 'Choosing moments', check, focus)
            return
        self.start(['watch', home, *switches], 'Making a clip' if switches else 'Watching', self.open_clips if switches else None, focus)

    def open_clips(self):
        clips = self.existing(self.home, 'watch folder') / 'clips'
        if not clips.is_dir():
            raise clip.Problem('There are no clips there yet.')
        menu.show(clips)


def main():
    try:
        root = tk.Tk()
    except tk.TclError as e:
        sys.exit(f'The window could not open: {e}\nUse the menu instead: python3 menu.py')
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
