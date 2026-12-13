"""Module 5 - authenticity checks on deliberately edited images.

Base images are synthetic "camera-like" photos (texture + sensor noise + EXIF, JPEG).
Each test applies one known edit and checks that the right signal fires, and that a
clean photo is NOT called manipulated. The AI-image detector is replaced by a test
stand-in with a fixed probability (real model: test_real_models.py).
"""
import io
import struct
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import pytest
from conftest import textured_scene
from PIL import Image, PngImagePlugin

from vastunetra_ai.authenticity import AuthenticityChecker, AuthenticityContext, ReferencePhoto
from vastunetra_ai.authenticity.ai_detect import AIImageDetector
from vastunetra_ai.authenticity.metadata import exif_thumbnail
from vastunetra_ai.authenticity.reuse import hamming, phash
from vastunetra_ai.authenticity.scoring import score
from vastunetra_ai.authenticity.signals import clear, error, triggered

CAPTURED = datetime(2026, 12, 10, 10, 30, 0)
UPLOADED = datetime(2026, 12, 10, 6, 0, 0, tzinfo=timezone.utc)   # 11:30 IST, one hour after capture
SITE = {"site_latitude": 18.52, "site_longitude": 73.856, "site_radius_m": 500}


class StubDetector(AIImageDetector):
    """Test stand-in for the AI-image detector."""

    model_id, revision = "test/stub-detector", "test"

    def __init__(self, p=0.08):
        self.p = p

    def fake_probability(self, rgb):
        return self.p


# ------------------------------------------------------------------ helpers ----

def scene(seed=0, size=(1024, 768), noise=4.0):
    """Camera-like RGB: textured scene, slight lens blur, Gaussian sensor noise."""
    rng = np.random.default_rng(1000 + seed)
    img = cv2.GaussianBlur(textured_scene(seed, size), (0, 0), 1.0).astype(np.float32)
    img += rng.normal(0, noise, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def exif(when=CAPTURED, modified=None, software="S911BXXU3BXK1", gps=(18.5205, 73.8567), make="samsung"):
    ex = Image.Exif()
    ex[0x010F] = make
    ex[0x0110] = "SM-S911B"
    if software:
        ex[0x0131] = software
    ex[0x0132] = (modified or when).strftime("%Y:%m:%d %H:%M:%S")
    ex[0x8769] = {0x9003: when.strftime("%Y:%m:%d %H:%M:%S"), 0x9011: "+05:30"}
    if gps:
        def dms(v):
            v = abs(v)
            d, m = int(v), int((v - int(v)) * 60)
            return (float(d), float(m), round((v - d - m / 60) * 3600, 2))
        ex[0x8825] = {1: "N" if gps[0] >= 0 else "S", 2: dms(gps[0]), 3: "E" if gps[1] >= 0 else "W", 4: dms(gps[1])}
    return ex


def jpeg(rgb, quality=92, exif_data=None) -> bytes:   # phones save at ~90-95
    out = io.BytesIO()
    kw = {"exif": exif_data} if exif_data is not None else {}
    Image.fromarray(rgb).save(out, "JPEG", quality=quality, **kw)
    return out.getvalue()


def photo(seed=0, **exif_kw) -> bytes:
    return jpeg(scene(seed), exif_data=exif(**exif_kw))


def run(data, detector_p=0.08, **ctx):
    c = AuthenticityContext(uploaded_at=UPLOADED, **{**SITE, **ctx})
    return AuthenticityChecker(StubDetector(detector_p)).run(data, c)


def sig(out, key):
    return next(s for s in out.signals if s["key"] == key)


# ------------------------------------------------------------- clean photo ----

def test_clean_camera_photo_is_authentic():
    out = run(photo())
    assert out.verdict == "authentic", [(s["key"], s["strength"]) for s in out.signals if s["status"] == "triggered"]
    assert out.score >= 0.65 and out.coverage == 1.0 and not out.needs_review
    assert sig(out, "gps_far_from_site")["status"] == "clear"
    assert sig(out, "editing_software")["status"] == "clear"           # phone firmware is not an editor
    assert out.ela_png and cv2.imdecode(np.frombuffer(out.ela_png, np.uint8), cv2.IMREAD_COLOR) is not None
    assert out.copymove_png is None


# ------------------------------------------------------------ edited photos ----

def test_spliced_region_with_different_noise():
    base = scene(1)
    donor = scene(2, noise=0)                      # a smooth, differently processed source
    donor = cv2.GaussianBlur(donor, (0, 0), 1.5)
    base[200:520, 300:700] = donor[200:520, 300:700]
    out = run(jpeg(base, exif_data=exif()))
    noise = sig(out, "noise_inconsistency")
    assert noise["status"] == "triggered" and noise["evidence"]["direction"] == "smoother"
    assert out.verdict != "authentic" and out.needs_review


def test_patch_from_lower_quality_picture_found_by_ela():
    cam = scene(18)
    low = np.asarray(Image.open(io.BytesIO(jpeg(scene(19), quality=45))).convert("RGB"))
    cam[150:450, 250:650] = low[150:450, 250:650]
    out = run(jpeg(cam, exif_data=exif()))
    e = sig(out, "ela")
    assert e["status"] == "triggered" and e["evidence"]["direction"] == "lower"
    x, y, w, h = e["evidence"]["region_bbox"]
    assert 200 <= x <= 300 and 100 <= y <= 200 and w >= 300                  # the pasted area
    assert out.verdict == "suspicious"                                       # one family -> not "likely"


def test_no_false_alarms_on_clean_photos():
    for seed in range(30, 42):
        out = run(photo(seed))
        fired = [s["key"] for s in out.signals if s["status"] == "triggered"]
        assert out.verdict == "authentic" and not fired, (seed, fired)


def test_copy_move_clone_is_detected():
    img = scene(3)
    img[450:650, 650:900] = img[80:280, 80:330]     # clone a 200x250 patch elsewhere in the photo
    out = run(jpeg(img, exif_data=exif()))
    cm = sig(out, "copy_move")
    assert cm["status"] == "triggered" and cm["evidence"]["consistent_matches"] >= 20
    dx, dy = cm["evidence"]["transform"][0][2], cm["evidence"]["transform"][1][2]
    assert abs(abs(dx) - 570) < 15 and abs(abs(dy) - 370) < 15
    assert out.copymove_png is not None and out.verdict != "authentic"


def test_repetitive_brick_texture_is_not_called_cloned():
    brick = np.full((768, 1024, 3), (170, 80, 60), np.uint8)
    for row, y in enumerate(range(0, 768, 48)):
        cv2.line(brick, (0, y), (1023, y), (215, 210, 200), 6)
        for x in range((row % 2) * 60, 1024, 120):
            cv2.line(brick, (x, y), (x, y + 48), (215, 210, 200), 6)
    rng = np.random.default_rng(7)
    brick = np.clip(brick + rng.normal(0, 3, brick.shape), 0, 255).astype(np.uint8)
    out = run(jpeg(brick, exif_data=exif()))
    assert sig(out, "copy_move")["status"] != "triggered"


def test_photoshop_software_tag():
    out = run(photo(software="Adobe Photoshop 25.0 (Windows)", modified=CAPTURED + timedelta(days=2)))
    assert sig(out, "editing_software")["strength"] == 1.0
    assert sig(out, "modified_after_capture")["status"] == "triggered"
    assert out.verdict in ("suspicious", "likely_manipulated")


def test_stable_diffusion_png_is_likely_manipulated():
    info = PngImagePlugin.PngInfo()
    info.add_text("parameters", "a modern house under construction, brick walls, photo, 8k\nSteps: 30, Sampler: Euler")
    out_b = io.BytesIO()
    Image.fromarray(scene(4)).save(out_b, "PNG", pnginfo=info)
    out = run(out_b.getvalue())
    m = sig(out, "ai_generator_metadata")
    assert m["status"] == "triggered" and m["strong"]
    assert out.verdict == "likely_manipulated" and "ai_generator_metadata" in out.summary["decisive_signals"]
    assert sig(out, "ela")["status"] == "not_applicable"            # PNG: ELA does not apply


def test_ai_detector_alone_is_not_decisive():
    out = run(photo(5), detector_p=0.97)
    assert sig(out, "ai_generated")["status"] == "triggered"
    assert out.verdict == "suspicious"                                # one family only -> never "likely"


def test_ai_detector_plus_ai_metadata_agree():
    out = run(photo(5, software="Midjourney v7"), detector_p=0.97)
    assert out.verdict == "likely_manipulated"


def test_stripped_exif_is_only_weak():
    out = run(jpeg(scene(6)))
    assert sig(out, "missing_exif")["status"] == "triggered" and sig(out, "missing_exif")["weight"] <= 0.15
    assert out.verdict == "authentic"                                 # WhatsApp photos must not be accused


def test_gps_far_from_site():
    out = run(photo(gps=(19.076, 72.8777)))                           # Mumbai instead of Pune
    g = sig(out, "gps_far_from_site")
    assert g["status"] == "triggered" and g["evidence"]["distance_m"] > 100_000 and g["strength"] == 1.0
    assert out.verdict == "suspicious"


def test_old_photo_uploaded_as_new():
    out = run(photo(when=CAPTURED - timedelta(days=60)))
    assert sig(out, "capture_upload_gap")["status"] == "triggered"


def test_current_older_than_previous():
    out = run(photo(), pair_role="current", other_captured_at=CAPTURED + timedelta(days=3))
    assert sig(out, "pair_capture_order")["status"] == "triggered"
    ok = run(photo(), pair_role="current", other_captured_at=CAPTURED - timedelta(days=3))
    assert sig(ok, "pair_capture_order")["status"] == "clear"


def _exif_with_thumbnail(thumb_rgb) -> bytes:
    """Hand-built EXIF (TIFF little-endian): IFD0 with Make, IFD1 pointing at a JPEG thumbnail."""
    tb = io.BytesIO()
    Image.fromarray(thumb_rgb).save(tb, "JPEG", quality=80)
    thumb = tb.getvalue()
    make = b"samsung\x00"
    ifd0, ifd1 = 8, 8 + 2 + 12 + 4
    make_off = ifd1 + 2 + 2 * 12 + 4
    thumb_off = make_off + len(make)
    tiff = b"II*\x00" + struct.pack("<I", ifd0)
    tiff += struct.pack("<H", 1) + struct.pack("<HHII", 0x010F, 2, len(make), make_off) + struct.pack("<I", ifd1)
    tiff += struct.pack("<H", 2) + struct.pack("<HHII", 0x0201, 4, 1, thumb_off)
    tiff += struct.pack("<HHII", 0x0202, 4, 1, len(thumb)) + struct.pack("<I", 0)
    tiff += make + thumb
    return b"Exif\x00\x00" + tiff


def test_exif_thumbnail_mismatch():
    edited = scene(8)
    original = scene(9)                                               # what the camera originally saw
    thumb = cv2.resize(original, (160, 120), interpolation=cv2.INTER_AREA)
    data = jpeg(edited, exif_data=_exif_with_thumbnail(thumb))
    assert exif_thumbnail(data)[:2] == b"\xff\xd8"
    assert sig(run(data), "exif_thumbnail_mismatch")["status"] == "triggered"

    same = cv2.resize(edited, (160, 120), interpolation=cv2.INTER_AREA)
    assert sig(run(jpeg(edited, exif_data=_exif_with_thumbnail(same))), "exif_thumbnail_mismatch")["status"] == "clear"


def test_crop_after_compression_shifts_jpeg_grid():
    first = jpeg(scene(10), quality=70)
    rgb = np.asarray(Image.open(io.BytesIO(first)).convert("RGB"))[3:, 5:]   # crop by a non-multiple of 8
    out = run(jpeg(rgb, quality=95, exif_data=exif()))
    assert sig(out, "jpeg_grid")["status"] == "triggered"
    assert sig(run(photo(11)), "jpeg_grid")["status"] == "clear"


# ------------------------------------------------------------------- reuse ----

def _ref(image_id, data, same_project=True):
    rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    return ReferencePhoto(image_id, phash(rgb), same_project, lambda: data)


def test_resized_recompressed_copy_is_reuse():
    older = photo(12)
    rgb = np.asarray(Image.open(io.BytesIO(older)).convert("RGB"))
    copy = jpeg(cv2.resize(rgb, (800, 600), interpolation=cv2.INTER_AREA), quality=75, exif_data=exif())
    out = run(copy, references=[_ref(41, older)])
    r = sig(out, "reuse")
    assert r["status"] == "triggered" and r["strong"] and r["evidence"]["match"]["image_id"] == 41
    assert out.verdict == "likely_manipulated"


def test_mirrored_copy_from_other_project_is_reuse_without_revealing_it():
    older = photo(13)
    rgb = np.asarray(Image.open(io.BytesIO(older)).convert("RGB"))[:, ::-1]
    out = run(jpeg(np.ascontiguousarray(rgb), quality=85, exif_data=exif()), references=[_ref(77, older, False)])
    r = sig(out, "reuse")
    assert r["status"] == "triggered" and "image_id" not in r["evidence"]["match"]
    assert "77" not in r["explanation"]


def _recapture(seed, shift):
    """Same scene photographed again by hand: small camera shift and fresh sensor noise."""
    clean = cv2.GaussianBlur(textured_scene(seed, (1024, 768)), (0, 0), 1.0).astype(np.float32)
    m = np.float32([[1, 0, shift], [0, 1, shift * 0.6]])
    moved = cv2.warpAffine(clean, m, (1024, 768), borderMode=cv2.BORDER_REFLECT)
    rng = np.random.default_rng(99)
    return np.clip(moved + rng.normal(0, 4, moved.shape), 0, 255).astype(np.uint8)


def test_new_capture_of_same_view_is_never_called_a_copy():
    older = jpeg(scene(14), exif_data=exif())
    for shift in (3, 12):
        out = run(jpeg(_recapture(14, shift), exif_data=exif()), references=[_ref(5, older)])
        r = sig(out, "reuse")
        assert r["evidence"]["similar_scenes"][0]["residual_correlation"] < 0.35
        assert not r["strong"] and out.verdict != "likely_manipulated"
        if r["evidence"]["closest_distance_bits"] <= 4:
            # nearly identical view: sent to a person, explained, never an accusation
            assert r["status"] == "triggered" and r["strength"] == 0.4 and "Check manually" in r["explanation"]
        else:
            assert r["status"] == "clear"


def test_phash_properties():
    a = scene(15)
    assert hamming(phash(a), phash(cv2.resize(a, (512, 384)))) <= 4
    assert hamming(phash(a), phash(scene(16))) > 15


# ------------------------------------------------------------------ scoring ----

def test_scoring_rules():
    m = triggered("x", "metadata", "x", 0.5, 1.0, "")
    p = triggered("y", "pixel_forensics", "y", 0.35, 1.0, "")
    cm = triggered("z", "copy_move", "z", 0.6, 1.0, "")
    fams = [clear(f, f, f, 0.5, "") for f in ("reuse", "ai_generated")]
    one = score([m, clear("p", "pixel_forensics", "p", 0.3, ""), clear("c", "copy_move", "c", 0.6, ""), *fams])
    assert one["verdict"] == "suspicious" and one["suspicion"] == 0.5
    two = score([m, p, cm, *fams])
    assert two["verdict"] == "likely_manipulated" and len(two["families_triggered"]) == 3
    assert two["authenticity_score"] == pytest.approx(0.5 * 0.65 * 0.4, abs=1e-4)
    nothing = score([clear("a", "metadata", "a", 0.5, ""), error("b", "ai_generated", "b", 0.7, RuntimeError("x"))])
    assert nothing["verdict"] == "inconclusive" and nothing["coverage"] == 0.2
    assert nothing["message"] == "Requires manual verification"


def test_detector_failure_is_reported_not_invented():
    checker = AuthenticityChecker(None, detector_error="OSError: weights missing")
    out = checker.run(photo(17), AuthenticityContext(uploaded_at=UPLOADED, **SITE))
    s = sig(out, "ai_generated")
    assert s["status"] == "error" and "weights missing" in s["explanation"]
    assert out.coverage == 0.8 and out.model_versions["ai_detector"] is None
