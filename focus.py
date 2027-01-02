"""Finds the pictures that best match some words, such as "rc cars" or "horses".

Two free models do the looking, on this computer. Pictures are never sent anywhere.
- YOLOX (Apache 2.0) finds 80 everyday things, such as people, horses and dogs, even when they are small.
  https://huggingface.co/opencv/object_detection_yolox
- CLIP by OpenAI (MIT) judges any other words, such as "rc cars", by the picture as a whole.
  https://huggingface.co/Xenova/clip-vit-base-patch32
"""
import hashlib, json, os, re, ssl, urllib.request
from pathlib import Path

HOME = Path(__file__).resolve().parent / 'models'
CLIP = 'https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/'
YOLO = 'https://huggingface.co/opencv/object_detection_yolox/resolve/78c368f74ce73ee28fc7a1be418a598c71b58b52/'
FILES = {       # name: (address, SHA-256, MB). The files are checked, so a changed or damaged download is never used.
    'yolox.onnx': (YOLO + 'object_detection_yolox_2022nov.onnx', 'c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063', 36),
    'vision_model.onnx': (CLIP + 'onnx/vision_model.onnx', 'fd6e1402a588279d1723c7534d4bcba5bc0b14b47dfab0e46f8c47b8270d7d40', 352),
    'text_model.onnx': (CLIP + 'onnx/text_model.onnx', '3f6571f5bad13a97c469c1622e1cfc4d9aef78b79fdbfcff804ca357bfada8cc', 254),
    'tokenizer.json': (CLIP + 'tokenizer.json', 'f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd', 2),
}
THINGS = """person,bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,stop sign,parking meter,bench,bird,cat,dog,
horse,sheep,cow,elephant,bear,zebra,giraffe,backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,baseball bat,
baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,bowl,banana,apple,sandwich,orange,broccoli,
carrot,hot dog,pizza,donut,cake,chair,couch,potted plant,bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,cell phone,microwave,
oven,toaster,sink,refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush""".replace('\n', '').split(',')
OTHER = ['a photo', 'a photo of trees and plants', 'a photo of the ground', 'a photo of water', 'a photo of the sky',
         'a photo of a building', 'a blurry photo', 'a photo of an empty path', 'a photo from inside a car',
         'a photo of a car mirror', 'a photo of a road', 'a photo of a room', 'a photo of grass']      # what else it might be
_models = {}


class Unavailable(Exception):
    pass


def words(text):
    """'rc cars, horses' to ['rc cars', 'horses']"""
    return [w.strip() for w in text.split(',') if w.strip()]


def everyday(word):
    """The number YOLOX knows this word by, or None."""
    w = re.sub(r'^(a|an|the) ', '', word.lower().strip())
    w = {'people': 'person', 'bike': 'bicycle', 'bikes': 'bicycle', 'motorbike': 'motorcycle', 'motorbikes': 'motorcycle',
         'aeroplane': 'airplane', 'aeroplanes': 'airplane', 'plane': 'airplane', 'planes': 'airplane', 'lorry': 'truck',
         'lorries': 'truck', 'buses': 'bus', 'ball': 'sports ball', 'football': 'sports ball'}.get(w, w)
    return next((i for i, n in enumerate(THINGS) if w in (n, n + 's')), None)


def fetch(names=None):
    """Download the models that are needed and not here yet."""
    import certifi
    HOME.mkdir(exist_ok=True)
    safe = ssl.create_default_context(cafile=certifi.where())
    for name in names or FILES:
        address, want, size = FILES[name]
        final = HOME / name
        if final.is_file():
            continue
        print(f'Downloading {name} ({size} MB, once only)...', flush=True)
        part, seen = final.with_suffix('.part'), hashlib.sha256()
        try:
            with urllib.request.urlopen(address, timeout=60, context=safe) as r, open(part, 'wb') as f:
                while block := r.read(1 << 20):
                    f.write(block)
                    seen.update(block)
        except OSError as e:
            part.unlink(missing_ok=True)
            raise Unavailable(f'The picture-recognition model could not be downloaded: {e}')
        if seen.hexdigest() != want:
            part.unlink()
            raise Unavailable(f'{name} did not arrive intact, so it was not used. Try again.')
        part.replace(final)


def load(path):
    import cv2, numpy as np
    return cv2.imdecode(np.fromfile(str(path), dtype='u1'), cv2.IMREAD_COLOR)       # copes with accents in names on Windows


class Splitter:
    """Turns words into the numbers CLIP knows them by (byte pair encoding)."""
    def __init__(self, path):
        m = json.loads(Path(path).read_text(encoding='utf-8'))['model']
        self.ids = m['vocab']
        self.rank = {tuple(x.split(' ') if isinstance(x, str) else x): i for i, x in enumerate(m['merges'])}
        keep = [*range(33, 127), *range(161, 173), *range(174, 256)]
        rest = [b for b in range(256) if b not in keep]
        self.letter = {**{b: chr(b) for b in keep}, **{b: chr(256 + i) for i, b in enumerate(rest)}}

    def __call__(self, text):
        out = [49406]
        for w in re.findall(r"'s|'t|'re|'ve|'m|'ll|'d|[^\W\d_]+|\d|(?:[^\s\w]|_)+", text.lower()):
            c = [self.letter[b] for b in w.encode('utf-8')]
            c[-1] += '</w>'
            while len(c) > 1:
                i = min(range(len(c) - 1), key=lambda i: self.rank.get((c[i], c[i + 1]), 1e9))
                if (c[i], c[i + 1]) not in self.rank:
                    break
                c[i:i + 2] = [c[i] + c[i + 1]]
            out += [self.ids[x] for x in c]
        return out[:76] + [49407]


class Finder:
    """YOLOX: how sure it is that a thing is somewhere in the picture."""
    name = 'things'

    def __init__(self):
        import cv2, numpy as np
        self.cv2, self.np = cv2, np
        fetch(['yolox.onnx'])
        self.net = cv2.dnn.readNetFromONNX(str(HOME / 'yolox.onnx'))

    def look(self, a):
        """How sure it is of each of the 80 things."""
        h, w = a.shape[:2]
        r = 640 / max(h, w)
        a = self.cv2.resize(a, (round(w * r), round(h * r)))
        box = self.np.full((640, 640, 3), 114, 'f4')
        box[:a.shape[0], :a.shape[1]] = a[:, :, ::-1]
        self.net.setInput(box.transpose(2, 0, 1)[None])
        o = self.net.forward().reshape(-1, 5 + len(THINGS))
        return (o[:, 4:5] * o[:, 5:]).max(0)

    def score(self, seen, wanted):
        return float(seen[wanted].max())


class Judge:
    """CLIP: how well some words describe the picture, or part of it."""
    name = 'views'

    def __init__(self):
        import cv2, numpy as np
        self.cv2, self.np = cv2, np
        fetch(['vision_model.onnx', 'text_model.onnx', 'tokenizer.json'])
        self.see = cv2.dnn.readNetFromONNX(str(HOME / 'vision_model.onnx'))
        self.read = cv2.dnn.readNetFromONNX(str(HOME / 'text_model.onnx'))
        self.split = Splitter(HOME / 'tokenizer.json')
        self.other = np.array([self.text(t) for t in OTHER])

    def unit(self, v):
        return v / self.np.linalg.norm(v)

    def text(self, t):
        self.read.setInput(self.np.array([self.split(t)], dtype='i8'), 'input_ids')
        return self.unit(self.read.forward()[0].copy())

    def picture(self, a):
        np = self.np
        a = self.cv2.resize(a, (224, 224), interpolation=self.cv2.INTER_AREA if a.shape[0] > 224 else self.cv2.INTER_CUBIC)
        a = (a[:, :, ::-1] / 255 - [.48145466, .4578275, .40821073]) / [.26862954, .26130258, .27577711]
        self.see.setInput(a.transpose(2, 0, 1)[None].astype('f4'))
        return self.unit(self.see.forward()[0].copy())

    def wanted(self, word):
        """The word, and what else it might be: everything in OTHER that isn't the same thing, such as "the ground"."""
        t = self.unit(sum(self.text(p.format(word)) for p in ('a photo of {}', 'a close-up photo of {}', 'a photo of {} in the distance')))
        return t, self.other[self.other @ self.text(f'a photo of {word}') < .93]

    def look(self, a):
        """The picture as CLIP sees it: the whole of it, then parts."""
        h, w = a.shape[:2]
        n = min(h, w)                                   # the whole picture, then a closer look at each part of it
        views = [a] + [a[y:y + n, x:x + n] for y, x in {(0, 0), ((h - n) // 2, (w - n) // 2), (h - n, w - n)}]
        return self.np.array([self.picture(x) for x in views], 'f4')

    def score(self, v, wanted):
        np = self.np
        best = max(float((1 / (1 + np.exp(100 * v @ other.T).sum(1) / np.exp(100 * v @ t))).max()) for t, other in wanted)
        # CLIP is keen to agree: on real footage wrong matches reached 0.55 and right ones started near 0.8.
        # Put its 0.7 at 0.5, so that 0.5 means "probably there" for both models.
        return best / 1.4 if best < 0.7 else 0.5 + (best - 0.7) / 0.6


def seen(model, path):
    """What a model sees in a picture. It is kept next to the picture, as looking is slow and checking other words is quick."""
    import numpy as np
    kept = Path(path).with_suffix(f'.{model.name}.npy')
    try:
        return np.load(kept)
    except (OSError, ValueError, EOFError):
        found, part = model.look(load(path)), kept.with_suffix(f'.{os.getpid()}.part')
    try:
        with open(part, 'wb') as f:
            np.save(f, found)
        part.replace(kept)
    except OSError:                                     # nowhere to keep it
        part.unlink(missing_ok=True)
    return found


def scores(paths, text, keep=lambda i, score: None):
    """Rate each picture from 0 to 1 for how well it matches any of the words. keep() is given each one as it is found."""
    try:
        import cv2, certifi      # noqa: F401
    except ImportError:
        raise Unavailable('Focus and avoid need one more set-up step: python -m pip install -r requirements-focus.txt')
    known = [everyday(w) for w in words(text)]
    jobs = []
    if any(k is not None for k in known):
        m = _models['finder'] = _models.get('finder') or Finder()
        jobs.append((m, [k for k in known if k is not None]))
    if None in known:
        m = _models['judge'] = _models.get('judge') or Judge()
        jobs.append((m, [m.wanted(w) for w, k in zip(words(text), known) if k is None]))
    out = []
    for i, p in enumerate(paths):
        out.append(max(m.score(seen(m, p), wanted) for m, wanted in jobs))
        keep(i, out[-1])
    return out
