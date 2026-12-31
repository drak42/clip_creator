"""Opening photos, and laying them out to fill a video frame. The photos themselves are only read."""
import io, warnings
from functools import lru_cache
from pathlib import Path

KINDS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif'}
GROW = 1.08                 # how far the slow zoom moves in


class Unreadable(Exception):
    pass


def is_photo(path):
    return Path(path).suffix.lower() in KINDS


@lru_cache(1)
def heic():
    """True if iPhone HEIC photos can be opened, which takes one more part."""
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        return True
    except ImportError:
        return False


def opened(path):
    from PIL import Image
    path = Path(path)
    if path.suffix.lower() in ('.heic', '.heif') and not heic():
        raise Unreadable(f'{path.name} is a HEIC photo, which needs one more part. Run the set-up again, or send it as a JPG.')
    Image.init()
    Image.MAX_IMAGE_PIXELS = 125_000_000            # twice this is refused, so a tiny file can't unpack to something huge
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', Image.DecompressionBombWarning)
            return Image.open(path, formats=[k for k in ('JPEG', 'PNG', 'WEBP', 'HEIF') if k in Image.OPEN])
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise Unreadable(f'{path.name} can\'t be read as a photo.')


def load(path, box):
    """The photo the right way up, in ordinary colours, and at least big enough to fit inside box."""
    from PIL import Image, ImageCms, ImageOps
    with opened(path) as im:
        try:
            w, h = im.size[::-1] if im.getexif().get(274, 1) in (5, 6, 7, 8) else im.size
            r = min(1, 1.1 * min(box[0] / w, box[1] / h))
            im.draft('RGB', (max(1, int(im.width * r)), max(1, int(im.height * r))))        # large JPGs open much faster
            im = ImageOps.exif_transpose(im)
            if im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info:
                im = im.convert('RGBA')
                im = Image.alpha_composite(Image.new('RGBA', im.size, (20, 24, 29, 255)), im).convert('RGB')
            elif im.info.get('icc_profile') and im.mode == 'RGB':       # iPhones and good cameras use wider colours
                try:
                    im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(im.info['icc_profile'])),
                                                   ImageCms.createProfile('sRGB'), outputMode='RGB')
                except (ImageCms.PyCMSError, OSError, ValueError):
                    pass
            return im.convert('RGB')
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise Unreadable(f'{Path(path).name} is damaged, or not all of it is there.')


def frame(path, out, size, zoom, side='whole'):
    """Save the photo as a full video frame. Photos of another shape sit over a blurred copy of themselves,
    unless side says which part to keep: left, middle or right. Then they fill the frame."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    W, H = size
    im = load(path, size if side == 'whole' else (2 * max(size),) * 2)
    if side != 'whole':
        full = ImageOps.fit(im, size, Image.LANCZOS, centering=({'left': 0, 'middle': .5, 'right': 1}[side], .5))
    elif .93 < im.width / im.height / (W / H) < 1.08:
        full = ImageOps.fit(im, size, Image.LANCZOS)
    else:
        small = ImageOps.fit(im, (W // 8, H // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(H / 8 / 22))
        full = ImageEnhance.Brightness(small.resize(size, Image.BICUBIC)).enhance(.5)
        room = GROW if zoom else 1                  # so the whole photo is still in view when the zoom ends
        im = ImageOps.contain(im, (int(W / room), int(H / room)), Image.LANCZOS)
        full.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
    full.save(out, compress_level=1)


def details(path):
    """(when it was taken, as text, and its GPS details) from what the camera saved."""
    with opened(path) as im:
        try:
            e = im.getexif()
            x = e.get_ifd(0x8769)
            return x.get(0x9003) or x.get(0x9004) or '', dict(e.get_ifd(0x8825))
        except Exception:                           # made by all sorts of cameras and apps, and never worth stopping for
            return '', {}
