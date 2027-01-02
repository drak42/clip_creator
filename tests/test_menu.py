"""Run with: python3 tests/test_menu.py"""
import contextlib, io, os, re, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import clip, menu


class Menu(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()
        (self.d / 'my videos').mkdir()
        self.ran = []
        for name, new in (('MEMORY', self.d / 'work' / 'menu.json'), ('ready', lambda focus='': None), ('show', mock.Mock()),
                          ('run', lambda c: self.ran.append([str(x) for x in c[2:]]) or True)):
            p = mock.patch.object(menu, name, new)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(menu.webbrowser, 'open'), mock.patch.object(Path, 'home', lambda: self.d)):
            p.start()
            self.addCleanup(p.stop)

    def type(self, *answers):
        """Go through the menu typing these answers. Every one must be used."""
        left = [str(a) for a in answers] + ['q']

        def reply(_):
            if not left:
                raise AssertionError('it asked for more than expected')
            a = left.pop(0)
            if a == '^C':
                raise KeyboardInterrupt
            return a
        out = io.StringIO()
        with mock.patch('builtins.input', reply), contextlib.redirect_stdout(out):
            menu.main()
        self.assertEqual(left, [], out.getvalue())
        for args in self.ran:                       # clip.py must accept whatever the menu builds
            with mock.patch.object(clip, args[0]) as f, contextlib.redirect_stderr(io.StringIO()):
                clip.main(args)
                self.assertTrue(f.called)
        return out.getvalue()

    def test_scan(self):
        v = self.d / 'my videos'
        self.type(1, v, '', '', '', '')
        self.assertEqual(self.ran.pop(), ['scan', str(v), '--out', str(menu.HERE / 'work')])
        self.type(1, '', '3885, 3886', 'rc cars, horses', 'legs', 'y', 'x', 2, 40, 20, 0, 3, 'n', 'n', self.d / 'pages')      # x and 0 are asked again
        self.assertEqual(self.ran.pop(), ['scan', str(v), '--only', '3885', '3886', '--focus', 'rc cars, horses', '--avoid', 'legs', '--every', '2',
                                          '--suggest', '40', '--longest', '20', '--jobs', '3', '--photos', 'no', '--out', str(self.d / 'pages')])

    def test_make(self):
        (self.d / 'Downloads').mkdir()
        plan = self.d / 'Downloads' / 'plan (1).txt'
        plan.write_text('x')
        (self.d / 'Downloads' / 'shopping.txt').write_text('x')
        said = self.type(2, 1, 1, 'y', 'y')
        self.assertNotIn('shopping', said)
        base = ['make', str(plan), '--out', str(plan.parent)]
        self.assertEqual(self.ran, [base + ['--draft'], base])
        self.ran.clear()
        self.type(2, 2, 'nowhere.txt', plan, 2, '')
        self.assertEqual(self.ran, [base])

    def test_watch(self):
        w = self.d / 'Drop'
        answers = ['rc cars', 'legs', 30, 99, 5, 0, 1, 2, 2, 2, 'Trail | day: 1', 'sub', '', 2, 3, 'Woodhill', 2, 3, 20, 3, len(menu.CHANGES), 2, 2, 2, 3]
        said = self.type(3, w, *answers, 2, 'n', 'n')
        self.assertIn('from 1 to 30', said)
        self.assertEqual(self.ran.pop(), ['watch', str(w), '--once'])
        got = clip.read_request(w / 'clip.txt')
        want = {'focus': 'rc cars', 'avoid': 'legs', 'length': 30, 'moment': 5, 'longest moment': 0, 'clips': 'one', 'photos': 'all', 'photo time': 2, 'photo zoom': 'off', 'title': 'Trail | day: 1', 'subtitle': 'sub', 'end': 'Thanks for watching', 'date': 'auto', 'place': 'Woodhill', 'place on moments': 'on',
                'music': 'driving', 'sound': '20', 'look': 'film', 'transition': 'mix', 'effect': 'zoom', 'shape': 'upright', 'upright fit': 'whole', 'for': 'youtube whatsapp'}
        self.assertEqual({k: got[k] for k in want}, want)
        before = (w / 'clip.txt').read_text(encoding='utf-8')
        self.assertIn('# How long the clip should be', before)            # the notes are still there
        self.type(4, '', *[''] * 24)                                       # Enter all the way keeps everything
        self.assertEqual((w / 'clip.txt').read_text(encoding='utf-8'), before)
        self.type(3, '', 'n', 3, 'n', 'n', 3, '', 'n', 1, 3, '', 'n', 4, 3, '', 'n', 2, '')
        self.assertEqual(self.ran, [['watch', str(w), '--once', '--redo'], ['watch', str(w)], ['watch', str(w), '--once', '--check', '--page', str(menu.HERE / 'work')]])
        self.type(4, '', '-', '', '', '', '', 2, '-', '-', *[''] * 12)              # - clears; no title means no smaller line is asked for
        got = clip.read_request(w / 'clip.txt')
        self.assertEqual((got['focus'], got['title'], got['subtitle'], got['end']), ('', '', '', ''))

    def test_several_songs(self):
        out = io.StringIO()
        with mock.patch('builtins.input', side_effect=['gone.mp3', 'calm | driving']), contextlib.redirect_stdout(out):
            self.assertEqual(menu.songs(self.d, ''), 'calm | driving')
        self.assertIn('Music not found', out.getvalue())

    def test_going_back(self):
        said = self.type('9', 'hello', 1, '^C', 2, '^C')
        self.assertEqual(said.count('Back to the menu'), 2)
        self.assertEqual(self.ran, [])

    def test_paths(self):
        self.assertEqual(menu.tidy('"/a b/c"'), Path('/a b/c'))
        self.assertEqual(menu.tidy(" '/a b/c' "), Path('/a b/c'))
        if os.name != 'nt':
            self.assertEqual(menu.tidy(r'/a\ b/c\(1\).txt '), Path('/a b/c(1).txt'))

    def test_offers_every_choice(self):
        self.assertEqual([*menu.CHANGES], [*clip.CHANGES, 'mix'])
        self.assertEqual({*menu.EFFECTS}, clip.EFFECTS)
        source = Path(menu.__file__).read_text(encoding='utf-8')
        for cmd, elsewhere in (('scan', set()), ('make', {'--processor'}), ('watch', {'--focus', '--wait'})):    # only for putting things right; clip.txt holds the focus
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                clip.main([cmd, '--help'])
            for switch in set(re.findall(r'--[a-z]+', out.getvalue())) - {'--help'} - elsewhere:
                self.assertIn(f"'{switch}'", source)


if __name__ == '__main__':
    unittest.main()
