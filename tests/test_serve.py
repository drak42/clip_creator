"""Run with: python3 tests/test_serve.py"""
import http.client, json, sys, tempfile, threading, unittest
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unittest import mock
import clip, serve


class Serve(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / 'tunes').mkdir()
        (self.d / 'tunes' / 'calm.wav').write_bytes(bytes(range(100)))
        (self.d / 'song.mp3').write_bytes(b'music')
        (self.d / 'secret.txt').write_text('secret')
        (self.d / 'a.mp4').write_bytes(b'video')
        songs = [{'path': str(self.d / n)} for n in ('song.mp3', 'secret.txt')]
        (self.d / 'pick.html').write_text('<script>const D=' + json.dumps({'songs': songs, 'folder': str(self.d), 'videos': [{'file': n, 'seconds': 9} for n in ('a.mp4', 'secret.txt', 'gone.mp4')]}) + ',$=i=>1</script>')
        self.p = serve.Pages()
        self.addCleanup(self.p.close)
        self.at = urlsplit(self.p.url(self.d))
        self.key = self.at.path.split('/')[1]

    def get(self, rest, method='GET', body=None, key=None, **headers):
        c = http.client.HTTPConnection('127.0.0.1', self.at.port, timeout=20)
        c.request(method, f'/{key or self.key}/{rest}', body, {k.replace('_', '-'): v for k, v in headers.items()})
        r = c.getresponse()
        got = r.status, r.read(), dict(r.getheaders())
        c.close()
        return got

    def test_only_what_the_page_needs(self):
        self.assertEqual(self.get('pick.html')[0], 200)
        self.assertEqual(self.get('song/0')[1], b'music')
        for rest in ('secret.txt', 'song/1', 'song/9', '../secret.txt', 'tunes/../secret.txt', 'tunes/%2e%2e/secret.txt', '', 'frames/', 'build'):
            self.assertEqual(self.get(rest)[0], 404, rest)
        self.assertEqual(self.get('pick.html', key='guess')[0], 404)
        self.assertEqual(self.get('pick.html', Host='evil.example')[0], 404)
        self.assertEqual(self.p.url(self.d), self.at.geturl())          # the same address next time

    def test_play(self):
        made = []

        def preview(path, start, long, out):
            made.append((path, start, long))
            out.write_bytes(b'small copy')
        with mock.patch.object(clip, 'preview', preview):
            for _ in range(2):
                code, body, headers = self.get('play/0/1.5/4.0')
                self.assertEqual((code, body, headers['Content-Type']), (200, b'small copy', 'video/mp4'))
            self.assertEqual(made, [(self.d / 'a.mp4', 1.5, 4)])        # made once, then kept
            for rest in ('play/1/0/4', 'play/2/0/4', 'play/7/0/4', 'play/0/9/4', 'play/0/0/0', 'play/0/0/151', 'play/0/-1/4', 'play/../0/4', 'play/0/0'):
                self.assertEqual(self.get(rest)[0], 404, rest)
            self.assertEqual(len(made), 1)
            for n in range(60):
                self.get(f'play/0/0.{n % 10}/{n // 10 + 1}.0')
            self.assertLessEqual(len(list((self.d / 'plays').glob('*.mp4'))), 42)
        with mock.patch.object(clip, 'preview', side_effect=clip.Problem('broken')):
            self.assertEqual(self.get('play/0/5/4')[0], 404)

    def test_parts_of_a_sound(self):
        whole = bytes(range(100))
        for asked, want in (('bytes=0-1', whole[:2]), ('bytes=90-', whole[90:]), ('bytes=-5', whole[-5:]), ('bytes=50-500', whole[50:])):
            code, body, headers = self.get('tunes/calm.wav', Range=asked)
            self.assertEqual((code, body), (206, want), asked)
        self.assertEqual(headers['Content-Range'], 'bytes 50-99/100')
        self.assertEqual(self.get('tunes/calm.wav', Range='bytes=200-')[0], 416)
        self.assertEqual(self.get('tunes/calm.wav')[:2], (200, whole))

    def test_asking(self):
        def app():
            what, details, answer = self.p.asks.get(timeout=10)
            answer.put({'got': [what, details]})
        threading.Thread(target=app, daemon=True).start()
        mine = f'http://127.0.0.1:{self.at.port}'
        self.assertEqual(json.loads(self.get('build', 'POST', '{"a": 1}', Origin=mine)[1]), {'got': ['build', {'a': 1}]})
        for headers in ({}, {'Origin': 'https://evil.example'}, {'Origin': 'null'}):
            self.assertEqual(self.get('build', 'POST', '{}', **headers)[0], 403)
        self.assertEqual(self.get('build', 'POST', '[]', Origin=mine)[0], 400)
        self.assertTrue(self.p.asks.empty())
        self.assertIn('did not answer', self.p.ask('build', {}, wait=.05)['problem'])
        self.assertTrue(self.p.asks.get()[2].late)

    def test_two_at_once(self):
        other = serve.Pages()
        self.addCleanup(other.close)
        self.assertNotEqual(urlsplit(other.url(self.d)).port, self.at.port)


if __name__ == '__main__':
    unittest.main()
