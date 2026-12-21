"""Photos and pictures as the website keeps them: always made anew on the server with Pillow.

The browser makes photos smaller before uploading only to save time and data; whatever arrives is decoded, turned the
right way up, scaled to at most 2600 pixels and written again as JPEG without any metadata (no Exif with GPS, no XMP,
IPTC, comments, colour profiles or trailing data). The thumbnail is made here from the large picture, so both always
show the same. Only real pictures are taken (JPEG, PNG, WebP, GIF: checked by decoding, never SVG), with a limit on
pixels against decompression bombs. HEIC (iPhone) is refused with a clear message when this Pillow cannot read it;
iPhones convert to JPEG themselves when the browser asks for a picture.
"""

import base64
import binascii
import io
import re
import threading
import warnings
from dataclasses import dataclass

from PIL import Image, ImageCms, ImageOps

from ..commands import CommandError

MAX_UPLOAD = 6 * 1024 * 1024  # bytes of one picture as sent
MAX_PIXELS = 25_000_000  # a 24 megapixel camera; more is refused before decoding (memory of a small server)
MAX_SIDE = 2600
THUMB_SIDE = 480
QUALITY = 85
FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}
_DATA_URL = re.compile(r"^data:([a-z]+/[a-z0-9.+-]+)?;base64,([A-Za-z0-9+/=]+)$")
_HEIF = (b"ftypheic", b"ftypheix", b"ftyphevc", b"ftypheim", b"ftypheis", b"ftypmif1", b"ftypmsf1", b"ftypavif")


@dataclass(frozen=True)
class Picture:
    data: bytes
    media_type: str
    width: int
    height: int


def raw_from_data_url(value: str, limit: int = MAX_UPLOAD) -> bytes:
    m = _DATA_URL.match(value or "")
    if not m:
        raise CommandError("hp_bad_image", 400)
    if len(m.group(2)) > limit * 4 // 3 + 8:
        raise CommandError("hp_image_too_large", 400, f"{limit // 1024 // 1024} MB")
    try:
        return base64.b64decode(m.group(2), validate=True)
    except binascii.Error as exc:
        raise CommandError("hp_bad_image", 400) from exc


# Decoding a large photo takes a few hundred MB; one at a time keeps a small server alive (uploads are rare).
_DECODING = threading.BoundedSemaphore(1)
_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


def _open(raw: bytes, side: int) -> Image.Image:
    """The picture as 8-bit sRGB, at most `side` pixels on its longer side, the right way up."""
    if raw[4:12] in _HEIF:
        raise CommandError("hp_heic", 400)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(raw))
            if img.format not in FORMATS:
                raise CommandError("hp_bad_image", 400)
            if img.width * img.height > MAX_PIXELS:
                raise CommandError("hp_image_pixels", 400, MAX_PIXELS // 1_000_000)
            if img.format in ("JPEG", "MPO"):
                img.draft("RGB", (side, side))  # JPEG decodes at 1/2, 1/4 or 1/8 directly: far less memory
            img.load()
            icc = img.info.get("icc_profile")
            turned: Image.Image = ImageOps.exif_transpose(img) or img
            if turned.mode in ("I;16", "I;16B", "I;16L", "I"):  # 16-bit greyscale: to 8 bit, not white
                turned = turned.convert("I").point(lambda v: v * (1 / 256)).convert("L")
            if turned.mode in ("RGBA", "LA") or (turned.mode == "P" and "transparency" in turned.info):
                rgba = turned.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))  # transparent parts become white, not black
                flat.paste(rgba, mask=rgba.getchannel("A"))
                turned = flat
            elif turned.mode != "RGB" and not (icc and turned.mode == "CMYK"):
                turned = turned.convert("RGB")
            if icc:  # colours as the camera meant them, in the sRGB every browser assumes
                source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                turned = ImageCms.profileToProfile(turned, source, _SRGB, outputMode="RGB") or turned
            if turned.mode != "RGB":
                turned = turned.convert("RGB")
            turned.thumbnail((side, side), Image.Resampling.LANCZOS)
            return turned
    except CommandError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise CommandError("hp_image_pixels", 400, MAX_PIXELS // 1_000_000) from exc
    except Exception as exc:  # whatever a broken or hostile file makes the decoder raise
        raise CommandError("hp_bad_image", 400) from exc


def _jpeg(img: Image.Image) -> Picture:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=True)  # no exif, icc_profile or comments
    return Picture(buf.getvalue(), "image/jpeg", img.width, img.height)


def web_photo(raw: bytes) -> tuple[Picture, Picture]:
    """The large picture and its thumbnail (made from the large one)."""
    with _DECODING:
        img = _open(raw, MAX_SIDE)
        large = _jpeg(img)
        img.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.Resampling.LANCZOS)
        return large, _jpeg(img)


def picture(raw: bytes, side: int = MAX_SIDE) -> Picture:
    """One picture (an attachment, an exercise's drawing), made anew like a photo, at most `side` pixels."""
    with _DECODING:
        return _jpeg(_open(raw, side))
