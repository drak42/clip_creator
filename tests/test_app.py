"""Run with: python3 tests/test_app.py   (it needs a screen; on Linux without one, use xvfb-run)"""
import contextlib, io, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tkinter as tk
import app, clip, menu


class Window(unittest.TestCase):
    def setUp(self):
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
        self.a.suggest.set('0')
        self.a.page_folder.set(str(self.d / 'pages'))
        self.assertEqual(self.ran(self.a.scan), ['scan', str(self.d / 'my videos'), '--only', '3885', '3886', '--focus', 'rc cars, horses',
                                                 '--every', '6', '--suggest', '0', '--jobs', '4', '--out', str(self.d / 'pages')])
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

    def test_watch(self):
        w = self.d / 'Drop'
        self.a.home.set(str(w))
        self.a.fill({'focus': 'rc cars', 'length': '30', 'moment': '5', 'clips': 'each', 'title': 'Trail | day: 1', 'music': 'driving', 'date': 'auto', 'place': 'Woodhill Forest', 'place on moments': 'on',
                     'look': 'black and white', 'transition': 'mix', 'effect': 'slow zoom', 'photos': 'all', 'photo time': '2', 'photo zoom': 'off', 'for': 'whatsapp, youtube'})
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
        want = {'focus': 'rc cars', 'length': 30, 'moment': 5, 'clips': 'each', 'title': 'Trail | day: 1', 'end': 'Thanks for watching', 'music': 'driving', 'date': 'auto', 'place': 'Woodhill Forest', 'place on moments': 'on',
                'look': 'black and white', 'transition': 'mix', 'effect': 'slow zoom', 'photos': 'all', 'photo time': 2, 'photo zoom': 'off', 'for': 'youtube whatsapp'}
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
