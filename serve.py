"""Shows the picking page in your browser, so its Build button can reach the app. Only this computer can open it."""
import hashlib, http.server, json, mimetypes, os, queue, re, secrets, socketserver, threading
from pathlib import Path

import clip

PORT = 8757                 # the same each time if it is free, so the browser still has your stars and places
SOUND = {'.mp3', '.m4a', '.aac', '.wav', '.flac', '.ogg', '.opus', '.aif', '.aiff', '.wma'}


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'           # on Windows this would let two programs share the port

    def server_bind(self):                          # the usual one looks up this computer's name, which can take seconds
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Pages:
    """asks is a queue of what the page wants: (what, details, answer). The app puts its answer in the last, a dictionary."""
    def __init__(self):
        self.asks, self.folders, self.status, self.server = queue.Queue(), {}, {}, None
        self.one = threading.Lock()                 # so a lot of clicking doesn't make a lot of previews at once

    def url(self, folder):
        """The address of the page in this folder. The long random part keeps out other websites and programs."""
        folder = Path(folder)
        if not self.server:
            handler = type('Handler', (Handler,), {'pages': self})
            try:
                self.server = Server(('127.0.0.1', PORT), handler)
            except OSError:
                self.server = Server(('127.0.0.1', 0), handler)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        key = next((k for k, d in self.folders.items() if d == folder), None) or secrets.token_urlsafe(24)
        self.folders[key] = folder
        return f'http://127.0.0.1:{self.server.server_port}/{key}/pick.html'

    def ask(self, what, details, wait=10):
        answer = Answer()
        self.asks.put((what, details, answer))
        try:
            return answer.get(timeout=wait)
        except queue.Empty:
            answer.late = True                      # so it isn't started after the page was told it wasn't
            return {'problem': 'The app did not answer. Look at its window, then try again.'}

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


class Answer(queue.Queue):
    late = False


class Handler(http.server.BaseHTTPRequestHandler):
    pages = None

    def log_message(self, *a):
        pass

    def where(self):
        """(folder, the rest of the address), or None if the address isn't one we gave out."""
        port = self.server.server_port
        _, key, rest = (self.path.split('?')[0] + '//').split('/', 2)
        folder = self.pages.folders.get(key)
        if folder and self.headers.get('Host') == f'127.0.0.1:{port}':
            return folder, rest.rstrip('/')
        self.send_error(404)

    def reply(self, data):
        body = json.dumps(data).encode('utf-8')
        self.start(200, 'application/json', len(body))
        self.wfile.write(body)

    def start(self, code, kind, long, **more):
        self.send_response(code)
        for k, v in {'Content-Type': kind, 'Content-Length': long, 'Cache-Control': 'no-cache', 'Referrer-Policy': 'no-referrer',
                     'X-Content-Type-Options': 'nosniff', **{k.replace('_', '-'): v for k, v in more.items()}}.items():
            self.send_header(k, str(v))
        self.end_headers()

    def do_GET(self):
        got = self.where()
        if not got:
            return
        folder, rest = got
        song = re.fullmatch(r'song/(\d+)', rest)
        play = re.fullmatch(r'play/(\d{1,6})/(\d{1,6}(?:\.\d)?)/(\d{1,3}(?:\.\d)?)', rest)
        if rest == 'status':
            self.reply(self.pages.status)
        elif rest == 'pick.html' or re.fullmatch(r'(frames|tunes|looks)/[\w-]+\.(jpg|wav)', rest):
            self.file(folder / rest)
        elif song:
            self.file(self.song(folder, int(song[1])))
        elif play:
            self.file(self.play(folder, int(play[1]), float(play[2]), float(play[3])))
        else:
            self.send_error(404)

    @staticmethod
    def listed(folder):
        """What the page in this folder shows."""
        return json.loads(re.search(r'const D=(.*?),\$=i=>', (folder / 'pick.html').read_text(encoding='utf-8'))[1])

    def play(self, folder, n, start, long):
        """A small copy of part of video n in the page's own list, made the first time it is asked for."""
        try:
            d = self.listed(folder)
            path = Path(d['folder']) / d['videos'][n]['file']
            if path.suffix.lower() not in clip.VIDEO or not 0 < long <= 150 or start >= d['videos'][n]['seconds']:
                return None
            home, stat = folder / 'plays', path.stat()
            out = home / (hashlib.sha1(f'{path}|{stat.st_size}|{stat.st_mtime_ns}|{start}|{long}'.encode('utf-8', 'surrogatepass')).hexdigest() + '.mp4')
            with self.pages.one:
                if not out.is_file():
                    home.mkdir(exist_ok=True)
                    for old in sorted(home.glob('*.mp4'), key=lambda p: p.stat().st_mtime)[:-40]:
                        try:
                            old.unlink()
                        except OSError:             # it is being played
                            pass
                    clip.preview(path, start, long, out)
            return out
        except (OSError, ValueError, TypeError, LookupError, clip.Problem):
            return None

    def song(self, folder, n):
        """Song n in the page's own list, and nothing else on the computer."""
        try:
            path = Path(self.listed(folder)['songs'][n]['path'])
            return path if path.suffix.lower() in SOUND else None
        except (OSError, ValueError, TypeError, LookupError):
            return None

    def file(self, path):
        try:
            f = open(path, 'rb')
        except (OSError, TypeError):
            self.send_error(404)
            return
        with f:
            size = os.fstat(f.fileno()).st_size
            first, last, part = 0, size - 1, re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
            if part and (part[1] or part[2]):       # Safari only plays sound that can be asked for in parts
                if part[1]:
                    first, last = int(part[1]), min(last, int(part[2] or last))
                else:
                    first = max(0, size - int(part[2]))
                if first > last:
                    self.start(416, 'text/plain', 0, Content_Range=f'bytes */{size}')
                    return
            else:
                part = None
            kind = 'text/html; charset=utf-8' if path.suffix == '.html' else mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
            more = {'Content_Range': f'bytes {first}-{last}/{size}'} if part else {}
            self.start(206 if part else 200, kind, last - first + 1, Accept_Ranges='bytes', **more)
            f.seek(first)
            left = last - first + 1
            try:
                while left > 0 and (block := f.read(min(left, 1 << 16))):
                    self.wfile.write(block)
                    left -= len(block)
            except OSError:                         # the browser had enough
                self.close_connection = True

    def do_POST(self):
        got = self.where()
        if not got:
            return
        long = self.headers.get('Content-Length', '')
        if got[1] not in ('build', 'share') or self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}' or not long.isdecimal() or int(long) > 5e6:
            self.send_error(403)
            return
        try:
            details = json.loads(self.rfile.read(int(long)))
            assert isinstance(details, dict)
        except (ValueError, AssertionError):
            self.send_error(400)
            return
        self.reply(self.pages.ask(got[1], details))
