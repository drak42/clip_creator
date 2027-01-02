"""Run with: python3 tests/test_clip.py   (makes tiny test videos; needs FFmpeg and Pillow)"""
import argparse, contextlib, io, json, os, re, shutil, struct, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import clip, focus, filmed, photos, remember


class Clip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory()
        cls.d = Path(cls.t.name)
        remember.HOME = cls.d / 'remembered'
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
                     'sound: 300\ntall.mp4 | 0 | 1', 'for: vhs\ntall.mp4 | 0 | 1', 'tall.mp4 | 0 | 1 | nan',
                     'look: odd\ntall.mp4 | 0 | 1', 'transition: odd\ntall.mp4 | 0 | 1', 'effect: replay\ntall.mp4 | 0 | 1', 'tall.mp4 | 0 | 1 | wobble'):
            with self.assertRaises(clip.Problem, msg=text):
                clip.read_plan(self.plan(text))
        with self.assertRaisesRegex(SystemExit, 'What to do: '):
            clip.main(['make', self.plan('gone.mp4 | 0 | 1')])

    def test_puts_small_things_right(self):
        at = lambda text, seconds, everywhere='none': (lambda notes, c: ([(x['start'], x['length']) for x in clip.finish(c, everywhere, {c[0]['path']: {'seconds': seconds}}, notes=notes)], notes))([], clip.read_plan(self.plan(text))[1])
        got, notes = at('tall.mp4 | 11.8 | 4', 15.75)                   # a real one: a twentieth of a second too long stopped a whole build
        self.assertAlmostEqual(got[0][0], 11.75)
        self.assertEqual((got[0][1], notes), (4, []))
        got, notes = at('tall.mp4 | 4 | 3', 5)
        self.assertEqual(got, [(2, 3)])
        self.assertIn('starts at 0:02 instead', notes[0])
        got, notes = at('tall.mp4 | 1 | 9', 5)
        self.assertEqual(got, [(0, 5)])
        self.assertIn('lasts 5 seconds instead of 9', notes[0])
        self.assertEqual(at('tall.mp4 | 0 | 4 | fast', 5)[0], [(0, 2.5)])
        got, notes = at('tall.mp4 | 0 | 2', .3)
        self.assertEqual(got, [])
        self.assertIn('left out', notes[0])

        (self.d / 'half copied.mp4').write_bytes(b'not all here')
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            made = clip.make(argparse.Namespace(plan=self.plan('music: none\ngone.mp4 | 0 | 1\ngone.mp4 | 2 | 1\nhalf copied.mp4 | 0 | 1\ntall.mp4 | 4 | 2', 'mend.txt'), out=str(self.d / 'mend'), draft=True))[0]
        self.assertAlmostEqual(clip.probe(made)['seconds'], 2, delta=.1)
        fixed = [x for x in said.getvalue().splitlines() if x.startswith('Fixed: ')]
        self.assertEqual(len(fixed), 3, fixed)
        self.assertIn('gone.mp4 was not found, so its 2 moments were left out', fixed[0])
        self.assertIn('half copied.mp4 could not be opened', fixed[1])

    def test_says_what_to_do(self):
        bad = lambda text: self.assertRaisesRegex(SystemExit, 'What to do: ', clip.main, ['make', self.plan('music: none\n' + text), '--draft'])
        for text in ('half.mp4 | 0 | 1', 'folder: nowhere\na.mp4 | 0 | 1', 'nope: 1\ntall.mp4 | 0 | 1', 'title: x'):
            (self.d / 'half.mp4').write_bytes(b'not all here')
            bad(text)
        for said, want in (('av_interleaved_write_frame(): No space left on device', 'disk is full'), ('moov atom not found', 'Copy it from the camera again'), ('who knows', 'report it')):
            self.assertIn(want, clip.way_out(said))
        self.assertRaisesRegex(SystemExit, 'What to do: ', clip.main, ['scan', str(self.d / 'nowhere')])
        e = str(clip.Problem('a', 'b', 'c'))
        self.assertEqual(e, 'a\nWhat to do: b\nDetails: c')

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
        self.assertEqual(clip.read_plan(self.plan('music: Calm\ntall.mp4 | 0 | 1'))[0]['music'], ['calm'])
        made = set()
        for style in clip.TUNES:
            clip.tune(self.d / 't.wav', 5.5, style)
            made.add((self.d / 't.wav').read_bytes())
            self.assertEqual(wave.open(str(self.d / 't.wav')).getnframes(), 5.5 * 44100)
        self.assertEqual(len(made), len(clip.TUNES))

    def picture(self, video, at):
        from PIL import Image
        out = self.d / 'still.png'
        clip.run([clip.tool('ffmpeg'), '-v', 'error', '-y', '-ss', f'{at:.2f}', '-i', video, '-frames:v', '1', out])
        with Image.open(out) as im:
            return im.convert('RGB')

    def colours(self):
        """A video that is red for 3 seconds, then blue for 3."""
        v = self.d / 'colours.mp4'
        if not v.is_file():
            clip.run([clip.tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=red:s=320x180:r=25:d=3', '-f', 'lavfi', '-i',
                      'color=blue:s=320x180:r=25:d=3', '-filter_complex', '[0][1]concat', '-c:v', 'libx264', '-g', '10', v])
        return v

    def test_transitions(self):
        self.colours()
        moments = 'colours.mp4 | 0 | 2\ncolours.mp4 | 3.2 | 2\ncolours.mp4 | 0 | 2\n'
        for t in ('cut', *list(clip.CHANGES)[1:], 'mix'):
            out = self.d / 'tr'
            clip.main(['make', self.plan(f'music: none\nlook: plain\nsound: 50\ntransition: {t}\n' + moments, f'{t}.txt'), '--out', str(out), '--draft'])
            v = out / f'{t}-draft.mp4'
            self.assertAlmostEqual(clip.probe(v)['seconds'], 6, delta=.1, msg=t)      # transitions don't change the length
            r, _, b = self.picture(v, 1.8).getpixel((480, 270))
            self.assertTrue(r > 180 and b < 60, (t, r, b))
            r, _, b = self.picture(v, 3.2).getpixel((480, 270))
            self.assertTrue(b > 180 and r < 60, (t, r, b))
        r, g, b = self.picture(self.d / 'tr' / 'fade-draft.mp4', 2.24).getpixel((480, 270))
        self.assertTrue(40 < r < 215 and 40 < b < 215, (r, g, b))                       # half way between the two

    def draft(self, name, text, **more):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            made = clip.make(argparse.Namespace(plan=self.plan('music: none\nlook: plain\n' + text, f'{name}.txt'), out=str(self.d / name), draft=True, **more))[0]
        return made, said.getvalue()

    def test_a_transition_of_its_own(self):
        self.colours()
        red, blue = 'colours.mp4 | 0 | 2\n', 'colours.mp4 | 3.2 | 2\n'
        v, _ = self.draft('own', red + 'then: fade\n' + blue + 'then: cut\n' + red + blue)      # the last change is the usual one, a cut
        self.assertAlmostEqual(clip.probe(v)['seconds'], 8, delta=.1)
        at = lambda t: self.picture(v, t).getpixel((480, 270))
        half = at(2.24)
        self.assertTrue(40 < half[0] < 215 and 40 < half[2] < 215, half)
        for t, want in ((1.8, 0), (3, 2), (3.9, 2), (4.08, 0), (5.9, 0), (6.08, 2), (7, 2)):
            self.assertGreater(at(t)[want], 180, (t, at(t)))
            self.assertLess(at(t)[2 - want], 60, (t, at(t)))
        long = ''.join((red if i % 2 else blue) + ('then: wipe up\n' if i % 3 else '') for i in range(11))     # more than one piece
        self.assertAlmostEqual(clip.probe(self.draft('pieces', long)[0])['seconds'], 22, delta=.1)
        s, c = clip.read_plan(self.plan(red.strip() + ' | replay\nthen: fade\n' + blue))
        self.assertEqual([x.get('then') for x in clip.finish(c, 'none', {c[0]['path']: {'seconds': 6}})], ['', 'fade', None])
        with mock.patch.object(clip, 'changes', lambda: {'fade', 'slideleft'}):
            self.assertIn('slide is used instead', self.draft('older', red + 'then: cover\n' + blue)[1])
        for bad in ('then: fade\n' + red, red + 'then: wobble\n' + blue):
            self.assertRaisesRegex(clip.Problem, 'What to do', clip.read_plan, self.plan(bad))

    def test_picture_in_picture(self):
        ff = [clip.tool('ffmpeg'), '-v', 'error', '-y', '-f', 'lavfi', '-i']
        for name, size, long in (('red', '640x360', 6), ('blue', '640x360', 6), ('tallblue', '360x640', 6), ('short', '640x360', 2)):
            clip.run([*ff, f'color={"red" if name == "red" else "blue"}:s={size}:r=25:d={long}', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', self.d / f'{name}.mp4'])
        is_red, is_blue = (lambda p: p[0] > 180 and p[2] < 70), (lambda p: p[2] > 180 and p[0] < 70)
        spots = {'top left': (150, 90), 'top right': (810, 90), 'bottom left': (150, 440), 'bottom right': (810, 440)}
        for corner, spot in spots.items():
            v, _ = self.draft('pip', f'red.mp4 | 0 | 4\ninset: blue.mp4 | 1 | {corner} small\n')
            now = self.picture(v, 2)
            for c, xy in spots.items():
                self.assertTrue((is_blue if c == corner else is_red)(now.getpixel(xy)), (corner, c, now.getpixel(xy)))
            self.assertTrue(is_red(self.picture(v, .04).getpixel(spot)) and is_red(self.picture(v, 3.92).getpixel(spot)) or max(self.picture(v, .04).getpixel(spot)) < 90)
        middle, corner = (480, 200), spots['bottom right']
        v, _ = self.draft('grow', 'red.mp4 | 0 | 4\ninset: blue.mp4 | 0 | grow\nred.mp4 | 0 | 2\n')
        self.assertTrue(is_red(self.picture(v, 1.5).getpixel(middle)) and is_blue(self.picture(v, 1.5).getpixel(corner)))
        self.assertTrue(all(is_blue(self.picture(v, 3.5).getpixel(p)) for p in (middle, corner, (3, 3), (956, 536))))
        self.assertTrue(is_red(self.picture(v, 5).getpixel(corner)))             # only on its own moment
        v, _ = self.draft('swap', 'red.mp4 | 0 | 4\ninset: blue.mp4 | 0 | swap\n')
        self.assertTrue(is_blue(self.picture(v, 3.1).getpixel(middle)) and not is_blue(self.picture(v, 3.1).getpixel(corner)))
        # with everything else at once, over several pieces
        many = ''.join(f'red.mp4 | 0 | 2 | {fx}\ninset: tallblue.mp4 | 0 | {way}\nthen: {t}\n' for fx, way, t in
                       (('slow steady', 'swap', 'fade'), ('fast', 'grow top left', 'cut'), ('replay', 'fade large', 'zoom'), ('zoom', 'small', 'mix'), ('', 'swap', 'doors'))) + 'blue.mp4 | 0 | 2\n'
        for shape in ('wide', 'upright'):
            v, said = self.draft('many', f'shape: {shape}\nsound: 50\ntitle: Two cameras\n' + many)
            self.assertAlmostEqual(clip.probe(v)['seconds'], 16, delta=.15)
            self.assertNotIn('Fixed', said)
        for line, words in (('short.mp4 | 1 | grow', 'fades out instead'), ('short.mp4 | 1.8 | fade', 'left off'), ('nowhere.mp4 | 0 | fade', 'left off')):
            v, said = self.draft('odd', f'red.mp4 | 0 | 4\ninset: {line}\n')
            self.assertIn(words, said, line)
            self.assertAlmostEqual(clip.probe(v)['seconds'], 4, delta=.1)
        for bad in ('inset: blue.mp4 | 0 | fade\nred.mp4 | 0 | 2', 'red.mp4 | 0 | 2\ninset: blue.mp4', 'red.mp4 | 0 | 2\ninset: blue.mp4 | 0 | sideways', 'red.mp4 | 0 | 2\ninset: blue.mp4 | 0 | fade grow'):
            self.assertRaisesRegex(clip.Problem, 'What to do', clip.read_plan, self.plan(bad))
        self.assertEqual(clip.in_pieces([4] * 6, videos=[2] * 6), [(0, 4), (4, 6)])

    def test_looks_and_effects(self):
        for look in clip.LOOKS:
            clip.main(['make', self.plan(f'music: none\nlook: {look.upper()}\nwith sound.mp4 | 2 | 1', 'look.txt'), '--out', str(self.d / 'lk' / look.replace(' ', '')), '--draft'])
        shots = {k: self.picture(self.d / 'lk' / k.replace(' ', '') / 'look-draft.mp4', .6) for k in clip.LOOKS}
        self.assertEqual(len({p.tobytes() for p in shots.values()}), len(clip.LOOKS))
        self.assertLess(max(max(p) - min(p) for p in shots['black and white'].resize((40, 22)).getdata()), 12)

        s, c = clip.read_plan(self.plan('effect: zoom\nwith sound.mp4 | 1 | 2\nwith sound.mp4 | 1 | 2 | replay | Wow\n'
                                        'with sound.mp4 | 0 | 2 | slow zoom\nwith sound.mp4 | 0 | 2 | none'))
        info = {x['path']: {'seconds': 9} for x in c}
        done = clip.finish(c, s['effect'], info)
        self.assertEqual([(x['length'], x['speed'], x['zoom'], x['caption']) for x in done],
                         [(2, 1, True, ''), (2, 1, False, 'Wow'), (4, .5, False, 'Replay'), (2, .5, True, ''), (2, 1, False, '')])
        late = clip.read_plan(self.plan('with sound.mp4 | 6 | 3\ntall.mp4 | 0 | 5'))[1]
        info = {late[0]['path']: {'seconds': 9}, late[1]['path']: {'seconds': 5}}
        self.assertEqual([(x['start'], x['speed']) for x in clip.finish(late, 'fast', info)], [(3, 2), (0, 1)])

        clip.main(['make', self.plan('music: none\nlook: plain\ntransition: mix\ntall.mp4 | 0 | 2 | zoom\ntall.mp4 | 1 | 1 | replay', 'fx.txt'), '--out', str(self.d / 'fx'), '--draft'])
        v = self.d / 'fx' / 'fx-draft.mp4'
        self.assertAlmostEqual(clip.probe(v)['seconds'], 5, delta=.1)
        # tall.mp4 has a darker, blurred copy each side; zooming in makes that narrower
        bar = lambda im: next(x for x in range(480) if max(im.getpixel((x, 270))) > 160)
        self.assertGreater(bar(self.picture(v, .6)), bar(self.picture(v, 1.9)) + 5)

    def shaky(self):
        """A detailed picture, filmed by a shaking camera."""
        out = self.d / 'shaky.mp4'
        if not out.is_file():
            ff = [clip.tool('ffmpeg'), '-v', 'error', '-y']
            clip.run([*ff, '-f', 'lavfi', '-i', 'mandelbrot=s=900x560:start_scale=0.3', '-frames:v', '1', self.d / 'still.png'])
            clip.run([*ff, '-loop', '1', '-framerate', '25', '-t', '3', '-i', self.d / 'still.png', '-vf',
                      "crop=640:360:x='130+14*sin(n*1.1)+6*sin(n*2.3)':y='100+10*sin(n*1.7)+5*cos(n*0.9)',format=yuv420p", '-c:v', 'libx264', '-crf', '16', out])
        return out

    def shake(self, video):
        """How much the middle of the picture changes from one frame to the next."""
        from PIL import ImageChops, ImageStat
        frames = [self.picture(video, .8 + n / 25).convert('L').resize((480, 270)).crop((60, 40, 420, 230)) for n in range(8)]
        return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean[0] for a, b in zip(frames, frames[1:]))

    def test_steady(self):
        self.shaky()
        out = self.d / "steady it's"                    # a name FFmpeg's filters would trip over
        make = lambda name, line, **more: clip.make(argparse.Namespace(plan=self.plan(f'music: none\nlook: plain\n{more.pop("top", "")}{line}', f'{name}.txt'), out=str(out), draft=True))[0]
        before = self.shake(make('asis', 'shaky.mp4 | 0 | 2.5'))
        for way in {clip.steadier(), 'deshake'}:
            with mock.patch.object(clip, 'steadier', lambda: way):
                self.assertLess(self.shake(make('held', 'shaky.mp4 | 0 | 2.5 | steady')), before * .6, way)
        both = make('mixed', 'shaky.mp4 | 0 | 1 | slow left steady\ntall.mp4 | 0 | 1 | steady\nshaky.mp4 | 0 | 1 | replay steady', top='shape: upright\ntransition: fade\n')
        self.assertAlmostEqual(clip.probe(both)['seconds'], 5, delta=.1)
        s, c = clip.read_plan(self.plan('effect: slow\nshaky.mp4 | 0 | 1 | steady\nshaky.mp4 | 0 | 1'))
        self.assertEqual([(x['steady'], x['speed']) for x in clip.finish(c, s['effect'], {c[0]['path']: {'seconds': 3}})], [(True, .5), (False, .5)])
        self.assertFalse(clip.finish([{**c[0], 'file': 'a.jpg'}], 'none', {c[0]['path']: {'photo': True}})[0]['steady'])

    def test_graphics_card(self):
        plan = self.plan('music: none\nfor: youtube whatsapp\nwith sound.mp4 | 0 | 2', 'card.txt')
        real, used = clip.run_telling, []

        def noted(cmd, *rest):
            used.append('h264_nvenc' in cmd)
            return real(cmd, *rest)
        with mock.patch.object(clip, 'run_telling', noted):
            for switches in ([], ['--processor']):
                clip.main(['make', plan, '--out', str(self.d / 'card'), *switches])
            self.assertEqual(used, [clip.graphics(), False])
            used.clear()

            def broken(cmd, *rest):                     # a card that gives up: the processor does it all again
                if 'cuda' in cmd:
                    raise clip.Problem('no room left')
                return noted(cmd, *rest)
            said = io.StringIO()
            with mock.patch.object(clip, 'run_telling', broken), mock.patch.object(clip, 'graphics', lambda: True), contextlib.redirect_stdout(said):
                clip.main(['make', plan, '--out', str(self.d / 'card')])
            self.assertEqual(used, [False])
            self.assertIn('processor is building it instead', said.getvalue())
        self.assertEqual(len(list((self.d / 'card').glob('*.mp4'))), 6)
        for p in (self.d / 'card').glob('*.mp4'):
            self.assertAlmostEqual(clip.probe(p)['seconds'], 2, delta=.1)

    def test_preview(self):
        out = self.d / 'preview.mp4'
        clip.preview(self.d / 'with sound.mp4', 2, 3, out)
        got = clip.probe(out)
        self.assertAlmostEqual(got['seconds'], 3, delta=.15)
        self.assertTrue(got['audio'])
        with mock.patch.object(clip, 'graphics', lambda: False):
            clip.preview(self.d / 'tall.mp4', 0, 1, out)
        self.assertFalse(clip.probe(out)['audio'])
        (self.d / 'broken.mp4').write_text('not a video')
        with self.assertRaises(clip.Problem):
            clip.preview(self.d / 'broken.mp4', 0, 1, self.d / 'never.mp4')
        self.assertEqual(list(self.d.glob('*.part.mp4')), [])

    def test_coffee(self):
        home = Path(clip.__file__).parent
        for name in ('pick.html', 'README.md', 'docs/app.md'):
            self.assertIn(clip.COFFEE, (home / name).read_text(encoding='utf-8'), name)

    @unittest.skipUnless(os.name == 'nt', 'only Windows keeps permissions with a moved file')
    def test_permissions(self):
        import subprocess
        d = self.d / 'mine'
        d.mkdir()
        (d / 'made here.mp4').write_text('x')
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'a.mp4').write_text('x')
            clip.hand_over(Path(t) / 'a.mp4', d / 'moved.mp4')
            (Path(t) / 'b.mp4').write_text('x')
            real = subprocess.run
            with mock.patch.object(clip.subprocess, 'run', lambda cmd, **k: mock.Mock(returncode=1) if cmd[0] == 'icacls' else real(cmd, **k)):
                clip.hand_over(Path(t) / 'b.mp4', d / 'copied.mp4')       # when Windows won't change them
        who = lambda n: sorted(x.split()[-1] for x in subprocess.run(['icacls', str(d / n)], capture_output=True, text=True).stdout.replace(str(d / n), '').splitlines() if ':(' in x)
        self.assertTrue(who('made here.mp4'))
        for n in ('moved.mp4', 'copied.mp4'):
            self.assertEqual(who(n), who('made here.mp4'), n)
        self.assertEqual(len(list(d.iterdir())), 3)

    def test_guide_covers_everything(self):
        guide = (Path(clip.__file__).parent / 'docs' / 'user-guide.md').read_text(encoding='utf-8')
        for cmd in ('scan', 'make', 'watch'):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                clip.main([cmd, '--help'])
            part = guide.split(f'## {cmd}: ')[1].split('\n## ')[0]
            real = set(re.findall(r'--[a-z]+', out.getvalue())) - {'--help'}
            self.assertEqual(real, set(re.findall(r'^\| `(--[a-z]+)', part, re.M)), cmd)
        part = guide.split('## All the settings')[1].split('\n## ')[0]
        self.assertEqual({*clip.DEFAULTS, *clip.WATCH}, set(re.findall(r'^\| `([a-z ]+)`', part, re.M)))
        for word in (*clip.LOOKS, *clip.CHANGES, 'mix', *clip.EFFECTS, *clip.TUNES):
            self.assertIn(f'`{word}`', part)
        heads = {re.sub(r'[^a-z0-9 -]', '', h.lower()).replace(' ', '-') for h in re.findall(r'^#+ (.+)$', guide, re.M)}
        self.assertEqual(set(re.findall(r'\]\(#([^)]+)\)', guide)) - heads, set())      # no broken links

    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            clip.main(['--version'])
        self.assertEqual(out.getvalue().strip(), f'clip_creator {clip.VERSION}')
        changes = (Path(clip.__file__).parent / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^## ([0-9.]+) ', changes, re.M)[0], clip.VERSION)          # the newest is first

    def test_order_filmed(self):
        from datetime import datetime
        at = datetime(2026, 12, 31, 9, 30)
        for name, want in (('GOPR4080.MP4', at), ('20261231_093000.mp4', datetime(2026, 12, 31, 9, 30)), ('VID_20261230_101112.mp4', datetime(2026, 12, 30, 10, 11, 12)),
                           ('99999999_999999.mp4', at)):
            self.assertEqual(filmed.named(name, at), want)
        self.assertEqual(filmed.named('WhatsApp Video 2026-12-31 at 12.36.45.mp4'), datetime(2026, 12, 31, 12, 36, 45))
        self.assertEqual(filmed.named('WhatsApp Video 2026-12-31 at 1.36.45 PM.mp4'), datetime(2026, 12, 31, 13, 36, 45))
        self.assertEqual(filmed.named('VID-20261231-WA0003.mp4').day, 31)
        self.assertIsNone(filmed.named('holiday.mp4'))
        d = self.d / 'order'
        d.mkdir()
        for name, when in (('GOPR4081.MP4', '10:07:11'), ('GP014080.MP4', '09:43:24'), ('GOPR4080.MP4', '09:31:24'), ('a.mp4', '')):
            clip.run([clip.tool('ffmpeg'), '-v', 'error', '-y', '-i', self.d / 'tall.mp4', '-c', 'copy', '-metadata', f'comment={name}',
                      *(['-metadata', f'creation_time=2026-12-31T{when}Z'] if when else []), d / name])
        want = ['GOPR4080.MP4', 'GP014080.MP4', 'GOPR4081.MP4', 'a.mp4']
        self.assertEqual([p.name for p in clip.in_order(sorted(d.glob('*')))], want)
        clip.main(['scan', str(d), '--out', str(self.d / 'order page')])
        data = json.loads(re.search(r'const D=(.*?),\$=', (self.d / 'order page' / 'pick.html').read_text(encoding='utf-8')).group(1))
        self.assertEqual([v['file'] for v in data['videos']], want)
        rows = [(d / n, 5, [{'t': 2, 'score': s, 'match': 1}]) for n, s in zip(reversed(want), (.9, .8, .7, .6))]
        got = clip.mix_in(rows, [], {'length': 16, 'moment': 4, 'photo time': 3, 'focus': '', 'photos': 'some'})
        self.assertEqual([g[0].name for g in got], want)

    def test_running_order(self):
        names = ['GP013885.MP4', 'b.mp4', 'GOPR3885.MP4', 'GX020007.MP4', 'GP103885.MP4', 'a.mp4', 'GX010007.MP4']
        self.assertEqual([p.name for p in sorted(map(Path, names), key=clip.running_order)],
                         ['GX010007.MP4', 'GX020007.MP4', 'GOPR3885.MP4', 'GP013885.MP4', 'GP103885.MP4', 'a.mp4', 'b.mp4'])

    def test_choose(self):
        shot = lambda t, s, m=1: {'t': t, 'score': s, 'match': m}
        a = (Path('a'), 60, [shot(t, .9 if 20 < t < 30 else .1, .9 if 20 < t < 30 else .1) for t in range(1, 60, 2)])
        b = (Path('b'), 2.5, [shot(1.2, .8, .8)])
        got = clip.choose([a, b], 16, 4, True)
        self.assertTrue(got and all(g[0] != Path('a') or 17 < g[1] < 30 for g in got))
        self.assertIn((Path('b'), 0, 2.5), [g[:3] for g in got])
        plain = clip.choose([a], 40, 4)
        self.assertEqual(len(plain), 10)
        self.assertTrue(all(y[1] - x[1] >= 4 for x, y in zip(plain, plain[1:])))
        self.assertTrue(all(0 <= g[1] <= 56 for g in plain))
        self.assertEqual(clip.choose([(Path('c'), 9, [shot(3, .2, .1)])], 8, 4, True), [])

        # Equal scores are shared between the videos, not all taken from the first.
        rows = [(Path(n), 60, [shot(t, 1) for t in range(3, 60, 6)]) for n in 'abcd']
        self.assertEqual({g[0].name for g in clip.choose(rows, 16, 4)}, set('abcd'))

    def picture_file(self, path, size, colour='#c02020', **more):
        from PIL import Image, ImageDraw
        im = Image.new('RGB', size, colour)
        d = ImageDraw.Draw(im)
        for x in range(0, size[0], 40):                         # some detail, so it isn't passed over as blurred
            d.line((x, 0, x, size[1]), 'white', 6)
        d.rectangle((size[0] // 4, size[1] // 4, size[0] * 3 // 4, size[1] * 3 // 4), colour)
        im.save(path, **more)
        return path

    def test_photo_frames(self):
        from PIL import Image, ImageChops
        d = self.d / 'frames'
        d.mkdir()
        exif = Image.Exif()
        exif[274] = 6                                           # a phone held upright saves it on its side
        side = self.picture_file(d / 'side.jpg', (2000, 1000), quality=95, exif=exif)
        self.assertEqual(photos.load(side, (4000, 4000)).size, (1000, 2000))
        photos.frame(side, d / 'side.png', (960, 540), False)
        im = Image.open(d / 'side.png').convert('RGB')
        self.assertEqual(im.size, (960, 540))
        r, g, b = im.getpixel((480, 270))
        self.assertTrue(r > 170 and g < 60 and b < 60, (r, g, b))
        self.assertLess(im.getpixel((60, 270))[0], 150)         # the blurred, darker copy at the sides
        self.assertGreater(sum(im.getpixel((60, 270))), 20)     # and not black
        self.picture_file(d / 'wide.png', (1600, 900))
        photos.frame(d / 'wide.png', d / 'w.png', (960, 540), True)
        self.assertGreater(Image.open(d / 'w.png').getpixel((400, 270))[0], 170)
        see = Image.new('RGBA', (900, 900), (0, 0, 0, 0))
        see.save(d / 'see through.png')
        self.assertEqual(photos.load(d / 'see through.png', (900, 900)).getpixel((5, 5)), (20, 24, 29))
        (d / 'half.jpg').write_bytes(side.read_bytes()[:3000])
        (d / 'not.jpg').write_bytes(b'not a photo')
        (d / 'other.jpg').write_bytes(b'%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 9 9\n')     # only real photo kinds are opened
        for n in ('half.jpg', 'not.jpg', 'other.jpg'):
            self.assertRaises(clip.Problem, clip.probe, d / n)
        if photos.heic():
            self.picture_file(d / 'phone.heic', (1200, 900))
            self.assertEqual(photos.load(d / 'phone.heic', (1200, 900)).size, (1200, 900))
        with mock.patch.object(photos, 'heic', lambda: False):
            self.assertRaisesRegex(clip.Problem, 'HEIC', clip.probe, d / 'phone.heic')

    def test_photos_in_a_clip(self):
        d = self.d / 'mixed'
        d.mkdir()
        shutil.copy(self.d / 'with sound.mp4', d / 'v.mp4')
        self.picture_file(d / 'p.png', (600, 900))
        before = (d / 'p.png').read_bytes()
        for zoom in ('on', 'off'):
            (d / f'{zoom}.txt').write_text(f'music: none\nsound: 50\nlook: plain\ntransition: fade\neffect: slow\nphoto zoom: {zoom}\n'
                                           'p.png | 0:00 | 3 | | Hi\nv.mp4 | 0:01 | 2\np.png | 0 | 1.5 | none\n', encoding='utf-8')
            made = clip.make(argparse.Namespace(plan=str(d / f'{zoom}.txt'), out=None, draft=True))[0]
            self.assertAlmostEqual(clip.probe(made)['seconds'], 6.5, delta=.1)
            self.assertTrue(clip.probe(made)['audio'])
            a, b = self.picture(made, .8), self.picture(made, 2.6)
            r, g, _ = b.getpixel((480, 270))
            self.assertTrue(abs(r - 0xc0) < 14 and abs(g - 0x20) < 14, (r, g))      # the colours are right
            edge = lambda im: next(x for x in range(480) if im.getpixel((x, 270))[0] > 215)       # where the photo starts
            (self.assertGreater if zoom == 'on' else self.assertAlmostEqual)(edge(a), edge(b), **({} if zoom == 'on' else {'delta': 1}))
        self.assertEqual((d / 'p.png').read_bytes(), before)
        for bad in ('slow', 'replay', '1.5 zoom'):
            (d / 'bad.txt').write_text(f'p.png | 0 | 2 | {bad}', encoding='utf-8')
            said = io.StringIO()
            with contextlib.redirect_stdout(said):          # it is built without the effect, and says so
                clip.make(argparse.Namespace(plan=str(d / 'bad.txt'), out=None, draft=True))
            self.assertIn('Fixed: p.png is a photo', said.getvalue())
        self.assertRaisesRegex(clip.Problem, 'Photo not found', clip.read_plan, self.plan('gone.jpg | 0 | 1'))
        self.assertRaises(clip.Problem, clip.read_plan, self.plan('photo zoom: maybe\ntall.mp4 | 0 | 1'))

    def test_upright_videos(self):
        d = self.d / 'upright'
        d.mkdir()
        ff = [clip.tool('ffmpeg'), '-v', 'error']
        for name, size in (('tall', '360x640'), ('side', '640x360')):
            clip.run([*ff, '-f', 'lavfi', '-i', f'color=0xC02020:s={size}:r=25:d=2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', d / f'{name}.mp4'])
        clip.run([*ff, '-display_rotation', '90', '-i', d / 'side.mp4', '-c', 'copy', d / 'turned.mp4'])       # as phones save them
        self.assertEqual([clip.probe(d / f'{n}.mp4')['wide'] for n in ('tall', 'side', 'turned')], [False, True, False])
        for n in ('tall', 'turned'):
            made = clip.make(argparse.Namespace(plan=self.plan(f'folder: upright\nmusic: none\nlook: plain\n{n}.mp4 | 0 | 2', f'{n}up.txt'), out=str(d), draft=True))[0]
            im = self.picture(made, 1)
            middle, side = im.getpixel((480, 270)), im.getpixel((60, 270))
            self.assertTrue(abs(middle[0] - 0xc0) < 14 and middle[1] < 50, (n, middle))
            self.assertTrue(abs(side[0] - 0x60) < 20 and side[1] < 40, (n, side))         # half as bright, not black

    def test_photo_details(self):
        from datetime import date
        from PIL import Image
        exif = Image.Exif()
        exif.get_ifd(0x8769)[0x9003] = '2026:12:31 00:30:00'
        exif.get_ifd(0x8825).update({1: 'S', 2: (38.0, 15.0, 36.0), 3: 'E', 4: (175.0, 6.0, 0.0)})
        p = self.picture_file(self.d / 'when.jpg', (800, 600), exif=exif)
        self.assertEqual({**clip.when_where(p), 'time': 0}, {'date': date(2026, 12, 31), 'place': ('Te Kuiti', 'New Zealand'), 'time': 0})
        none = {'date': None, 'place': None, 'time': None}
        self.assertEqual(clip.when_where(self.picture_file(self.d / 'bare.jpg', (800, 600))), none)
        for taken, gps in (('0000:00:00 00:00:00', {}), (None, {1: 'S', 2: 'x', 3: 'E', 4: ()}), ('2990:01:01 00:00:00', {2: (0, 0, 0), 4: (0, 0, 0)})):
            self.assertEqual(filmed.photo(taken, gps), none)

    def test_mix_in(self):
        shot = lambda t, s, m=1: {'t': t, 'score': s, 'match': m}
        films = [(Path(n), 60, [shot(t, .8) for t in range(3, 60, 3)]) for n in 'ab']
        stills = [(Path(f'{n}.jpg'), 0, [shot(0, .1 * n + .01, .1 * n)]) for n in range(10)]
        ask = {'length': 60.0, 'moment': 4.0, 'photo time': 3.0, 'focus': '', 'photos': 'some'}
        kind = lambda got: ''.join('p' if g[0].suffix else 'v' for g in got)
        got = clip.mix_in(films, stills, ask)
        self.assertEqual(kind(got).count('p'), 5)
        self.assertNotIn('pp', kind(got))
        self.assertTrue(50 <= sum(g[2] for g in got) <= 63)
        self.assertEqual({g[0].stem for g in got if g[0].suffix}, set('56789'))         # the best ones
        self.assertEqual(kind(clip.mix_in(films, stills, {**ask, 'photos': 'all'})).count('p'), 10)
        self.assertEqual({g[0].stem for g in clip.mix_in([], stills, {**ask, 'focus': 'x'})}, set('56789'))
        self.assertEqual(kind(clip.mix_in([], stills, {**ask, 'photos': 'all', 'length': 6.0})), 'pp')
        self.assertEqual(kind(clip.mix_in(films, [], ask)), 'v' * 15)

    def test_scatter(self):
        seen = set()
        for m, n in ((167, 20), (6, 5), (5, 5), (3, 8), (1, 1), (1, 3), (0, 4), (4, 0), (2, 1)):
            films, stills = list(range(m)), [f'p{i}' for i in range(n)]
            for _ in range(200):
                got = clip.scatter(films, stills)
                self.assertEqual([x for x in got if x in films], films)             # moments stay in order
                self.assertEqual(sorted(x for x in got if x not in films), sorted(stills))
                kinds = ''.join('v' if x in films else 'p' for x in got)
                self.assertTrue(not m or kinds[0] == 'v')
                if n <= m:
                    self.assertNotIn('pp', kinds)
                if n < m:
                    self.assertEqual(kinds[-1], 'v')
                if m == 167:
                    self.assertLess(max(map(len, kinds.split('p'))), 19)            # all through the clip
                    seen.add(tuple(got))
        self.assertGreater(len(seen), 190)                                          # a different mix each time

    def test_watch_photos(self):
        d = self.folder('wp', 'photo time: 1\nmusic: none\n')
        for n in ('a', 'b'):
            self.picture_file(d / f'{n}.jpg', (900, 600))
        log = lambda: (d / 'clips' / 'log.txt').read_text(encoding='utf-8')
        with mock.patch.object(clip, 'make', return_value=[]) as made:
            go = lambda: clip.main(['watch', str(d), '--once'])
            go()
            self.assertEqual(made.call_count, 0)
            self.assertIn('waiting for some videos', log())
            shutil.copy(self.d / 'tall.mp4', d / 'v.mp4')
            go()
            go()
            self.assertEqual(made.call_count, 1)                        # the photos went with the video, once
            plan = next(p for p in (d / 'clips').glob('*.txt') if p.name != 'log.txt')
            self.assertEqual(sorted({c['path'].name for c in clip.read_plan(plan)[1]}), ['a.jpg', 'v.mp4'])
            self.picture_file(d / 'c.jpg', (900, 600))
            (d / 'clip.txt').write_text('length: 4\nmoment: 2\nphotos: none', encoding='utf-8')
            go()
            (d / 'clip.txt').write_text('length: 4\nmoment: 2\nclips: each', encoding='utf-8')
            go()
            self.assertIn('because they need "clips: one"', log())
            self.assertEqual(made.call_count, 1)
            (d / 'clip.txt').write_text('length: 4\nmoment: 2\nphotos: all', encoding='utf-8')
            go()
            self.assertEqual(made.call_count, 2)                        # photos alone, as asked

    def folder(self, name, request='', *videos):
        d = self.d / name
        d.mkdir()
        for v in videos:
            shutil.copy(self.d / v, d / v)
        (d / 'clip.txt').write_text('length: 4\nmoment: 2\n' + request, encoding='utf-8')
        return d

    def test_watch_once(self):
        d = self.folder('w1', 'title: My day\nsubtitle:\nmusic: calm\n', 'tall.mp4', 'with sound.mp4')
        (d / 'broken.mp4').write_bytes(b'not a video')
        go = lambda *more: clip.main(['watch', str(d), '--once', *more])
        made = lambda: sorted(p.name for p in (d / 'clips').glob('*.mp4'))
        go()
        self.assertEqual(len(made()), 1)
        self.assertRegex(made()[0], r'^\d{4}-\d\d-\d\d-my-day-youtube\.mp4$')
        self.assertAlmostEqual(clip.probe(d / 'clips' / made()[0])['seconds'], 4, delta=.15)
        self.assertIn('broken.mp4', (d / 'clips' / 'log.txt').read_text(encoding='utf-8'))
        go()
        self.assertEqual(len(made()), 1)                            # not made twice
        clip.read_plan(next((d / 'clips').glob('*my-day.txt')))      # the plan it leaves can be used again
        (d / 'clip.txt').write_text('length: 2\nmoment: 2\nclips: each\nfor: whatsapp', encoding='utf-8')
        go('--redo')
        self.assertEqual(len(made()), 3)
        self.assertEqual((d / 'tall.mp4').read_bytes(), self.before['tall.mp4'])

    def test_watch_subfolders(self):
        d = self.folder('w5', 'clips: each\n')
        names = ['Ann (Me)/one.mp4', 'Bob (Me)/deep/one.mp4', '#1.mp4']
        skipped = ['clips/old.mp4', '@eaDir/a.mp4', '#recycle/b.mp4', '.hid/c.mp4', 'other/d.mp4', 'other/in/e.mp4']
        for n in names + skipped:
            (d / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(self.d / 'tall.mp4', d / n)
        (d / 'other' / 'clip.txt').write_text('length: 4', encoding='utf-8')       # a watch folder of its own
        go = lambda: clip.main(['watch', str(d), '--once'])
        seen = lambda: set(json.loads((d / '.clip_creator.json').read_text(encoding='utf-8')))
        with mock.patch.object(clip, 'make', return_value=[]) as made:
            go()
            go()
            self.assertEqual(made.call_count, 3)                    # each once, though two have the same name
            self.assertEqual(seen(), set(names))
            plans = [clip.read_plan(p) for p in (d / 'clips').glob('*.txt') if p.name != 'log.txt']
            self.assertEqual({c['path'].resolve() for _, cs in plans for c in cs}, {(d / n).resolve() for n in names})
            if os.name != 'nt':
                (d / 'Ann (Me)' / 'x\ntitle: no.mp4').write_bytes(self.before['tall.mp4'])       # names come from other people
                (d / 'Ann (Me)' / 'a|b.mp4').write_bytes(self.before['tall.mp4'])
                go()
                self.assertEqual(made.call_count, 3)
                self.assertIn('odd characters', (d / 'clips' / 'log.txt').read_text(encoding='utf-8'))
        self.assertEqual({p.relative_to(d).as_posix() for p in clip.videos(d)} & set(skipped), {'clips/old.mp4', 'other/d.mp4', 'other/in/e.mp4'})

    def test_when_and_where(self):
        from datetime import date
        nz = {'com.apple.quicktime.location.ISO6709': '-38.2600+175.1000+050.1/', 'com.apple.quicktime.creationdate': '2026-12-31T00:30:00+1300',
              'creation_time': '2026-12-30T11:30:00.000000Z'}
        found = filmed.details(nz)
        self.assertEqual({**found, 'time': 0}, {'date': date(2026, 12, 31), 'place': ('Te Kuiti', 'New Zealand'), 'time': 0})
        self.assertEqual(filmed.line('auto', 'auto', [found]), '31 December 2026  ·  Te Kuiti, New Zealand')
        self.assertEqual(filmed.line('none', 'My spot', [found]), 'My spot')
        self.assertEqual(filmed.details({'creation_time': '2024-03-19T23:30:44.000000Z'}, gopro=True)['date'], date(2024, 3, 19))
        for bad in ({}, {'location': '+00.0000+000.0000/'}, {'location': '-40.0+160.0/'}, {'location': '+95.0+010.0/'}, {'location': 'rubbish'},
                    {'creation_time': '1904-01-01T00:00:00Z'}, {'creation_time': '0001-01-01T00:00:00+1400'}, {'creation_time': 'x'}, {'creation_time': '2990-01-01T00:00:00Z'}):
            self.assertEqual(filmed.details(bad), {'date': None, 'place': None, 'time': None}, bad)
        self.assertIsNone(filmed.details({'creation_time': '2015-01-01T00:01:00Z'}, gopro=True)['date'])      # its clock was never set
        a, b, c = date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 2)
        self.assertEqual([filmed.dates(x) for x in ([a, a], [b, a], [c, a], [date(2026, 11, 2), a])],
                         ['30 December 2026', '30–31 December 2026', '30 December 2026 – 2 January 2027', '2 November – 30 December 2026'])
        self.assertEqual(filmed.places([('A', 'X'), ('Near B', 'X'), ('A', 'X')]), 'A and near B, X')
        self.assertEqual(filmed.places([('A', 'X'), ('B', 'Y'), ('C', 'Y')]), 'A, B and 1 more')

    def test_gopro_gps(self):
        def item(key, kind, size, body):
            return key + kind + bytes([size]) + struct.pack('>H', len(body) // size) + body + bytes(-len(body) % 4)

        def track(*rows):
            strm = b''.join(rows)
            devc = item(b'STRM', b'\0', 1, strm)
            return item(b'DEVC', b'\0', 1, devc)
        old = lambda fix: track(item(b'GPSF', b'L', 4, struct.pack('>I', fix)), item(b'GPSU', b'U', 16, b'261230113000.000'),
                                item(b'SCAL', b'l', 4, struct.pack('>5i', 10**7, 10**7, 1000, 1000, 100)),
                                item(b'GPS5', b'l', 20, struct.pack('>5i', -382600000, 1751000000, 0, 0, 0)))
        lat, lon, when = filmed.gps_track(old(3))
        self.assertEqual((lat, lon, when.isoformat()), (-38.26, 175.1, '2026-12-30T11:30:00+00:00'))
        self.assertIsNone(filmed.gps_track(old(0)))
        new = track(item(b'SCAL', b'l', 4, struct.pack('>9i', 10**7, 10**7, 1000, 1000, 100, 1, 1000, 100, 1)),
                    item(b'GPS9', b'?', 32, struct.pack('>7i2H', -382600000, 1751000000, 0, 0, 0, 9860, 41400000, 100, 3)))
        self.assertEqual(filmed.gps_track(new)[2].isoformat(), '2026-12-30T11:30:00+00:00')
        for n in range(0, len(new), 7):                             # a damaged file must not stop anything
            filmed.gps_track(new[:n]), filmed.gps_track(new[n:])

    def test_hdr(self):
        from PIL import Image
        if not clip.sdr():
            self.skipTest('this FFmpeg has no zscale')
        d = self.d / 'hdr'
        d.mkdir()
        orange = 'color=0xE07020:s=640x360:r=25:d=2,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv'
        clip.run([clip.tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', orange + ',zscale=t=linear:npl=203,format=gbrpf32le,'
                  'zscale=t=arib-std-b67:p=bt2020:m=bt2020nc:r=tv:npl=203,format=yuv420p', '-c:v', 'libx264', '-color_trc', 'arib-std-b67',
                  '-color_primaries', 'bt2020', '-colorspace', 'bt2020nc', d / 'phone.mp4'])
        self.assertTrue(clip.probe(d / 'phone.mp4')['hdr'])
        (d / 'p.txt').write_text('music: none\nlook: plain\n\nphone.mp4 | 0:00 | 2\n', encoding='utf-8')
        made = clip.make(argparse.Namespace(plan=str(d / 'p.txt'), out=None, draft=True))[0]
        clip.run([clip.tool('ffmpeg'), '-v', 'error', '-ss', '1', '-i', made, '-frames:v', '1', d / 'f.png'])
        r, g, b = Image.open(d / 'f.png').convert('RGB').getpixel((480, 270))
        self.assertTrue(abs(r - 0xE0) < 26 and abs(g - 0x70) < 26 and abs(b - 0x20) < 30, (r, g, b))
        self.assertFalse(clip.probe(made)['hdr'])

    def test_intro(self):
        d = self.d / 'intro'
        d.mkdir()
        clip.run([clip.tool('ffmpeg'), '-v', 'error', '-i', self.d / 'tall.mp4', '-c', 'copy', '-metadata', 'location=-38.2600+175.1000/',
                  '-metadata', 'creation_time=2026-03-19T00:30:00Z', d / 'here.mp4'])
        out, drawn = io.StringIO(), []
        real = clip.card
        for n, top in enumerate(('title: T\nsubtitle: S\n', '')):
            (d / f'p{n}.txt').write_text(top + 'date: auto\nplace: auto\nmusic: none\n\nhere.mp4 | 0:00 | 2\n', encoding='utf-8')
            with contextlib.redirect_stdout(out), mock.patch.object(clip, 'card', lambda *a, **k: drawn.append((a[1:], k)) or real(*a, **k)):
                made = clip.make(argparse.Namespace(plan=str(d / f'p{n}.txt'), out=None, draft=True))
        text = '19 March 2026  ·  Te Kuiti, New Zealand'
        self.assertEqual(drawn, [(('T', 'S'), {'note': text}), ((text, ''), {'plain': True})])
        self.assertIn('On the intro: ' + text, out.getvalue())
        tags = clip.run([clip.tool('ffprobe'), '-v', 'error', '-show_entries', 'format_tags:stream_tags', '-of', 'json', made[0]])
        self.assertNotIn('175', tags)                               # the exact spot never goes in the finished clip
        self.assertNotIn('2026', tags)

    def test_place_on_moments(self):
        from PIL import ImageChops
        d = self.d / 'spots'
        d.mkdir()
        for name, tags in (('here', ['-metadata', 'location=-38.2600+175.1000/']), ('nowhere', [])):
            clip.run([clip.tool('ffmpeg'), '-v', 'error', '-i', self.d / 'tall.mp4', '-c', 'copy', *tags, d / f'{name}.mp4'])
        drawn, made, real = [], {}, clip.corner
        for on in ('on', 'off'):
            (d / f'{on}.txt').write_text(f'place on moments: {on}\nmusic: none\nlook: plain\n\nhere.mp4 | 0 | 1\nhere.mp4 | 1 | 1 | | {"Long words " * 9}\n'
                                         'nowhere.mp4 | 2 | 2\nhere.mp4 | 3 | 1\n', encoding='utf-8')
            with mock.patch.object(clip, 'corner', lambda *a: drawn.append(a[1:]) or real(*a)):
                made[on] = clip.make(argparse.Namespace(plan=str(d / f'{on}.txt'), out=None, draft=True))[0]
        self.assertEqual([text for text, _ in drawn], ['Te Kuiti, New Zealand'] * 2)      # one label for the two in a row
        self.assertGreater(drawn[0][1], 1400)                                             # it makes room for the long caption
        self.assertEqual(drawn[1][1], 0)

        def shows(t, box):
            a, b = (self.picture(made[on], t).convert('L').crop(box) for on in ('on', 'off'))
            return ImageChops.difference(a, b).getextrema()[1] > 100
        self.assertEqual([shows(t, (700, 95, 915, 127)) for t in (.7, 1, 1.5, 3, 4.5)], [True, True, True, False, False])
        self.assertEqual([shows(t, (700, 35, 915, 67)) for t in (3, 4.5)], [False, True])
        self.assertRaises(clip.Problem, clip.read_plan, self.plan('place on moments: maybe\ntall.mp4 | 0 | 1'))

    def test_typed_places(self):
        where = [('.', 'Everywhere'), ('Bob (Me)', 'Taupo'), ('./Bob (Me)/deep/a.mp4', 'Woodhill')]
        self.assertEqual([clip.typed_place(where, f) for f in ('x.mp4', 'Bob (Me)/b.mp4', 'Bob (Me)/deep/a.mp4', 'Bob (Me)2/a.mp4')],
                         ['Everywhere', 'Taupo', 'Woodhill', 'Everywhere'])
        self.assertEqual(clip.typed_place(where[1:], 'x.mp4'), '')
        for bad in ('where: a.mp4', 'where: | Taupo', 'where: a.mp4 |'):
            self.assertRaisesRegex(clip.Problem, 'where', clip.read_plan, self.plan(bad + '\ntall.mp4 | 0 | 1'))
        out, drawn, real = io.StringIO(), [], clip.corner
        plan = self.plan('where: tall.mp4 | Woodhill Forest\nwhere: gone | Taupo\nplace on moments: on\nplace: auto\nmusic: none\ntall.mp4 | 0 | 1', 'typed.txt')
        with contextlib.redirect_stdout(out), mock.patch.object(clip, 'corner', lambda *a, **k: drawn.append(a[1]) or real(*a, **k)):
            clip.make(argparse.Namespace(plan=plan, out=str(self.d / 'typed'), draft=True))
        self.assertEqual(drawn, ['Woodhill Forest'])
        self.assertIn('On the intro: Woodhill Forest', out.getvalue())
        self.assertIn('No moment is from "gone"', out.getvalue())

    def test_typed_places_in_a_watch_folder(self):
        d = self.folder('wtyped', 'length: 2\nmoment: 2\nwhere: . | Woodhill\nwhere: other | Taupo', 'tall.mp4')
        with mock.patch.object(clip, 'make', return_value=[]):
            clip.main(['watch', str(d), '--once'])
        text = next(p for p in (d / 'clips').glob('*.txt') if p.name != 'log.txt').read_text(encoding='utf-8')
        self.assertIn('where: . | Woodhill\n', text)
        self.assertNotIn('Taupo', text)

    def test_upright_clips(self):
        from PIL import Image
        d = self.d / 'shorts'
        d.mkdir()
        bars = Image.new('RGB', (1600, 900), (200, 30, 30))                   # red, then green, then blue across
        bars.paste((30, 200, 30), (533, 0, 1067, 900))
        bars.paste((30, 30, 200), (1067, 0, 1600, 900))
        bars.save(d / 'p.png')
        clip.run([clip.tool('ffmpeg'), '-v', 'error', '-loop', '1', '-i', d / 'p.png', '-t', '2', '-r', '25', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', d / 'v.mp4'])
        rows = ''.join(f'{f} | 0 | 1 | {side}\n' for f in ('v.mp4', 'p.png') for side in ('', 'left', 'right zoom', 'whole'))
        made = clip.make(argparse.Namespace(plan=self.plan('folder: shorts\nshape: upright\nmusic: none\nlook: plain\ntitle: Hi\n' + rows, 'up.txt'), out=str(d), draft=True))[0]
        self.assertEqual(made.name, 'up-draft-upright.mp4')
        self.assertAlmostEqual(clip.probe(made)['ratio'], 9 / 16, delta=.01)
        for k, want in enumerate(('green', 'red', 'blue', 'green') * 2):
            im = self.picture(made, k + .7)
            self.assertEqual(im.size, (540, 960))
            top = im.getpixel((270, 200))
            colour = lambda px: ('red', 'green', 'blue')[px.index(max(px))]
            self.assertEqual(colour(im.getpixel((270, 480))), want, k)
            (self.assertLess if k % 4 == 3 else self.assertGreater)(max(top), 150, k)      # whole: darker above the picture
        for bad in ('shape: round', 'upright fit: maybe'):
            self.assertRaises(clip.Problem, clip.read_plan, self.plan(bad + '\ntall.mp4 | 0 | 1'))
        self.assertRaises(clip.Problem, clip.read_plan, self.plan('tall.mp4 | 0 | 1 | left right'))

    def test_watch_focus(self):
        d = self.folder('w2', 'focus: horses , ,person', 'tall.mp4', 'with sound.mp4')
        log = lambda: (d / 'clips' / 'log.txt').read_text(encoding='utf-8')
        seen = []

        def fake(paths, words, keep, best=.1):
            seen.append(words)
            for i, p in enumerate(paths):
                keep(i, best if Path(p).stem == '00000350' else .05)        # the picture at 3.5 seconds
        with mock.patch.object(focus, 'scores', fake):
            clip.main(['watch', str(d), '--once'])
        self.assertIn('Nothing that looks like "horses, person"', log())
        with mock.patch.object(focus, 'scores', lambda p, w, k: fake(p, w, k, .9)):
            clip.main(['watch', str(d), '--once'])
            self.assertEqual(len(seen), 1)                          # same request, so not tried again
            (d / 'clip.txt').write_text('length: 4\nmoment: 2\nlongest moment: off\nfocus: dog', encoding='utf-8')
            clip.main(['watch', str(d), '--once'])
        self.assertEqual(seen, ['horses, person', 'dog'])
        self.assertIn('Finished: clips/', log())
        self.assertNotIn('Not sure', log())

    def moving(self, name, still):
        """Pictures for every second of a video that moves, except in these seconds."""
        from PIL import Image
        (self.d / name).mkdir()
        out, x = {}, 0
        for n in range(60):
            out[n] = self.d / name / f's{n:06d}.jpg'
            im = Image.new('L', (160, 90), 90)
            im.paste(200, (x, 0, x + 40, 90))
            im.save(out[n])
            x = x if n in still else (x + 30) % 120
        return out

    def test_follows_the_action(self):
        f, shot = self.d / 'tall.mp4', lambda t: {'t': t, 'known': remember.known(self.d / 'tall.mp4')}
        pictures = self.moving('act', {*range(0, 10), 20, *range(30, 41), *range(55, 60)})
        self.assertEqual(clip.action(pictures, 15), (10, 30))               # one still second, at 20, isn't a break
        self.assertIsNone(clip.action(pictures, 5))
        self.assertIsNone(clip.action({}, 5))
        seen = []

        def fake(paths, words, keep):
            seen.append(words)
            for i, p in enumerate(paths):
                n = int(Path(p).stem[1:])
                keep(i, .9 if (words == 'legs' and n >= 24) or (words == 'cars' and n < 50) else .1)
        with mock.patch.object(clip, 'close_up', lambda f, a, b: {n: p for n, p in pictures.items() if a <= n < b}), \
                mock.patch.object(clip, 'probed', lambda f: {'seconds': 60}), mock.patch.object(focus, 'scores', fake):
            go = lambda t, longest=30, **more: clip.follow(f, shot(t), 4, longest, **more)
            self.assertEqual(go(15), (10, 20))                              # all of the action, if there is room
            self.assertEqual(go(28, 15), (15, 15))                          # the action ends soon, so it starts earlier
            self.assertEqual(go(15, 8), (13.4, 8))                          # never longer than asked
            self.assertEqual(go(35), (33.4, 4))                             # nothing moves: a normal moment
            self.assertEqual(go(15, 0), (13.4, 4))
            self.assertEqual(seen, [])
            start, long = go(15, avoid='legs')
            self.assertTrue(start == 10 and 22 <= start + long <= 24, (start, long))      # stops before what to avoid
            self.assertIsNone(go(26, avoid='legs'))
            start, long = go(44, focus_on='cars')
            self.assertTrue(48 <= start + long <= 53, (start, long))        # stops when the focus has gone
        with mock.patch.object(clip, 'close_up', side_effect=clip.Problem('x')):
            self.assertEqual(clip.follow(f, shot(3), 2, 15), (2.2, 2))      # the pictures can't be taken

    def test_close_up(self):
        got = clip.close_up(self.d / 'tall.mp4', 1.5, 99)
        self.assertEqual(sorted(got), [1, 2, 3, 4])
        with mock.patch.object(clip, 'run', side_effect=AssertionError):    # remembered
            self.assertEqual(clip.close_up(self.d / 'tall.mp4', 2, 4), {n: got[n] for n in (2, 3)})

    def test_never_the_same_action_twice(self):
        self.assertEqual(clip.unused((10, 20), 15, [(0, 12), (25, 40)], 2), (12, 13))
        self.assertEqual(clip.unused((10, 20), 15, [], 2), (10, 20))
        self.assertIsNone(clip.unused((10, 20), 15, [(0, 14.5), (15.5, 40)], 2))
        self.assertIsNone(clip.unused(None, 15, [], 2))
        rows = [(Path('a'), 300, [{'t': t, 'score': .9, 'match': 1} for t in range(4, 300, 8)])]
        for speed in (1, 2, .5):
            got = clip.choose(rows, 60, 4, stay=lambda f, s: (max(0, s['t'] - 2), 12 if s['t'] % 16 == 4 else 4), speed=speed)
            self.assertAlmostEqual(sum(g[2] for g in got), 60, delta=2.1)
            for x, y in zip(got, got[1:]):
                self.assertLessEqual(x[1] + x[2] * speed, y[1] + .11)
        self.assertGreater(len({g[2] for g in got}), 1)

    def test_avoid(self):
        d, w = self.folder('shun', 'length: 4\nmoment: 2\nmusic: none\navoid: dog\nphotos: all', 'tall.mp4', 'with sound.mp4'), self.d / 'shun page'
        self.picture_file(d / 'a.jpg', (900, 600))

        def fake(paths, words, keep, some=True):
            for i, p in enumerate(paths):
                keep(i, .9 if not some or 'photo' in Path(p).stem or Path(p).stem in ('00000050', '00000150') else .1)
        with mock.patch.object(focus, 'scores', fake):
            clip.main(['scan', str(d), '--out', str(w), '--every', '1', '--avoid', 'dog'])
            data = json.loads(re.search(r'const D=(.*?),\$=', (w / 'pick.html').read_text(encoding='utf-8')).group(1))
            shots = [s for v in data['videos'] for s in v['shots']]
            self.assertEqual((data['avoid'], sum(bool(s.get('avoid')) for s in shots)), ('dog', 5))
            self.assertTrue(any(s['star'] for s in shots))
            self.assertFalse(any(s['star'] and s.get('avoid') for s in shots))
            clip.main(['watch', str(d), '--once'])
        plan = next((d / 'clips').glob('*.txt')) if not (d / 'clips' / 'log.txt').is_file() else next(p for p in (d / 'clips').glob('*.txt') if p.name != 'log.txt')
        self.assertNotIn('a.jpg', plan.read_text(encoding='utf-8'))         # even with photos: all
        (d / 'clip.txt').write_text('avoid: cat', encoding='utf-8')
        with mock.patch.object(focus, 'scores', lambda p, w, k: fake(p, w, k, False)):
            clip.main(['watch', str(d), '--once', '--redo'])
        self.assertIn('looks like "cat"', (d / 'clips' / 'log.txt').read_text(encoding='utf-8'))
        with self.assertRaises(SystemExit):
            clip.main(['scan', str(d), '--focus', 'dog', '--avoid', 'Dog'])

    def test_several_songs(self):
        import wave
        from array import array
        d = self.d / 'set'
        d.mkdir()
        for name, hz in (('1 low', 200), ('2 high', 2000)):                 # 4 seconds each
            with wave.open(str(d / f'{name}.wav'), 'wb') as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
                w.writeframes(array('h', [9000 * (1 if i * hz * 2 // 8000 % 2 else -1) for i in range(32000)]).tobytes())
        self.assertEqual([p if isinstance(p, str) else p.name for p in clip.tracks('Calm | "set" | none', self.d)], ['calm', '1 low.wav', '2 high.wav'])
        (self.d / 'hush').mkdir()
        for bad in ('hush', 'calm | tall.mp4', 'calm | gone.mp3'):
            self.assertRaises(clip.Problem, clip.tracks, bad, self.d)

        def high(made, at):
            raw = d / 'part.raw'
            clip.run([clip.tool('ffmpeg'), '-v', 'error', '-y', '-ss', at, '-t', '0.3', '-i', made, '-ac', '1', '-ar', '8000', '-f', 's16le', raw])
            a = array('h', raw.read_bytes())
            return sum((x < 0) != (y < 0) for x, y in zip(a, a[1:])) > 400   # how often it crosses the middle
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            made = clip.make(argparse.Namespace(plan=self.plan('music: set\nlook: plain\n' + 'with sound.mp4 | 0 | 5\n' * 2, 'set.txt'), out=str(d), draft=True))[0]
        self.assertEqual([high(made, t) for t in (1, 2, 4.5, 6, 8)], [False, False, True, True, False])      # then again from the first
        self.assertIn('2 of 2 tracks', out.getvalue())
        self.assertAlmostEqual(clip.probe(made)['seconds'], 10, delta=.15)

    def test_remembers_what_it_saw(self):
        import types
        try:
            import numpy as np
        except ImportError:
            self.skipTest('numpy is not installed')
        p, looked = self.d / 'saw.jpg', []
        self.picture_file(p, (64, 64))
        model = types.SimpleNamespace(name='test', look=lambda a: looked.append(1) or np.array([.5, .25]))
        with mock.patch.object(focus, 'load', lambda p: None):
            for _ in range(2):
                self.assertEqual(list(focus.seen(model, p)), [.5, .25])
            self.assertEqual(len(looked), 1)
            p.with_suffix('.test.npy').write_bytes(b'broken')
            self.assertEqual(list(focus.seen(model, p)), [.5, .25])

    def test_remembers(self):
        d, w = self.folder('again', '', 'tall.mp4').resolve(), self.d / 'again page'
        self.picture_file(d / 'a.jpg', (900, 600))
        real, asked = clip.grab, []

        def fake(paths, words, keep):
            asked.append((words, len(paths)))
            for i, _ in enumerate(paths):
                keep(i, .9)

        def go(*more):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), mock.patch.object(clip, 'grab', side_effect=real) as took, mock.patch.object(focus, 'scores', fake):
                clip.main(['scan', str(d), '--out', str(w), '--every', '1', *more])
            data = json.loads(re.search(r'const D=(.*?),\$=', (w / 'pick.html').read_text(encoding='utf-8')).group(1))
            self.assertTrue(all((w / s['img']).is_file() for v in data['videos'] for s in v['shots']))
            return took.call_count, out.getvalue(), data['videos']
        n, _, first = go()
        self.assertEqual(n, 5)
        remember._known.clear()                                     # as if it was started again
        with mock.patch.object(clip, 'probe', side_effect=AssertionError), mock.patch.object(clip, 'score', side_effect=AssertionError):
            n, said, second = go()
        self.assertEqual((n, first), (0, second))
        self.assertIn('5 remembered from before', said)
        go('--focus', 'horses', '--longest', '0')
        go('--focus', ' horses,', '--longest', '0')
        go('--focus', 'dog', '--longest', '0')
        self.assertEqual(asked, [('horses', 5), ('horses', 1), ('dog', 5), ('dog', 1)])           # videos, then photos; each once
        next(remember.known(d / 'tall.mp4').dir.glob('0*.jpg')).unlink()
        self.assertEqual(go()[0], 1)                                # a lost picture is taken again
        shutil.copy(self.d / 'with sound.mp4', d / 'tall.mp4')
        self.assertEqual(go()[0], 9)                                # a changed video is a new one
        self.assertEqual(len([p for p in (w / 'frames').iterdir()]), 10)
        with mock.patch.object(remember, 'MOST', 0):
            old = remember.HOME / ('0' * 40)
            old.mkdir()
            os.utime(old, (1, 1))
            (remember.HOME / 'mine').mkdir()
            remember.tidy()
            self.assertFalse(old.exists())
            self.assertTrue((remember.HOME / 'mine').is_dir())      # only its own folders
            self.assertTrue(remember.known(d / 'a.jpg').dir.is_dir())               # never what was just used

    def test_nowhere_to_remember(self):
        (self.d / 'a file').write_text('x')
        with mock.patch.object(remember, 'HOME', self.d / 'a file' / 'in'):
            self.assertEqual(clip.probed(self.d / 'tall.mp4')['seconds'], 5)
            self.assertTrue(remember.HOME.is_dir())

    def test_repeats_and_log(self):
        d = self.folder('copies', 'photos: all\n', 'tall.mp4')
        shutil.copy(d / 'tall.mp4', d / 'z copy.mp4')
        for n in range(6):
            self.picture_file(d / f'{n}.jpg', (900, 600 + n))
        shutil.copy(d / '3.jpg', d / '3 copy.jpg')
        with mock.patch.object(clip, 'make', return_value=[]) as made:
            clip.main(['watch', str(d), '--once'])
            clip.main(['watch', str(d), '--once'])
        self.assertEqual(made.call_count, 1)
        log = (d / 'clips' / 'log.txt').read_text(encoding='utf-8')
        self.assertIn('Left out 2 exact repeats: z copy.mp4, 3.jpg', log.replace('3 copy.jpg', '3.jpg'))
        self.assertIn('Making a clip from 1 video and 6 photos: ', log)
        self.assertIn(' and 4 more\n', log)
        self.assertLess(max(map(len, log.splitlines())), 200)

    def test_watch_check(self):
        d, w = self.folder('check', 'photos: all\nphoto time: 1\ntitle: Hi\nsound: 20%\nlook: Film\nfor: whatsapp, youtube\n', 'tall.mp4', 'with sound.mp4'), self.d / 'check page'
        self.picture_file(d / 'a.jpg', (900, 600))
        out = io.StringIO()
        with mock.patch.object(clip, 'make') as made, contextlib.redirect_stdout(out):
            clip.main(['watch', str(d), '--check', '--page', str(w)])
            self.assertFalse(made.called)
            clip.main(['watch', str(d), '--check', '--page', str(w)])
        self.assertIn('nothing new', out.getvalue())
        data = json.loads(re.search(r'const D=(.*?),\$=', (w / 'pick.html').read_text(encoding='utf-8')).group(1))
        self.assertEqual(len(data['videos']), 3)
        self.assertEqual([data['videos'][v]['photo'] for v, *_ in data['picked']].count(True), 1)
        self.assertTrue(3 <= sum(long for *_, long in data['picked']) <= 5, data['picked'])
        self.assertTrue(all(start + long <= data['videos'][v]['seconds'] or data['videos'][v]['photo'] for v, _, start, long in data['picked']))
        want = {'title': 'Hi', 'sound': '20', 'look': 'film', 'for': 'youtube whatsapp', 'photo zoom': 'on', 'place on moments': 'off', 'music': 'auto'}
        self.assertEqual({k: data['settings'][k] for k in want}, want)
        (d / 'clip.txt').write_text('clips: each', encoding='utf-8')
        self.assertRaises(SystemExit, clip.main, ['watch', str(d), '--check', '--redo', '--page', str(w)])

    def test_watch_waits_for_copying(self):
        d = self.folder('w3')
        with mock.patch.object(clip, 'auto_clip', return_value=[]) as made:
            stop = mock.Mock(side_effect=lambda s: time.sleep(.05))
            real, clip.time = clip.time, mock.Mock(wraps=time, sleep=stop)
            try:
                t = threading.Thread(target=clip.main, args=(['watch', str(d), '--wait', '1.2'],), daemon=True)
                t.start()
                data = self.before['tall.mp4']
                for part in range(1, 5):                            # a slow copy
                    (d / 'tall.mp4').write_bytes(data[:len(data) * part // 4])
                    time.sleep(.5)
                    self.assertFalse(made.called)
                end = time.monotonic() + 15
                while not made.called and time.monotonic() < end:
                    time.sleep(.1)
                self.assertTrue(made.called)
                time.sleep(.5)
                self.assertEqual(made.call_count, 1)
            finally:
                stop.side_effect = KeyboardInterrupt
                t.join(5)
                clip.time = real

    def test_everyday_words(self):
        self.assertEqual(len(focus.THINGS), 80)
        for w, n in (('person', 0), ('People', 0), ('a horse', 17), ('horses', 17), ('dogs', 16), ('toothbrush', 79), ('rc cars', None), ('cars', 2)):
            self.assertEqual(focus.everyday(w), n, w)

    def test_bad_requests(self):
        for n, text in enumerate(('nope: 1', 'length: 2\nmoment: 5', 'length: long', 'clips: some', 'for: vhs', 'music: gone.mp3', 'music: calm | gone.mp3', 'longest moment: 900', 'longest moment: long', 'focus: cars, dog\navoid: Dog')):
            f = self.d / f'r{n}.txt'
            f.write_text(text, encoding='utf-8')
            with self.assertRaises(clip.Problem, msg=text):
                clip.read_request(f)
        f.write_text(clip.STARTER.format(focus='rc cars'), encoding='utf-8')
        r = clip.read_request(f)
        self.assertEqual((r['focus'], r['length'], r['moment'], r['title']), ('rc cars', 60, 4, ''))

    @unittest.skipUnless(focus.HOME.joinpath('vision_model.onnx').is_file(), 'the recognition model is not downloaded')
    def test_real_recognition(self):
        from PIL import Image
        im = Image.open(Path(clip.__file__).parent / 'docs' / 'media' / 'demo.gif')
        paths = []
        for n in (18, 40, 75):
            im.seek(n)
            paths.append(self.d / f'é{n}.png')
            im.convert('RGB').save(paths[-1])
        split = focus.Splitter(focus.HOME / 'tokenizer.json')
        self.assertEqual(split('a photo of a cat'), [49406, 320, 1125, 539, 320, 2368, 49407])
        cars, horses, both, boots = [focus.scores(paths, w) for w in ('rc cars', 'horses', 'horses, rc cars', 'a wedding cake')]
        self.assertTrue(all(c > .5 for c in cars), cars)
        self.assertTrue(all(h < .3 for h in horses + boots), (horses, boots))
        self.assertEqual(both, [max(x) for x in zip(cars, horses)])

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

    def test_in_pieces(self):
        self.assertEqual(clip.in_pieces([4] * 3), [(0, 3)])
        self.assertEqual(clip.in_pieces([4] * 18), [(0, 8), (8, 16), (16, 18)])
        self.assertEqual(clip.in_pieces([4] * 16 + [1]), [(0, 8), (8, 17)])                 # room for the end title
        self.assertEqual(clip.in_pieces([.25] * 40), [(0, 16), (16, 40)])
        from PIL import Image, ImageChops, ImageStat
        d = self.d / 'joined'
        d.mkdir()
        clip.run([clip.tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=25:d=9', '-f', 'lavfi', '-i', 'sine=d=9', '-pix_fmt', 'yuv420p', d / 'v.mp4'])
        self.picture_file(d / 'p.jpg', (600, 800))
        rows = ['v.mp4 | 0 | 1.13', 'v.mp4 | 2 | 0.97 | zoom | Hello', 'p.jpg | 0:00 | 1.21', 'v.mp4 | 4 | 1 | replay', 'v.mp4 | 6.5 | 1.07 | fast', 'p.jpg | 0:00 | 1.4', 'v.mp4 | 1 | 1.3']
        real = clip.in_pieces
        for change in ('mix', 'cut'):
            (d / f'{change}.txt').write_text(f'title: T\nend: E\nsound: 50\nlook: plain\ntransition: {change}\n' + '\n'.join(rows), encoding='utf-8')
            frames = []
            for most in (99, 2):
                with mock.patch.object(clip, 'in_pieces', lambda lengths, **more: real(lengths, most, 1)):
                    made = clip.make(argparse.Namespace(plan=str(d / f'{change}.txt'), out=None, draft=True))[0]
                to = d / f'{change}{most}'
                to.mkdir()
                clip.run([clip.tool('ffmpeg'), '-v', 'error', '-i', made, '-fps_mode', 'passthrough', '-vf', 'scale=240:-2', to / '%04d.png'])
                frames.append(sorted(to.iterdir()))
                times = clip.run([clip.tool('ffprobe'), '-v', 'error', '-select_streams', 'v', '-show_entries', 'frame=pts_time', '-of', 'csv=p=0', made]).replace(',', ' ').split()
                gaps = [float(y) - float(x) for x, y in zip(times, times[1:])]
                self.assertTrue(all(abs(g - .04) < .002 for g in gaps), (change, most, [(i, g) for i, g in enumerate(gaps) if abs(g - .04) >= .002]))
            self.assertEqual(len(frames[0]), len(frames[1]))
            for x, y in zip(*frames):                           # joined pieces show the same as a clip built in one go
                with Image.open(x) as one, Image.open(y) as two:
                    self.assertLess(max(ImageStat.Stat(ImageChops.difference(one.convert('RGB'), two.convert('RGB'))).mean), 4, (change, y.name))

    def test_progress(self):
        said, now = io.StringIO(), [0]
        with contextlib.redirect_stdout(said), mock.patch.object(clip.time, 'monotonic', lambda: now[0]), clip.Progress(200, 'pictures') as far:
            for done, at in ((10, 5), (50, 60), (51, 60.5), (190, 228), (200, 240)):
                now[0] = at
                far(done)
        self.assertEqual([x.rstrip() for x in said.getvalue().split('\r')], ['', '  10/200 pictures, 5%', '  50/200 pictures, 25%, about 3 minutes left',
                                                                          '  190/200 pictures, 95%, less than a minute left', '  200/200 pictures, 100%'])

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
                self.assertTrue(clip.grab((v, t, out, quick, 320)))
                light.append(ImageStat.Stat(Image.open(out).convert('L')).mean[0])
            for x, y in zip(light, light[1:]):
                self.assertAlmostEqual(y - x, 46, delta=16)     # two seconds apart

    def test_silent(self):
        clip.main(['make', self.plan('music: none\ntall.mp4 | 0 | 1', 'quiet.txt'), '--out', str(self.d / 'out2'), '--draft'])
        self.assertFalse(clip.probe(self.d / 'out2' / 'quiet-draft.mp4')['audio'])

    def test_scan(self):
        d, w = self.folder('toscan', '', 'tall.mp4', 'with sound.mp4'), self.d / 'work'
        clip.main(['scan', str(d), '--out', str(w), '--every', '1', '--only', 'tall.mp4', 'with sound.mp4'])
        page = (w / 'pick.html').read_text(encoding='utf-8')
        data = json.loads(re.search(r'const D=(.*?),\$=', page).group(1))
        self.assertEqual({v['file']: len(v['shots']) for v in data['videos']}, {'tall.mp4': 5, 'with sound.mp4': 9})
        self.assertTrue(all((w / s['img']).is_file() for v in data['videos'] for s in v['shots']))
        self.picture_file(d / 'tall.mp4 still.jpg', (600, 900))
        self.picture_file(d / 'tall.mp4 icon.jpg', (90, 60))
        for photo, want in (('yes', {'tall.mp4': False, 'tall.mp4 still.jpg': True}), ('no', {'tall.mp4': False})):
            clip.main(['scan', str(d), '--out', str(w), '--every', '1', '--only', 'tall.mp4', '--photos', photo, '--suggest', '3', '--longest', '0'])
            data = json.loads(re.search(r'const D=(.*?),\$=', (w / 'pick.html').read_text(encoding='utf-8')).group(1))
            self.assertEqual({v['file']: v['photo'] for v in data['videos']}, want)
            self.assertEqual(sum(s['star'] for v in data['videos'] for s in v['shots']), 3)      # never more than asked for

    def test_zz_originals_untouched(self):
        for n, b in self.before.items():
            self.assertEqual((self.d / n).read_bytes(), b)


if __name__ == '__main__':
    unittest.main()
