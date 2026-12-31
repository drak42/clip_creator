"""Remembers what was found in each video and photo, so looking at the same ones again is quick.

Each one gets a folder in HOME with its small pictures and notes. A file that has changed counts as a new one.
It is safe to delete the whole HOME folder: the next look just takes longer. Nothing here is ever sent anywhere.
"""
import atexit, hashlib, json, os, re, shutil, tempfile, time
from pathlib import Path

HOME = Path(os.environ.get('CLIP_CREATOR_REMEMBERED') or Path(__file__).resolve().parent / 'remembered')
MOST = 2e9                  # bytes; past this, what was used longest ago goes first
VERSION = 1                 # raise this if pictures or scores are worked out differently
_known, _began = {}, time.time()


class Known:
    def __init__(self, path, stat):
        self.path, self.size = Path(path), stat.st_size
        self.dir = HOME / hashlib.sha1(f'{VERSION}|{path}|{stat.st_size}|{stat.st_mtime_ns}'.encode('utf-8', 'surrogatepass')).hexdigest()
        self.dir.mkdir(parents=True, exist_ok=True)
        os.utime(self.dir)                              # says when it was last used
        try:
            self.notes = json.loads((self.dir / 'notes.json').read_text(encoding='utf-8'))
            assert isinstance(self.notes, dict)
        except (OSError, ValueError, AssertionError):
            self.notes = {}

    def get(self, name, find):
        """The note with this name, found out and kept if it is not there yet."""
        if name not in self.notes:
            self.notes[name] = find()
            self.save()
        return self.notes[name]

    def save(self):
        part = self.dir / f'notes.{os.getpid()}.part'
        part.write_text(json.dumps(self.notes), encoding='utf-8')
        part.replace(self.dir / 'notes.json')


def known(path):
    global HOME
    stat = os.stat(path)
    key = (str(HOME), str(path), stat.st_size, stat.st_mtime_ns)
    if key not in _known:
        try:
            _known[key] = Known(path, stat)
        except OSError:                                 # nowhere to keep it: remember for this run only
            HOME = Path(tempfile.mkdtemp(prefix='clip_creator_'))
            atexit.register(shutil.rmtree, HOME, True)
            return known(path)
    return _known[key]


def whole(path):
    """A number that is the same only for exact copies."""
    seen = hashlib.sha256()
    with open(path, 'rb') as f:
        while block := f.read(1 << 20):
            seen.update(block)
    return seen.hexdigest()


def no_repeats(files):
    """Leave out exact copies. Returns (those to use, the copies). Only files of the same size need reading."""
    same, use, copies = {}, [], []
    for f in files:
        same.setdefault(known(f).size, []).append(f)
    found = set()
    for f in files:
        k = known(f)
        if len(same[k.size]) > 1:
            mark = k.get('whole', lambda: whole(f))
            if mark in found:
                copies.append(f)
                continue
            found.add(mark)
        use.append(f)
    return use, copies


def tidy():
    """Forget what was used longest ago, once there is a lot. Never anything used in this run."""
    if not HOME.is_dir():
        return
    old, total = [], 0
    for d in HOME.iterdir():
        if d.is_dir() and not d.is_symlink() and re.fullmatch(r'[0-9a-f]{40}', d.name):
            try:
                size, used = sum(p.stat().st_size for p in d.iterdir()), d.stat().st_mtime
            except OSError:
                continue
            total += size
            if used < _began - 60:
                old.append((used, size, d))
    for _, size, d in sorted(old, key=lambda x: x[0]):
        if total <= MOST:
            break
        shutil.rmtree(d, ignore_errors=True)
        total -= size
