"""Metadata signals: EXIF, XMP, PNG text chunks, embedded EXIF thumbnail, times and GPS.

Everything is read directly from the original bytes (the backend stores them unmodified).
"""
import io
import math
import re
import struct
from datetime import datetime, timedelta

import numpy as np
from PIL import ExifTags, Image

from .signals import AuthenticityContext, clear, error, not_applicable, triggered

FAMILY = "metadata"

# Text markers written by AI image generators / content-credential tools.
AI_PNG_KEYS = {"parameters", "prompt", "workflow", "dream", "sd-metadata", "invokeai_metadata", "negative_prompt"}
AI_SOFTWARE = re.compile(r"midjourney|dall[\s·\-]?e|firefly|stable[\s\-]?diffusion|novelai|imagen|openai|chatgpt|"
                         r"gemini|leonardo\.ai|comfyui|automatic1111|flux|ideogram|dreamstudio", re.I)
AI_SOURCE_TYPES = ("trainedalgorithmicmedia", "compositewithtrainedalgorithmicmedia", "algorithmicmedia")
HEAVY_EDITORS = re.compile(r"photoshop|gimp|affinity|paint\.net|pixlr|picsart|canva|facetune|meitu|remini|"
                           r"fotor|photopea|inpaint|faceapp|photoroom", re.I)
LIGHT_EDITORS = re.compile(r"lightroom|snapseed|vsco|photodirector|google photos|picasa|windows photo|"
                           r"photos [0-9]|capture one|darktable|rawtherapee", re.I)


# ------------------------------------------------------------------ parsing ----

def _xmp(data: bytes) -> str:
    start = data.find(b"<x:xmpmeta")
    if start < 0:
        return ""
    end = data.find(b"</x:xmpmeta>", start)
    return data[start: end + 12 if end > 0 else start + 65536].decode("utf-8", "replace")


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip()[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def _offset(value) -> timedelta | None:
    m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", str(value or "").strip())
    if not m:
        return None
    sign = 1 if m.group(1) == "+" else -1
    return sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3)))


def _gps(gps_ifd) -> tuple[float, float] | None:
    def dec(dms, ref):
        try:
            d, m, s = (float(x) for x in dms)
        except (TypeError, ValueError):
            return None
        v = d + m / 60 + s / 3600
        return -v if str(ref).upper() in ("S", "W") else v

    if not gps_ifd:
        return None
    lat, lon = dec(gps_ifd.get(2), gps_ifd.get(1)), dec(gps_ifd.get(4), gps_ifd.get(3))
    if lat is None or lon is None or (lat == 0 and lon == 0):
        return None
    return lat, lon


def exif_thumbnail(data: bytes) -> bytes | None:
    """Embedded JPEG thumbnail from IFD1 of the EXIF block (own parser, no extra library)."""
    i = 2
    while i + 4 <= len(data) and data[:2] == b"\xff\xd8":
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker in (0xD9, 0xDA):
            return None
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\x00\x00":
            tiff = data[i + 10:i + 2 + length]
            return _thumb_from_tiff(tiff)
        i += 2 + length
    return None


def _thumb_from_tiff(tiff: bytes) -> bytes | None:
    if len(tiff) < 8:
        return None
    end = "<" if tiff[:2] == b"II" else ">" if tiff[:2] == b"MM" else None
    if end is None:
        return None
    ifd0 = struct.unpack(end + "I", tiff[4:8])[0]
    if ifd0 + 2 > len(tiff):
        return None
    n = struct.unpack(end + "H", tiff[ifd0:ifd0 + 2])[0]
    nxt_pos = ifd0 + 2 + 12 * n
    if nxt_pos + 4 > len(tiff):
        return None
    ifd1 = struct.unpack(end + "I", tiff[nxt_pos:nxt_pos + 4])[0]
    if not ifd1 or ifd1 + 2 > len(tiff):
        return None
    n1 = struct.unpack(end + "H", tiff[ifd1:ifd1 + 2])[0]
    off = size = None
    for k in range(n1):
        e = ifd1 + 2 + 12 * k
        if e + 12 > len(tiff):
            break
        tag, typ, _count = struct.unpack(end + "HHI", tiff[e:e + 8])
        val = struct.unpack(end + ("I" if typ == 4 else "H"), tiff[e + 8:e + (12 if typ == 4 else 10)])[0]
        if tag == 0x0201:
            off = val
        elif tag == 0x0202:
            size = val
    if off is None or not size or off + size > len(tiff):
        return None
    thumb = tiff[off:off + size]
    return thumb if thumb[:2] == b"\xff\xd8" else None


def read_metadata(data: bytes) -> dict:
    with Image.open(io.BytesIO(data)) as img:
        fmt = img.format
        exif = img.getexif()
        base = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
        sub = {ExifTags.TAGS.get(k, k): v for k, v in exif.get_ifd(ExifTags.IFD.Exif).items()}
        gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
        png_text = {str(k).lower(): str(v)[:500] for k, v in (getattr(img, "text", None) or {}).items()}
        size = img.size
    xmp = _xmp(data)
    creator_tool = re.search(r'CreatorTool[=>"\s]+([^"<]+)', xmp)
    return {
        "format": fmt,
        "size": size,
        "has_exif": bool(base or sub),
        "make": base.get("Make"),
        "model": base.get("Model"),
        "software": " | ".join(str(s) for s in (base.get("Software"), base.get("ProcessingSoftware"),
                                                creator_tool.group(1) if creator_tool else None) if s),
        "datetime": _parse_dt(base.get("DateTime")),
        "datetime_original": _parse_dt(sub.get("DateTimeOriginal")),
        "offset_original": _offset(sub.get("OffsetTimeOriginal") or sub.get("OffsetTime")),
        "gps": _gps(gps_ifd),
        "png_text_keys": sorted(png_text),
        "png_text": png_text,
        "xmp": xmp,
        "has_c2pa": b"c2pa" in data[:2_000_000],
    }


# ------------------------------------------------------------------ signals ----

def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def ai_generator_marker(md: dict):
    key, label, w = "ai_generator_metadata", "AI-generator metadata", 0.95
    found = []
    ai_keys = sorted(set(md["png_text_keys"]) & AI_PNG_KEYS)
    if ai_keys:
        found.append(f"PNG text fields {ai_keys} (written by image generators)")
    if md["software"] and AI_SOFTWARE.search(md["software"]):
        found.append(f"software tag '{md['software']}'")
    xl = md["xmp"].lower()
    src = [t for t in AI_SOURCE_TYPES if t in xl]
    if src:
        found.append(f"XMP/IPTC digital source type '{src[0]}'")
    # Note: a C2PA manifest on its own is NOT an AI marker (phones also sign real photos);
    # only the declared AI digital-source type above counts.
    if found:
        return triggered(key, FAMILY, label, w, 1.0, "The file declares it was made by an AI generator: "
                         + "; ".join(found) + ".", {"markers": found}, strong=True)
    return clear(key, FAMILY, label, w, "No AI-generator markers in the metadata.")


def editing_software(md: dict):
    key, label, w = "editing_software", "Editing software tag", 0.5
    sw = md["software"]
    if not sw:
        return not_applicable(key, FAMILY, label, w, "No software tag in the file.")
    if HEAVY_EDITORS.search(sw):
        return triggered(key, FAMILY, label, w, 1.0, f"Saved by image-editing software: '{sw}'.", {"software": sw})
    if LIGHT_EDITORS.search(sw):
        return triggered(key, FAMILY, label, w, 0.6,
                         f"Processed by photo-adjustment software: '{sw}' (often harmless, e.g. cropping).",
                         {"software": sw})
    return clear(key, FAMILY, label, w, f"Software tag '{sw}' is not a known editor (camera/phone firmware).",
                 {"software": sw})


def modified_vs_captured(md: dict):
    key, label, w = "modified_after_capture", "Modified after capture", 0.3
    dt, dto = md["datetime"], md["datetime_original"]
    if not dt or not dto:
        return not_applicable(key, FAMILY, label, w, "File does not have both capture and modification times.")
    diff = abs((dt - dto).total_seconds())
    ev = {"datetime_original": dto.isoformat(), "datetime": dt.isoformat(), "difference_seconds": diff}
    if diff <= 60:
        return clear(key, FAMILY, label, w, "Modification time matches the capture time.", ev)
    strength = 1.0 if diff >= 86400 else 0.5
    return triggered(key, FAMILY, label, w, strength,
                     f"File was modified {timedelta(seconds=int(diff))} after it was captured.", ev)


def thumbnail_mismatch(data: bytes, md: dict):
    key, label, w = "exif_thumbnail_mismatch", "EXIF thumbnail mismatch", 0.6
    if md["format"] != "JPEG":
        return not_applicable(key, FAMILY, label, w, "Only JPEG files carry an EXIF thumbnail.")
    thumb = exif_thumbnail(data)
    if not thumb:
        return not_applicable(key, FAMILY, label, w, "No embedded EXIF thumbnail.")
    with Image.open(io.BytesIO(thumb)) as t:
        t_arr = np.asarray(t.convert("L"), np.float32)
    with Image.open(io.BytesIO(data)) as img:
        main = img.convert("L")
        th, tw = t_arr.shape
        scale = min(tw / main.width, th / main.height)
        w2, h2 = max(1, round(main.width * scale)), max(1, round(main.height * scale))
        small = np.asarray(main.resize((w2, h2), Image.BILINEAR), np.float32)
    x0, y0 = (tw - w2) // 2, (th - h2) // 2          # thumbnails may be letterboxed
    crop = t_arr[y0:y0 + h2, x0:x0 + w2]
    if crop.shape != small.shape or crop.size < 100:
        return not_applicable(key, FAMILY, label, w, "Thumbnail size could not be matched to the image.")
    corr = float(np.corrcoef(crop.ravel(), small.ravel())[0, 1]) if crop.std() > 1 and small.std() > 1 else 1.0
    mad = float(np.abs(crop - small).mean())
    ev = {"thumbnail_size": [tw, th], "correlation": corr, "mean_abs_difference": mad}
    if corr < 0.6:
        return triggered(key, FAMILY, label, w, min(1.0, (0.6 - corr) / 0.4 + 0.5),
                         "The camera's embedded thumbnail shows a different picture from the main image – "
                         "the image was changed after capture.", ev)
    return clear(key, FAMILY, label, w, "Embedded thumbnail matches the image.", ev)


def missing_exif(md: dict):
    key, label, w = "missing_exif", "Missing EXIF", 0.15
    if not md["has_exif"]:
        return triggered(key, FAMILY, label, w, 1.0,
                         "No EXIF metadata. Common for WhatsApp-forwarded photos and screenshots, "
                         "so this is a weak signal on its own.")
    if not md["datetime_original"] and not md["make"]:
        return triggered(key, FAMILY, label, w, 0.5, "EXIF present but without camera or capture time.")
    return clear(key, FAMILY, label, w, "Camera EXIF metadata present.",
                 {"make": md["make"], "model": md["model"]})


def capture_upload_gap(md: dict, ctx: AuthenticityContext):
    key, label, w = "capture_upload_gap", "Capture vs upload time", 0.4
    cap = md["datetime_original"]
    if not cap or not ctx.uploaded_at:
        return not_applicable(key, FAMILY, label, w, "Capture time unknown.")
    up = ctx.uploaded_at.replace(tzinfo=None)
    offset = md["offset_original"]
    tolerance_h = 1 if offset is not None else 14  # EXIF time is local; without an offset allow any time zone
    cap_utc = cap - offset if offset is not None else cap
    gap_days = (up - cap_utc).total_seconds() / 86400
    ev = {"captured_at": cap.isoformat(), "uploaded_at_utc": up.isoformat(), "gap_days": round(gap_days, 2),
          "timezone_known": offset is not None}
    if gap_days < -tolerance_h / 24:
        return triggered(key, FAMILY, label, w, 1.0, "Capture time is AFTER the upload time – the camera clock or "
                         "the metadata is wrong.", ev)
    if gap_days > 7:
        return triggered(key, FAMILY, label, w, min(1.0, gap_days / 30),
                         f"Photo was taken {gap_days:.0f} days before it was uploaded – it may not show the "
                         "current state of the site.", ev)
    return clear(key, FAMILY, label, w, f"Uploaded {max(gap_days, 0):.1f} days after capture.", ev)


def pair_order(md: dict, ctx: AuthenticityContext):
    key, label, w = "pair_capture_order", "Previous/current capture order", 0.5
    cap, other = md["datetime_original"], ctx.other_captured_at
    if ctx.pair_role not in ("current", "previous") or not cap or not other:
        return not_applicable(key, FAMILY, label, w, "No paired photo with a known capture time.")
    other = other.replace(tzinfo=None)
    current, previous = (cap, other) if ctx.pair_role == "current" else (other, cap)
    ev = {"current_captured_at": current.isoformat(), "previous_captured_at": previous.isoformat()}
    if current < previous - timedelta(hours=1):
        return triggered(key, FAMILY, label, w, 1.0, "The 'current' photo was taken before the 'previous' photo.", ev)
    return clear(key, FAMILY, label, w, "Capture order of the pair is consistent.", ev)


def gps_distance(md: dict, ctx: AuthenticityContext):
    key, label, w = "gps_far_from_site", "GPS far from site", 0.6
    if ctx.site_latitude is None or ctx.site_longitude is None:
        return not_applicable(key, FAMILY, label, w, "Project has no site coordinates.")
    if not md["gps"]:
        return not_applicable(key, FAMILY, label, w, "Photo has no GPS position.")
    radius = ctx.site_radius_m or 500
    d = _haversine_m(md["gps"][0], md["gps"][1], ctx.site_latitude, ctx.site_longitude)
    ev = {"photo_gps": list(md["gps"]), "site": [ctx.site_latitude, ctx.site_longitude], "distance_m": round(d),
          "radius_m": radius}
    if d <= radius:
        return clear(key, FAMILY, label, w, f"Taken {d:.0f} m from the site (within {radius:.0f} m).", ev)
    return triggered(key, FAMILY, label, w, min(1.0, 0.4 + (d - radius) / (4 * radius)),
                     f"Taken {d / 1000:.1f} km from the project site (allowed radius {radius:.0f} m).", ev)


def metadata_signals(data: bytes, ctx: AuthenticityContext) -> tuple[list, dict]:
    try:
        md = read_metadata(data)
    except Exception as exc:  # noqa: BLE001
        return [error("metadata", FAMILY, "Metadata", 0.5, exc)], {}
    checks = [
        lambda: ai_generator_marker(md),
        lambda: editing_software(md),
        lambda: modified_vs_captured(md),
        lambda: thumbnail_mismatch(data, md),
        lambda: missing_exif(md),
        lambda: capture_upload_gap(md, ctx),
        lambda: pair_order(md, ctx),
        lambda: gps_distance(md, ctx),
    ]
    out = []
    for i, check in enumerate(checks):
        try:
            out.append(check())
        except Exception as exc:  # noqa: BLE001
            out.append(error(f"metadata_check_{i}", FAMILY, "Metadata check", 0.3, exc))
    summary = {k: md[k] for k in ("format", "make", "model", "software", "png_text_keys", "has_c2pa")}
    summary["gps"] = list(md["gps"]) if md["gps"] else None
    summary["datetime_original"] = md["datetime_original"].isoformat() if md["datetime_original"] else None
    return out, summary
