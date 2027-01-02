"""Run with: python3 tests/test_app.py   (it needs a screen; on Linux without one, use xvfb-run)"""
import contextlib, gc, io, json, os, sys, tempfile, threading, time, unittest, urllib.request
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tkinter as tk
import app, clip, menu


class Window(unittest.TestCase):
    def gone(self):
        """Clear the closed window away here. Left to Python, one of the app's other threads may do it, and Tk on a Mac then crashes."""
        self.__dict__.pop('a', None), self.__dict__.pop('root', None)
        gc.collect()

    def setUp(self):
        self.addCleanup(self.gone)                          # added first, so it is done last
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()
        (self.d / 'my videos').mkdir()
        (self.d / 'Downloads').mkdir()
        self.box = mock.Mock()
        for p in (mock.patch.object(menu, 'MEMORY', self.d / 'work' / 'menu.json'), mock.patch.object(menu, 'show', mock.Mock()),
                  mock.patch.object(app, 'messagebox', self.box), mock.patch.object(app.webbrowser, 'open'),
                  mock.patch.object(Path, 'home', lambda: self.d), mock.patch.object(clip, 'tool', lambda n: n),
                  mock.patch.object(app.App, 'missing', lambda s, f: [])):
            p.start()
            self.addCleanup(p.stop)
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.a = app.App(self.root)
        self.addCleanup(lambda: self.root.after_cancel(self.a.tick))       # before the window goes
        self.root.update()

    def ran(self, press):
        """What would be run. clip.py must accept it."""
        with mock.patch.object(self.a, 'next'):
            self.a.safely(press)
        self.assertFalse(self.box.showwarning.called, self.box.showwarning.call_args)
        args = [str(x) for x in self.a.steps[-1][1][2:]]
        self.a.finish(False)
        with mock.patch.object(clip, args[0]) as f, contextlib.redirect_stderr(io.StringIO()):
            clip.main(args)
            self.assertTrue(f.called)
        return args

    def refused(self, press, words):
        self.a.safely(press)
        self.assertIn(words, self.box.showwarning.call_args[0][1])
        self.assertEqual((self.a.steps, self.a.job), ([], None))
        self.box.showwarning.reset_mock()

    def wait(self, until, limit=30):
        end = time.time() + limit
        while not until():
            self.assertLess(time.time(), end, self.a.log.get('1.0', 'end'))
            self.root.update()
            time.sleep(.02)

    def test_scan(self):
        self.refused(self.a.scan, 'Choose the folder of videos')
        self.a.videos.set(str(self.d / 'my videos'))
        self.a.only.set('3885, 3886')
        self.a.star.set('rc cars, horses')
        self.a.shun.set('walking behind a person')
        self.a.suggest.set('0')
        self.a.page_folder.set(str(self.d / 'pages'))
        self.assertEqual(self.ran(self.a.scan), ['scan', str(self.d / 'my videos'), '--only', '3885', '3886', '--focus', 'rc cars, horses', '--avoid', 'walking behind a person',
                                                 '--every', '6', '--suggest', '0', '--longest', '15', '--jobs', '4', '--out', str(self.d / 'pages')])
        self.a.stills.set(False)
        self.assertEqual(self.ran(self.a.scan)[-4:-2], ['--photos', 'no'])
        self.a.jobs.set('lots')
        self.refused(self.a.scan, 'Pictures at once')
        self.refused(self.a.open_page, 'no page yet')

    def test_make(self):
        self.refused(lambda: self.a.make(True), 'no plans yet')
        plan = self.d / 'Downloads' / 'plan (1).txt'
        plan.write_text('x')
        self.a.list_plans()
        base = ['make', str(plan), '--out', str(plan.parent)]
        self.assertEqual(self.ran(lambda: self.a.make(True)), base + ['--draft'])
        self.assertEqual(self.ran(lambda: self.a.make(False)), base)

    def ask(self, what, **details):
        """What the page gets back when it asks the app for something."""
        url, got = app.webbrowser.open.call_args_list[0][0][0], []
        def go():
            r = urllib.request.Request(url.replace('pick.html', what), json.dumps(details).encode() if details else None,
                                       {'Origin': url[:url.index('/', 8)], 'Content-Type': 'application/json'})
            got.append(json.load(urllib.request.urlopen(r, timeout=20)))
        threading.Thread(target=go, daemon=True).start()
        self.wait(lambda: got)
        return got[0]

    def test_build_from_page(self):
        page, plan = self.d / 'pages', 'title: River crawl\nplace: none\n\na.mp4 | 0:00 | 2\n'
        page.mkdir()
        (page / 'pick.html').write_text('x')
        self.a.page_folder.set(str(page))
        self.a.open_page()
        self.addCleanup(self.a.pages.close)
        self.assertIn('Build the clip first', self.ask('share', site='youtube')['problem'])
        fake = self.d / 'fake.py'                           # stands in for clip.py
        fake.write_text('import sys, pathlib, time\np = pathlib.Path(sys.argv[2])\nprint("Using: graphics card (Some Card)")\nprint("  50%")\nprint("Fixed: a.mp4 was shortened.")\n'
                        'if "bad" in p.read_text():\n    end = time.time() + 20\n    while time.time() < end and not p.with_name("go").exists(): time.sleep(.02)\n'
                        '    sys.exit("Problem: That is no good.\\nWhat to do: Try this.\\nDetails: long and technical")\n'
                        'kind = "draft" if "--draft" in sys.argv else "youtube"\n(p.parent / f"{p.stem}-{kind}.mp4").write_text("x")\n')
        real = self.a.next

        def instead():
            name, command = self.a.steps[0]
            self.a.steps[0] = name, [sys.executable, fake, *command[2:]]
            real()
        with mock.patch.object(self.a, 'next', instead):
            for draft, name in ((True, 'plan-draft.mp4'), (False, 'plan-youtube.mp4')):
                job = self.ask('build', plan=plan, draft=draft)['job']
                self.wait(lambda: not self.a.job and not self.a.from_page)
                s = self.ask('status')
                self.assertEqual((s['job'], s['state'], s['files']), (job, 'done', [name]))
                self.assertEqual(s['fixed'], ['a.mp4 was shortened.'])
                self.assertEqual(self.a.using, 'graphics card (Some Card)')
                self.assertIn('1 thing had to change', self.a.status.get())
            self.assertEqual([p.name for p in (self.d / 'Downloads').glob('*.txt')], ['plan.txt'])      # one plan for both
            self.ask('build', plan=plan + '# bad', draft=False)
            self.assertIn('busy', self.ask('build', plan=plan, draft=False)['problem'])
            (self.d / 'Downloads' / 'go').touch()               # the job waits for this, so it is sure to be busy above
            self.wait(lambda: not self.a.job and not self.a.from_page)
        s = self.ask('status')
        self.assertEqual((s['state'], s['text']), ('failed', 'That is no good.\nWhat to do: Try this.'))
        with mock.patch.object(menu, 'reveal') as shown:
            said = self.ask('share', site='youtube')
        self.assertIn('plan-youtube.mp4', said['text'])
        self.assertEqual(shown.call_args[0][0].name, 'plan-youtube.mp4')
        self.assertEqual(app.webbrowser.open.call_args[0][0], 'https://www.youtube.com/upload')
        self.assertEqual(self.root.clipboard_get(), 'River crawl')

    def test_watch(self):
        w = self.d / 'Drop'
        self.a.home.set(str(w))
        self.a.fill({'focus': 'rc cars', 'avoid': 'legs and feet', 'length': '30', 'moment': '5', 'longest moment': '0', 'clips': 'each', 'title': 'Trail | day: 1', 'music': 'driving', 'date': 'auto', 'place': 'Woodhill Forest', 'place on moments': 'on',
                     'look': 'black and white', 'transition': 'mix', 'effect': 'slow zoom', 'photos': 'all', 'photo time': '2', 'photo zoom': 'off', 'shape': 'upright', 'upright fit': 'whole', 'for': 'whatsapp, youtube'})
        self.assertEqual(self.ran(lambda: self.a.watch('--once', '--redo')), ['watch', str(w), '--once', '--redo'])      # a clip each can't be checked
        self.a.set['clips'].set(app.CLIPS['one'])
        self.a.page_folder.set(str(self.d / 'pages'))
        self.assertEqual(self.ran(lambda: self.a.watch('--once')), ['watch', str(w), '--once', '--check', '--page', str(self.d / 'pages')])
        self.a.done()
        self.assertFalse(app.webbrowser.open.called)        # no page was made
        self.assertIn('nothing to check', self.a.status.get())
        (self.d / 'pages').mkdir()
        (self.d / 'pages' / 'pick.html').write_text('x')
        self.a.done()
        self.assertTrue(app.webbrowser.open.called)
        self.a.first.set(False)
        self.assertEqual(self.ran(lambda: self.a.watch('--once')), ['watch', str(w), '--once'])
        self.a.set['clips'].set(app.CLIPS['each'])
        self.assertEqual(self.ran(self.a.watch), ['watch', str(w)])
        got = clip.read_request(w / 'clip.txt')
        want = {'focus': 'rc cars', 'avoid': 'legs and feet', 'length': 30, 'moment': 5, 'longest moment': 0, 'clips': 'each', 'title': 'Trail | day: 1', 'end': 'Thanks for watching', 'music': 'driving', 'date': 'auto', 'place': 'Woodhill Forest', 'place on moments': 'on',
                'look': 'black and white', 'transition': 'mix', 'effect': 'slow zoom', 'photos': 'all', 'photo time': 2, 'photo zoom': 'off', 'shape': 'upright', 'upright fit': 'whole', 'for': 'youtube whatsapp'}
        self.assertEqual({k: got[k] for k in want}, want)
        text = (w / 'clip.txt').read_text(encoding='utf-8')
        self.assertIn('# How long the clip should be', text)
        self.a.fill(app.START)                              # another folder's settings are never written over unseen
        self.a.loaded = None
        self.refused(self.a.watch, 'already has settings')
        self.assertEqual((w / 'clip.txt').read_text(encoding='utf-8'), text)
        self.assertEqual(self.a.set['title'].get(), 'Trail | day: 1')
        self.a.save()
        self.assertEqual((w / 'clip.txt').read_text(encoding='utf-8'), text)
        self.a.set['moment'].set('40')
        self.refused(self.a.save, 'Each moment')
        self.a.set['moment'].set('5')
        self.a.set['music'].set(app.OWN)
        self.refused(self.a.save, 'music file')
        self.a.song.set('calm | Driving')                   # several, one after another
        self.a.save()
        self.assertEqual(clip.read_request(w / 'clip.txt')['music'], 'calm | driving')
        self.a.song.set('calm | gone.mp3')
        self.refused(self.a.save, 'Music not found')

    def test_coffee(self):
        found = []

        def look(w):
            found.extend([w] if isinstance(w, app.ttk.Button) and 'coffee' in str(w['text']) else [])
            [look(x) for x in w.winfo_children()]
        look(self.root)
        found[0].invoke()
        app.webbrowser.open.assert_called_once_with(clip.COFFEE)

    def test_offers_every_choice(self):
        self.assertEqual({*app.START}, {*clip.DEFAULTS, *clip.WATCH} - {'folder'})
        self.assertEqual({*app.EFFECTS}, clip.EFFECTS)
        self.assertEqual({*app.CHANGES}, {*clip.CHANGES, 'mix'})

    def test_running_and_stopping(self):
        def job(code):
            self.a.stopping, self.a.done = False, mock.Mock()
            self.a.steps = [('Testing', [sys.executable, '-c', code])]
            self.a.next()
        job("print('one'); print('\\r 1/2', end=''); print('\\r 2/2')")
        self.wait(lambda: self.a.status.get() == 'Done')
        self.assertTrue(self.a.done.called)
        said = self.a.log.get('1.0', 'end')
        self.assertIn('one\n 2/2\n', said)
        self.assertNotIn('1/2', said)
        self.assertEqual(self.a.bar['value'], 100)
        job("import time; print('\\r  5/10 pictures checked for rc cars, horses, 50%, about 2 minutes left\\r', end=' '); time.sleep(60)")
        self.wait(lambda: self.a.status.get() == 'Testing: 5/10 pictures checked for rc cars, horses, 50%, about 2 minutes left')
        self.assertEqual(self.a.bar['value'], 50)
        self.a.stop()
        self.wait(lambda: self.a.job is None, 10)
        self.assertEqual(self.a.bar['value'], 0)
        job("import time; print('Using: graphics card (Some Card)'); print('  10%', flush=True); time.sleep(1.5); print('Using: processor'); print('  20%', flush=True); time.sleep(60)")
        self.wait(lambda: self.a.status.get() == 'Testing: 10%   (using the graphics card)')
        self.wait(lambda: self.a.status.get() == 'Testing: 20%   (using the processor)')      # if the card can't do it
        self.a.stop()
        self.wait(lambda: self.a.job is None, 10)
        job('raise SystemExit("Problem: no")')
        self.wait(lambda: self.a.job is None)
        self.assertIn('did not work', self.a.status.get())
        self.assertFalse(self.a.done.called)
        for i, first in enumerate(('', 'import signal; signal.signal(signal.SIGINT, signal.SIG_IGN)\n')):    # the second ignores Ctrl+C
            job(f"{first}print('ready{i}')\nimport time\ntime.sleep(60)")
            self.wait(lambda: f'ready{i}' in self.a.log.get('1.0', 'end'))
            self.a.stop()
            self.wait(lambda: self.a.job is None, 10)
            self.assertEqual(self.a.status.get(), 'Stopped')
            self.assertFalse(self.a.done.called)


if __name__ == '__main__':
    unittest.main()
