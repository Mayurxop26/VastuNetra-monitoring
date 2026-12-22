"""Image validation, EXIF extraction and thumbnail creation (Pillow).

The original bytes are never modified: they are hashed and stored exactly as
uploaded so Module 5 (authenticity) can analyse the real file.
"""
import hashlib
import io
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePath

from flask import current_app
from PIL import ExifTags, Image, ImageOps, TiffImagePlugin, UnidentifiedImageError
from werkzeug.utils import secure_filename

from ..errors import APIError

# Real (detected) format -> allowed file extensions and MIME type.
FORMATS = {
    "JPEG": {"exts": {"jpg", "jpeg"}, "mime": "image/jpeg"},
    "PNG": {"exts": {"png"}, "mime": "image/png"},
    "WEBP": {"exts": {"webp"}, "mime": "image/webp"},
}
ALLOWED_EXTENSIONS = {ext for f in FORMATS.values() for ext in f["exts"]}

EXIF_DATE_FORMAT = "%Y:%m:%d %H:%M:%S"
MAX_RAW_VALUE_BYTES = 256  # larger binary EXIF values (e.g. MakerNote) are summarised, not stored


@dataclass
class ProcessedImage:
    data: bytes
    ext: str
    mime_type: str
    sha256: str
    width: int
    height: int
    exif: dict
    captured_at: datetime | None
    thumbnail: bytes
    original_filename: str | None
    warnings: list[str] = field(default_factory=list)


def _fail(field_name: str, code: str, message: str, status: int = 422):
    raise APIError(message, code=code, status=status, details={field_name: [message]})


# ------------------------------------------------------------------ EXIF ----


def _json_safe(value):
    """Convert EXIF values (IFDRational, bytes, tuples...) into JSON-serialisable data."""
    if isinstance(value, TiffImagePlugin.IFDRational):
        try:
            return float(value)
        except (ZeroDivisionError, ValueError):
            return None
    if isinstance(value, bytes):
        if len(value) > MAX_RAW_VALUE_BYTES:
            return f"<{len(value)} bytes omitted>"
        try:
            return value.decode("utf-8").strip("\x00").strip()
        except UnicodeDecodeError:
            return value.hex()
    if isinstance(value, str):
        return value.strip("\x00").strip()
    if isinstance(value, (tuple, list)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def _named(ifd: dict, names: dict) -> dict:
    return {names.get(tag, str(tag)): _json_safe(val) for tag, val in ifd.items()}


def _gps_to_decimal(dms, ref) -> float | None:
    try:
        deg, minutes, seconds = (float(x) for x in dms)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    value = deg + minutes / 60 + seconds / 3600
    if isinstance(ref, bytes):
        ref = ref.decode(errors="ignore")
    if str(ref).strip().upper() in ("S", "W"):
        value = -value
    return round(value, 7)


def _parse_exif_datetime(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip("\x00").strip(), EXIF_DATE_FORMAT)
    except ValueError:
        return None


def extract_exif(img: Image.Image) -> tuple[dict, datetime | None]:
    """Return (exif_json, captured_at). Missing values stay None - never guessed."""
    exif = img.getexif()
    base = _named(exif, ExifTags.TAGS)
    exif_ifd = _named(exif.get_ifd(ExifTags.IFD.Exif), ExifTags.TAGS)
    gps_raw = exif.get_ifd(ExifTags.IFD.GPSInfo)
    gps_named = _named(gps_raw, ExifTags.GPSTAGS)

    captured_raw = exif_ifd.get("DateTimeOriginal") or exif_ifd.get("DateTimeDigitized") or base.get("DateTime")
    captured_at = _parse_exif_datetime(captured_raw)

    gps = None
    if gps_raw:
        lat = _gps_to_decimal(gps_raw.get(2), gps_raw.get(1))
        lon = _gps_to_decimal(gps_raw.get(4), gps_raw.get(3))
        alt = gps_raw.get(6)
        if lat is not None and lon is not None:
            altitude = _json_safe(alt) if alt is not None else None
            if altitude is not None and gps_raw.get(5) in (1, b"\x01"):
                altitude = -altitude
            gps = {"latitude": lat, "longitude": lon, "altitude_m": altitude}

    # Non-EXIF metadata, e.g. PNG text chunks (some AI generators write prompts here).
    info = {
        str(k): _json_safe(v)
        for k, v in img.info.items()
        if k not in ("exif", "icc_profile", "xmp", "XML:com.adobe.xmp")
    }

    data = {
        "has_exif": bool(exif),
        "captured_at": captured_at.isoformat() if captured_at else None,
        "captured_at_source": "exif" if captured_at else None,
        "offset_time": exif_ifd.get("OffsetTimeOriginal") or exif_ifd.get("OffsetTime"),
        "camera_make": base.get("Make") or None,
        "camera_model": base.get("Model") or None,
        "lens_model": exif_ifd.get("LensModel") or None,
        "software": base.get("Software") or None,
        "orientation": base.get("Orientation"),
        "gps": gps,
        "has_icc_profile": "icc_profile" in img.info,
        "has_xmp": "xmp" in img.info or "XML:com.adobe.xmp" in img.info,
        "format_info": info,
        "raw": {"base": base, "exif": exif_ifd, "gps": gps_named},
    }
    return data, captured_at


# ------------------------------------------------------------ validation ----

GPS_REQUIRED_MESSAGE = ("This photo has no location (GPS). Turn on location in your phone camera, take the photo "
                        "again and upload the original file (not a screenshot or a WhatsApp copy).")


def has_location(exif: dict) -> bool:
    """True when the EXIF carries usable GPS coordinates. 0,0 is what some phones write without a fix."""
    gps = exif.get("gps") or {}
    lat, lon = gps.get("latitude"), gps.get("longitude")
    if lat is None or lon is None:
        return False
    if abs(lat) > 90 or abs(lon) > 180:
        return False
    return not (abs(lat) < 1e-6 and abs(lon) < 1e-6)



def _read_upload(file_storage, field_name: str) -> bytes:
    max_bytes = current_app.config["MAX_IMAGE_BYTES"]
    data = file_storage.stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        _fail(field_name, "FILE_TOO_LARGE",
              f"File is larger than the {max_bytes // (1024 * 1024)} MB limit.", status=413)
    if not data:
        _fail(field_name, "INVALID_IMAGE", "The file is empty.")
    return data


def _open_image(data: bytes, field_name: str) -> Image.Image:
    max_pixels = current_app.config["MAX_IMAGE_PIXELS"]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            if img.width * img.height > max_pixels:
                _fail(field_name, "IMAGE_TOO_LARGE", f"Image exceeds the {max_pixels // 1_000_000} megapixel limit.")
            img.verify()                       # structural check
            img = Image.open(io.BytesIO(data))
            img.load()                         # full decode: catches truncated/corrupt data
    except APIError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        _fail(field_name, "INVALID_IMAGE", "The file is not a valid or complete image.")
    return img


def make_thumbnail(img: Image.Image) -> bytes:
    size = current_app.config["THUMBNAIL_SIZE"]
    thumb = ImageOps.exif_transpose(img.copy())   # show phone photos upright
    if thumb.mode in ("RGBA", "LA", "P"):
        thumb = thumb.convert("RGBA")
        background = Image.new("RGB", thumb.size, (255, 255, 255))
        background.paste(thumb, mask=thumb.split()[-1])
        thumb = background
    elif thumb.mode != "RGB":
        thumb = thumb.convert("RGB")
    thumb.thumbnail((size, size))
    out = io.BytesIO()
    thumb.save(out, format="JPEG", quality=82, optimize=True)
    return out.getvalue()


def process_upload(file_storage, field_name: str) -> ProcessedImage:
    """Validate an uploaded file and prepare everything needed to store it."""
    filename = file_storage.filename or ""
    ext = PurePath(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        _fail(field_name, "UNSUPPORTED_FILE_TYPE",
              f"Only {', '.join(sorted(ALLOWED_EXTENSIONS))} files are allowed.")

    data = _read_upload(file_storage, field_name)
    img = _open_image(data, field_name)

    fmt = FORMATS.get(img.format or "")
    if fmt is None:
        _fail(field_name, "UNSUPPORTED_FILE_TYPE", "Only JPEG, PNG and WEBP images are allowed.")
    if ext not in fmt["exts"]:
        _fail(field_name, "INVALID_IMAGE",
              f"File extension .{ext} does not match its real format ({img.format}).")

    min_long = current_app.config["MIN_IMAGE_LONG_SIDE"]
    min_short = current_app.config["MIN_IMAGE_SHORT_SIDE"]
    long_side, short_side = max(img.size), min(img.size)
    if long_side < min_long or short_side < min_short:
        _fail(field_name, "IMAGE_TOO_SMALL",
              f"Image is {img.width}x{img.height}; minimum is {min_long}x{min_short}.")

    exif, captured_at = extract_exif(img)
    exif["image_width"], exif["image_height"], exif["format"] = img.width, img.height, img.format

    if current_app.config.get("REQUIRE_PHOTO_GPS", True) and not has_location(exif):
        _fail(field_name, "GPS_REQUIRED", GPS_REQUIRED_MESSAGE)

    warnings_list = []
    if not exif["has_exif"]:
        warnings_list.append(f"{field_name}: no EXIF metadata (capture time, camera, GPS unknown).")
    elif captured_at is None:
        warnings_list.append(f"{field_name}: EXIF has no capture time.")

    original = secure_filename(filename)[:255] or None
    return ProcessedImage(
        data=data,
        ext="jpg" if ext == "jpeg" else ext,
        mime_type=fmt["mime"],
        sha256=hashlib.sha256(data).hexdigest(),
        width=img.width,
        height=img.height,
        exif=exif,
        captured_at=captured_at,
        thumbnail=make_thumbnail(img),
        original_filename=original,
        warnings=warnings_list,
    )
