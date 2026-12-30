"""Run with: python3 tests/test_clip.py   (makes tiny test videos; needs FFmpeg and Pillow)"""
import json, re, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import clip


class Clip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory()
        cls.d = Path(cls.t.name)
        ff = clip.tool('ffmpeg')
        clip.run([ff, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=25:d=9', '-f', 'lavfi', '-i', 'sine=d=9',
                  '-c:v', 'libx264', '-preset', 'ultrafast', '-shortest', cls.d / 'with sound.mp4'])
        clip.run([ff, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=360x640:r=30:d=5', '-c:v', 'libx264',
                  '-preset', 'ultrafast', cls.d / 'tall.mp4'])
        cls.before = {p.name: p.read_bytes() for p in cls.d.glob('*.mp4')}

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def plan(self, text, name='p.txt'):
        (self.d / name).write_text(text, encoding='utf-8')
        return str(self.d / name)

    def test_times(self):
        self.assertEqual(clip.seconds('1:35'), 95)
        self.assertEqual(clip.seconds('1:02:03.5'), 3723.5)
        for s in (0, 5, 59.96, 95, 61.5):
            self.assertAlmostEqual(clip.seconds(clip.clock(s)), s, delta=.051)
        self.assertEqual(clip.clock(59.96), '1:00')

    def test_bad_plans(self):
        for text in ('', 'title: x', 'nope: 1\ntall.mp4 | 0 | 1', 'tall.mp4 | x | 1', 'tall.mp4 | 0', 'gone.mp4 | 0 | 1',
                     'sound: 300\ntall.mp4 | 0 | 1', 'for: vhs\ntall.mp4 | 0 | 1', 'tall.mp4 | 0 | 1 | nan'):
            with self.assertRaises(clip.Problem, msg=text):
                clip.read_plan(self.plan(text))
        with self.assertRaises(SystemExit):
            clip.main(['make', self.plan('tall.mp4 | 4 | 3')])

    def test_wording(self):
        s, c = clip.read_plan(self.plan('title: this | that\ntall.mp4 | 0 | 1 | | Up | over: 100%\ntall.mp4 | 0 | 1 | slow | Hi\ntall.mp4 | 0 | 1'))
        self.assertEqual(s['title'], 'this | that')
        self.assertEqual([(x['caption'], x['speed']) for x in c], [('Up | over: 100%', 1), ('Hi', .5), ('', 1)])
        d = self.d / 'words'
        d.mkdir()
        (d / 'wording.txt').write_text('[title]\nA\nB\n[caption]\nC\n', encoding='utf-8')
        (d / 'my-wording.txt').write_text('# mine\n[Title]\nMine é\nA\n', encoding='utf-8')
        self.assertEqual(clip.wording(d), {'title': ['Mine é', 'A', 'B'], 'subtitle': [], 'end': [], 'caption': ['C']})
        (d / 'my-wording.txt').write_text('no heading\n', encoding='utf-8')
        self.assertRaises(clip.Problem, clip.wording, d)
        self.assertTrue(all(clip.wording(Path(clip.__file__).parent).values()))

    def test_caption_shows_only_on_its_moment(self):
        from PIL import Image, ImageChops
        body = 'music: none\nlook: plain\ntall.mp4 | 0 | 1\ntall.mp4 | 1 | 2{}\ntall.mp4 | 3 | 1\n'
        for n, cap in (('without', ''), ('with', ' | | Hello')):
            clip.main(['make', self.plan(body.format(cap), n + '.txt'), '--out', str(self.d / 'cap'), '--draft'])
        shows = []
        for t in (.6, 2, 3.4):
            pics = []
            for n in ('without', 'with'):
                out = self.d / 'cap' / f'{n}{t}.png'
                clip.run([clip.tool('ffmpeg'), '-v', 'error', '-ss', t, '-i', self.d / 'cap' / f'{n}-draft.mp4', '-frames:v', '1', out])
                pics.append(Image.open(out).convert('L').crop((40, 30, 200, 90)))      # top left, where captions go
            shows.append(ImageChops.difference(*pics).getextrema()[1] > 100)
        self.assertEqual(shows, [False, True, False])

    def test_music(self):
        from array import array
        import wave
        d = self.d / 'songs'
        (d / 'album').mkdir(parents=True)
        # a "song" with one quiet second, then two loud ones
        with wave.open(str(d / 'album' / 'Mine é.wav'), 'wb') as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
            w.writeframes(array('h', [0] * 8000 + [9000 * (1 if i // 10 % 2 else -1) for i in range(16000)]).tobytes())
        (d / 'notes.txt').write_text('x')
        self.assertEqual([m['name'] for m in clip.songs([d, self.d / 'nowhere'])], ['Mine é'])

        def loud(name, at):
            raw = self.d / 'mus' / f'{name}.wav'
            clip.run([clip.tool('ffmpeg'), '-v', 'error', '-y', '-ss', at, '-t', '0.3', '-i', self.d / 'mus' / f'{name}-draft.mp4', '-ac', '1', raw])
            with wave.open(str(raw)) as w:
                return max(map(abs, array('h', w.readframes(w.getnframes())))) > 1000
        song = str(d / 'album' / 'Mine é.wav')
        for name, start in (('begin', '0'), ('later', '0:01')):
            clip.main(['make', self.plan(f'music: "{song}"\nmusic start: {start}\ntall.mp4 | 0 | 5\n', name + '.txt'), '--out', str(self.d / 'mus'), '--draft'])
        self.assertEqual([loud('begin', .4), loud('later', .4), loud('begin', 1.5)], [False, True, True])
        for bad in (f'music: {song}\nmusic start: 0:09', f'music: {song}\nmusic start: soon', 'music: gone.mp3', 'music: tall.mp4'):
            with self.assertRaises(clip.Problem, msg=bad):
                clip.read_plan(self.plan(bad + '\ntall.mp4 | 0 | 1'))
        self.assertEqual(clip.read_plan(self.plan('music: Calm\ntall.mp4 | 0 | 1'))[0]['music'], 'calm')
        made = set()
        for style in clip.TUNES:
            clip.tune(self.d / 't.wav', 5.5, style)
            made.add((self.d / 't.wav').read_bytes())
            self.assertEqual(wave.open(str(self.d / 't.wav')).getnframes(), 5.5 * 44100)
        self.assertEqual(len(made), len(clip.TUNES))

    def test_make(self):
        out = self.d / 'out'
        p = self.plan("title: It's 100%: a [test], \"yes\"\nsubtitle: one\nend: bye\nsound: 40\nfor: youtube whatsapp\n"
                      'with sound.mp4 | 0:01 | 2\ntall.mp4 | 0 | 2\nwith sound.mp4 | 3 | 2 | slow\ntall.mp4 | 0 | 1 | fast\n', 'full.txt')
        clip.main(['make', p, '--out', str(out)])
        for n in ('full-youtube.mp4', 'full-whatsapp.mp4'):
            i = clip.probe(out / n)
            self.assertAlmostEqual(i['seconds'], 7, delta=.15)
            self.assertTrue(i['audio'])
        clip.main(['make', p, '--out', str(out), '--draft'])
        clip.main(['make', p, '--out', str(out), '--draft'])
        self.assertTrue((out / 'full-draft-2.mp4').is_file())      # never overwrites

    def test_odd_names(self):
        d = self.d / 'odd' / "it's a día, 100% [x]"
        d.mkdir(parents=True)
        (d / 'été 日本.mp4').write_bytes(self.before['tall.mp4'])
        (d / 'my tune.wav').parent.mkdir(exist_ok=True)
        clip.tune(d / 'my tune.wav', 1)
        p = d / 'plan é.txt'
        p.write_text(f'folder: {d}\nmusic: {d / "my tune.wav"}\nété 日本.mp4 | 0 | 2\n', encoding='utf-8')
        clip.main(['make', str(p), '--draft'])
        self.assertAlmostEqual(clip.probe(d / 'plan é-draft.mp4')['seconds'], 2, delta=.15)
        clip.main(['scan', str(d), '--out', str(d / 'w'), '--every', '1', '--only', 'été'])
        self.assertEqual(len(list((d / 'w' / 'frames').glob('*.jpg'))), 5)

    def test_pictures_match_their_times(self):
        # Brightness rises steadily, so each picture shows when it was taken.
        from PIL import Image, ImageStat
        for name, gap, quick in (('few', 250, False), ('many', 12, True)):
            v = self.d / 'ramp' / f'{name}.mp4'
            v.parent.mkdir(exist_ok=True)
            clip.run([clip.tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=black:s=160x90:r=25:d=10,format=gray,geq=lum=20+20*T,format=yuv420p',
                      '-c:v', 'libx264', '-g', gap, '-sc_threshold', '0', v])
            self.assertEqual(clip.close_keyframes(v), quick)
            light = []
            for t in (2, 4, 6, 8):
                out = v.with_name(f'{name}{t}.jpg')
                self.assertTrue(clip.grab((v, t, out, quick)))
                light.append(ImageStat.Stat(Image.open(out).convert('L')).mean[0])
            for x, y in zip(light, light[1:]):
                self.assertAlmostEqual(y - x, 46, delta=16)     # two seconds apart

    def test_silent(self):
        clip.main(['make', self.plan('music: none\ntall.mp4 | 0 | 1', 'quiet.txt'), '--out', str(self.d / 'out2'), '--draft'])
        self.assertFalse(clip.probe(self.d / 'out2' / 'quiet-draft.mp4')['audio'])

    def test_scan(self):
        w = self.d / 'work'
        clip.main(['scan', str(self.d), '--out', str(w), '--every', '1', '--only', 'tall.mp4', 'with sound.mp4'])
        page = (w / 'pick.html').read_text(encoding='utf-8')
        data = json.loads(re.search(r'const D=(.*?),\$=', page).group(1))
        self.assertEqual({v['file']: len(v['shots']) for v in data['videos']}, {'tall.mp4': 5, 'with sound.mp4': 9})
        self.assertTrue(all((w / s['img']).is_file() for v in data['videos'] for s in v['shots']))

    def test_zz_originals_untouched(self):
        for n, b in self.before.items():
            self.assertEqual((self.d / n).read_bytes(), b)


if __name__ == '__main__':
    unittest.main()
