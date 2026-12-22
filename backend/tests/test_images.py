"""Module 3 - image upload, validation, duplicates, EXIF, storage, access and review."""
import io
import itertools
from pathlib import Path

import pytest
from conftest import assert_error
from PIL import Image

from app.extensions import db
from app.models import Comparison, ProjectMember, SiteImage
from app.services.storage import LocalStorage

PROJECT = {"name": "Lake View", "client_name": "Desai", "location": "Nashik", "start_date": "2026-01-01",
           "budget": 100}
_colors = itertools.count(1)


def gps_exif(lat=(18.0, 31.0, 12.0), lon=(73.0, 51.0, 36.0)):
    """Only a GPS block (Pune), like a phone photo with location on but no other tags we rely on."""
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: lat, 3: "E", 4: lon}
    return exif


def make_image(fmt="JPEG", size=(800, 600), exif=None, mode="RGB") -> bytes:
    """A real image with a unique colour so every call has a different SHA-256.
    Site photos must carry GPS, so by default the image gets a GPS-only EXIF; exif=False gives none at all."""
    n = next(_colors)
    color = (n * 37 % 256, n * 91 % 256, n * 53 % 256) + ((128,) if mode == "RGBA" else ())
    img = Image.new(mode, size, color)
    out = io.BytesIO()
    if exif is None:
        exif = gps_exif()
    kwargs = {"exif": exif} if exif is not False else {}
    img.save(out, format=fmt, **kwargs)
    return out.getvalue()


def make_exif(when="2026:03:01 10:15:00", gps=True, make="Canon", model="EOS 90D", software="Firmware 1.2"):
    exif = Image.Exif()
    exif[0x010F] = make
    exif[0x0110] = model
    exif[0x0131] = software
    exif[0x8769] = {0x9003: when, 0x9011: "+05:30"}  # DateTimeOriginal, OffsetTimeOriginal
    if gps:
        exif[0x8825] = {1: "N", 2: (18.0, 31.0, 12.0), 3: "E", 4: (73.0, 51.0, 36.0), 5: 0, 6: 560.0}
    return exif


@pytest.fixture(autouse=True)
def tmp_uploads(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    return tmp_path


@pytest.fixture
def site(client, make_user, headers_for):
    admin = make_user(role="admin")
    pm, eng, worker, outsider = (make_user(role=r) for r in
                                 ("project_manager", "site_engineer", "worker", "site_engineer"))
    pid = client.post("/api/projects", headers=headers_for(admin), json=PROJECT).get_json()["project"]["id"]
    for u in (pm, eng, worker):
        db.session.add(ProjectMember(project_id=pid, user_id=u.id, project_role=u.role))
    db.session.commit()
    aid = client.post(f"/api/projects/{pid}/areas", headers=headers_for(pm),
                      json={"name": "Bedroom 1"}).get_json()["area"]["id"]
    h = {k: headers_for(v) for k, v in
         {"admin": admin, "pm": pm, "eng": eng, "worker": worker, "outsider": outsider}.items()}
    return {"pid": pid, "aid": aid, "h": h, "worker": worker, "admin": admin}


def upload(client, site, current=None, previous=None, who="worker", stage="brickwork", area_id=None,
           current_name="current.jpg", previous_name="previous.jpg", **extra):
    data = {"stage": stage, **extra}
    if current is not None:
        data["current"] = (io.BytesIO(current), current_name)
    if previous is not None:
        data["previous"] = (io.BytesIO(previous), previous_name)
    return client.post(f"/api/areas/{area_id or site['aid']}/images", headers=site["h"][who], data=data,
                       content_type="multipart/form-data")


def stored_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file()]


# ------------------------------------------------------------- success ----

def test_single_upload_without_baseline(client, site, tmp_uploads):
    data = make_image()
    r = upload(client, site, current=data)
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["comparison"] is None
    assert body["comparison_reason"] == "No approved baseline image for this area yet."
    img = body["images"][0]
    assert img["status"] == "pending_analysis" and img["stage"] == "brickwork"
    assert img["width"] == 800 and img["height"] == 600 and img["mime_type"] == "image/jpeg"
    assert img["uploaded_by"]["id"] == site["worker"].id

    row = db.session.get(SiteImage, img["id"])
    assert row.file_path.startswith(f"{site['pid']}/{site['aid']}/")
    assert (tmp_uploads / row.file_path).read_bytes() == data     # original stored untouched
    thumb = Image.open(tmp_uploads / row.thumb_path)
    assert thumb.format == "JPEG" and max(thumb.size) <= 400


def test_previous_and_current_create_comparison(client, site):
    r = upload(client, site, current=make_image(), previous=make_image(), previous_stage="rcc_structure")
    assert r.status_code == 201
    body = r.get_json()
    prev, cur = body["images"]
    assert prev["stage"] == "rcc_structure" and cur["stage"] == "brickwork"
    assert body["paired_with"] == "uploaded_previous"
    assert body["comparison"]["previous_image"]["id"] == prev["id"]
    assert body["comparison"]["current_image"]["id"] == cur["id"]
    assert body["comparison"]["status"] == "pending_analysis"


def test_single_upload_pairs_with_latest_approved(client, site):
    first = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    second = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    # Nothing approved yet -> no pairing.
    assert client.get(f"/api/areas/{site['aid']}/baseline", headers=site["h"]["worker"]).get_json()["image"] is None

    client.patch(f"/api/images/{first}/status", headers=site["h"]["pm"], json={"status": "approved"})
    r = upload(client, site, current=make_image()).get_json()
    assert r["paired_with"] == "latest_approved"
    assert r["comparison"]["previous_image"]["id"] == first

    client.patch(f"/api/images/{second}/status", headers=site["h"]["pm"], json={"status": "approved"})
    base = client.get(f"/api/areas/{site['aid']}/baseline", headers=site["h"]["worker"]).get_json()
    assert base["image"]["id"] == second
    r = upload(client, site, current=make_image()).get_json()
    assert r["comparison"]["previous_image"]["id"] == second


def test_uploaded_previous_photo_is_refused_and_nothing_is_saved(app, client, site, tmp_uploads):
    app.config["ALLOW_UPLOADED_PREVIOUS"] = False                     # the real setting
    before = SiteImage.query.count()
    r = upload(client, site, current=make_image(), previous=make_image())
    assert r.status_code == 422
    err = r.get_json()["error"]
    assert err["code"] == "PREVIOUS_NOT_ALLOWED" and "previous" in err["details"]
    assert "taken from the database" in err["message"]
    assert SiteImage.query.count() == before
    assert not [p for p in tmp_uploads.rglob("*") if p.is_file()]


def test_previous_comes_from_the_database(app, client, site):
    app.config["ALLOW_UPLOADED_PREVIOUS"] = False
    first = upload(client, site, current=make_image()).get_json()
    assert first["comparison"] is None and first["comparison_reason"]  # nothing approved yet
    first_id = first["images"][0]["id"]
    client.patch(f"/api/images/{first_id}/status", headers=site["h"]["pm"], json={"status": "approved"})
    base = client.get(f"/api/areas/{site['aid']}/baseline", headers=site["h"]["eng"]).get_json()
    assert base["image"]["id"] == first_id                             # what the page shows as "previous"
    r = upload(client, site, current=make_image()).get_json()
    assert r["paired_with"] == "latest_approved"
    assert r["comparison"]["previous_image"]["id"] == first_id
    assert len(r["images"]) == 1                                      # only the current photo was stored


def test_png_with_transparency_and_webp(client, site):
    r = upload(client, site, current=make_image("PNG", mode="RGBA"), current_name="a.png")
    assert r.status_code == 201 and r.get_json()["images"][0]["mime_type"] == "image/png"
    r = upload(client, site, current=make_image("WEBP"), current_name="b.webp")
    assert r.status_code == 201 and r.get_json()["images"][0]["mime_type"] == "image/webp"


def test_portrait_photo_meets_minimum(client, site):
    assert upload(client, site, current=make_image(size=(600, 800))).status_code == 201


# ---------------------------------------------------------------- EXIF ----

def test_exif_extracted(client, site):
    r = upload(client, site, current=make_image(exif=make_exif()))
    img = r.get_json()["images"][0]
    assert img["captured_at"] == "2026-03-01T10:15:00"
    assert img["camera"] == "Canon EOS 90D"
    assert img["software"] == "Firmware 1.2"
    assert img["gps"]["latitude"] == pytest.approx(18.52, abs=1e-4)
    assert img["gps"]["longitude"] == pytest.approx(73.86, abs=1e-4)
    assert img["gps"]["altitude_m"] == pytest.approx(560.0)
    exif = img["exif"]
    assert exif["has_exif"] is True and exif["offset_time"] == "+05:30"
    assert exif["raw"]["base"]["Make"] == "Canon"
    assert r.get_json()["warnings"] == []

    detail = client.get(f"/api/images/{img['id']}", headers=site["h"]["eng"]).get_json()["image"]
    assert detail["exif"]["camera_model"] == "EOS 90D"


def test_photo_without_gps_is_refused_and_nothing_is_saved(client, site, tmp_uploads):
    before = SiteImage.query.count()
    for exif in (False, make_exif(gps=False)):
        r = upload(client, site, previous=make_image(), current=make_image(exif=exif))
        assert r.status_code == 422
        err = r.get_json()["error"]
        assert err["code"] == "GPS_REQUIRED" and "no location (GPS)" in err["message"]
        assert "current" in err["details"]
    assert SiteImage.query.count() == before
    assert not [p for p in tmp_uploads.rglob("*") if p.is_file()]


def test_gps_at_zero_zero_counts_as_missing(client, site):
    r = upload(client, site, current=make_image(exif=gps_exif(lat=(0.0, 0.0, 0.0), lon=(0.0, 0.0, 0.0))))
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "GPS_REQUIRED"


def test_photo_with_gps_is_accepted_and_location_kept(client, site):
    r = upload(client, site, current=make_image())
    assert r.status_code == 201, r.get_json()
    gps = r.get_json()["images"][0]["gps"]
    assert round(gps["latitude"], 3) == 18.52 and round(gps["longitude"], 3) == 73.86


def test_missing_exif_is_not_invented(client, site, app):
    app.config["REQUIRE_PHOTO_GPS"] = False          # the rule can be switched off in .env
    r = upload(client, site, current=make_image(exif=False))
    body = r.get_json()
    img = body["images"][0]
    assert img["captured_at"] is None and img["has_exif"] is False and img["gps"] is None
    assert any("no EXIF" in w for w in body["warnings"])


def test_previous_taken_after_current_warns(client, site):
    r = upload(client, site, previous=make_image(exif=make_exif("2026:05:01 09:00:00")),
               current=make_image(exif=make_exif("2026:04:01 09:00:00")))
    assert r.status_code == 201
    assert any("Requires manual verification" in w for w in r.get_json()["warnings"])


# ---------------------------------------------------------- invalid files ----

@pytest.mark.parametrize("name,data,code,status", [
    ("photo.gif", b"GIF89a....", "UNSUPPORTED_FILE_TYPE", 422),
    ("photo", b"no extension", "UNSUPPORTED_FILE_TYPE", 422),
    ("notes.jpg", b"this is just text pretending to be a photo", "INVALID_IMAGE", 422),
    ("empty.jpg", b"", "INVALID_IMAGE", 422),
])
def test_invalid_files_rejected(client, site, tmp_uploads, name, data, code, status):
    err = assert_error(upload(client, site, current=data, current_name=name), status, code)
    assert "current" in err["details"]
    assert SiteImage.query.count() == 0 and stored_files(tmp_uploads) == []


def test_truncated_image_rejected(client, site):
    data = make_image()
    assert_error(upload(client, site, current=data[: len(data) // 2]), 422, "INVALID_IMAGE")


def test_extension_must_match_real_format(client, site):
    err = assert_error(upload(client, site, current=make_image("PNG"), current_name="fake.jpg"), 422, "INVALID_IMAGE")
    assert "does not match" in err["message"]


def test_gif_content_rejected_even_if_named_png(client, site):
    out = io.BytesIO()
    Image.new("RGB", (800, 600), "red").save(out, format="GIF")
    assert_error(upload(client, site, current=out.getvalue(), current_name="x.png"), 422)


def test_too_small_rejected(client, site):
    err = assert_error(upload(client, site, current=make_image(size=(320, 240))), 422, "IMAGE_TOO_SMALL")
    assert "320x240" in err["message"]
    assert_error(upload(client, site, current=make_image(size=(1000, 400))), 422, "IMAGE_TOO_SMALL")


def test_file_size_limit(app, client, site):
    app.config["MAX_IMAGE_BYTES"] = 2000
    assert_error(upload(client, site, current=make_image(size=(1600, 1200))), 413, "FILE_TOO_LARGE")


def test_request_size_limit(app, client, site):
    app.config["MAX_CONTENT_LENGTH"] = 1000
    assert_error(upload(client, site, current=make_image()), 413, "FILE_TOO_LARGE")


def test_megapixel_limit(app, client, site):
    app.config["MAX_IMAGE_PIXELS"] = 400_000
    assert_error(upload(client, site, current=make_image(size=(1000, 800))), 422, "IMAGE_TOO_LARGE")


def test_missing_current_and_bad_stage(client, site):
    err = assert_error(upload(client, site), 422, "VALIDATION_ERROR")
    assert "current" in err["details"]
    err = assert_error(upload(client, site, current=make_image(), stage="roofing"), 422, "VALIDATION_ERROR")
    assert "stage" in err["details"]


def test_failed_upload_stores_nothing(client, site, tmp_uploads):
    r = upload(client, site, previous=make_image(), current=b"broken", current_name="c.jpg")
    assert_error(r, 422, "INVALID_IMAGE")
    assert SiteImage.query.count() == 0 and Comparison.query.count() == 0
    assert stored_files(tmp_uploads) == []


def test_cancelled_project_rejects_uploads(client, site):
    client.delete(f"/api/projects/{site['pid']}", headers=site["h"]["pm"])
    assert_error(upload(client, site, current=make_image()), 422, "PROJECT_CANCELLED")


# ------------------------------------------------------------ duplicates ----

def test_duplicate_upload_rejected(client, site, tmp_uploads):
    data = make_image()
    first = upload(client, site, current=data).get_json()["images"][0]["id"]
    files_before = stored_files(tmp_uploads)
    err = assert_error(upload(client, site, current=data, current_name="renamed.jpg"), 409, "DUPLICATE_IMAGE")
    assert err["details"]["existing_image_id"] == first
    assert SiteImage.query.count() == 1 and stored_files(tmp_uploads) == files_before


def test_duplicate_as_previous_rejected(client, site):
    data = make_image()
    upload(client, site, current=data)
    assert_error(upload(client, site, previous=data, current=make_image()), 409, "DUPLICATE_IMAGE")
    assert SiteImage.query.count() == 1


def test_same_previous_and_current_rejected(client, site):
    data = make_image()
    assert_error(upload(client, site, previous=data, current=data), 422, "SAME_IMAGE")
    assert SiteImage.query.count() == 0


def test_duplicate_across_projects_hides_other_project(client, site, make_user, headers_for):
    data = make_image()
    upload(client, site, current=data)
    other_pm = make_user(role="project_manager")
    h = headers_for(other_pm)
    pid = client.post("/api/projects", headers=h, json={**PROJECT, "name": "Other"}).get_json()["project"]["id"]
    aid = client.post(f"/api/projects/{pid}/areas", headers=h, json={"name": "Hall"}).get_json()["area"]["id"]
    r = client.post(f"/api/areas/{aid}/images", headers=h, content_type="multipart/form-data",
                    data={"stage": "painting", "current": (io.BytesIO(data), "x.jpg")})
    err = assert_error(r, 409, "DUPLICATE_IMAGE")
    assert "existing_image_id" not in err["details"]   # not revealed to non-members


# ---------------------------------------------------------------- access ----

def test_outsider_cannot_upload_or_view(client, site):
    img_id = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    h = site["h"]["outsider"]
    assert_error(upload(client, site, current=make_image(), who="outsider"), 404)
    assert_error(client.get(f"/api/areas/{site['aid']}/images", headers=h), 404)
    for path in ("", "/file", "/thumbnail"):
        assert_error(client.get(f"/api/images/{img_id}{path}", headers=h), 404, "NOT_FOUND")


def test_files_require_login(client, site):
    img_id = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    assert_error(client.get(f"/api/images/{img_id}/file"), 401, "AUTH_REQUIRED")


def test_members_get_file_and_thumbnail(client, site):
    data = make_image()
    img_id = upload(client, site, current=data).get_json()["images"][0]["id"]
    r = client.get(f"/api/images/{img_id}/file", headers=site["h"]["eng"])
    assert r.status_code == 200 and r.mimetype == "image/jpeg" and r.data == data
    assert "private" in r.headers["Cache-Control"]
    r = client.get(f"/api/images/{img_id}/thumbnail", headers=site["h"]["worker"])
    assert r.status_code == 200 and r.mimetype == "image/jpeg"


def test_every_member_role_can_upload(client, site):
    for who in ("admin", "pm", "eng", "worker"):
        assert upload(client, site, current=make_image(), who=who).status_code == 201


# ---------------------------------------------------------------- review ----

def test_review_permissions(client, site):
    img_id = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    url = f"/api/images/{img_id}/status"
    # Module 6: Site Engineers may review photos; Workers may not (and only see their own photos)
    assert_error(client.patch(url, headers=site["h"]["worker"], json={"status": "approved"}), 403, "FORBIDDEN")
    assert_error(client.patch(url, headers=site["h"]["pm"], json={"status": "analysed"}), 422, "VALIDATION_ERROR")

    r = client.patch(url, headers=site["h"]["pm"], json={"status": "flagged", "note": "Blurry, retake"})
    img = r.get_json()["image"]
    assert img["status"] == "flagged" and img["status_note"] == "Blurry, retake" and img["reviewed_at"]
    detail = client.get(f"/api/images/{img_id}", headers=site["h"]["pm"]).get_json()
    assert detail["permissions"]["can_review"] is True
    detail = client.get(f"/api/images/{img_id}", headers=site["h"]["eng"]).get_json()
    assert detail["permissions"]["can_review"] is True


# ------------------------------------------------------- history / other ----

def test_history_pagination_and_filters(client, site):
    for stage in ("brickwork", "brickwork", "plastering"):
        upload(client, site, current=make_image(), stage=stage)
    url = f"/api/areas/{site['aid']}/images"
    r = client.get(f"{url}?per_page=2", headers=site["h"]["worker"]).get_json()
    assert r["total"] == 3 and r["pages"] == 2 and len(r["items"]) == 2
    assert "exif" not in r["items"][0]   # full EXIF only in detail responses
    r = client.get(f"{url}?stage=plastering", headers=site["h"]["worker"]).get_json()
    assert r["total"] == 1
    r = client.get(f"{url}?status=pending_analysis", headers=site["h"]["worker"]).get_json()
    assert r["total"] == 3
    assert_error(client.get(f"{url}?status=bogus", headers=site["h"]["worker"]), 422)


def test_comparisons_endpoints(client, site):
    cid = upload(client, site, current=make_image(), previous=make_image()).get_json()["comparison"]["id"]
    items = client.get(f"/api/areas/{site['aid']}/comparisons", headers=site["h"]["worker"]).get_json()["items"]
    assert [c["id"] for c in items] == [cid]
    assert client.get(f"/api/comparisons/{cid}", headers=site["h"]["eng"]).status_code == 200
    assert_error(client.get(f"/api/comparisons/{cid}", headers=site["h"]["outsider"]), 404)


def test_area_with_images_cannot_be_deleted(client, site):
    upload(client, site, current=make_image())
    assert_error(client.delete(f"/api/areas/{site['aid']}", headers=site["h"]["pm"]), 409, "AREA_HAS_IMAGES")


def test_upload_rules(client, site):
    r = client.get("/api/images/rules", headers=site["h"]["worker"]).get_json()
    assert r["allowed_extensions"] == ["jpeg", "jpg", "png", "webp"]
    assert r["min_long_side"] == 640 and r["min_short_side"] == 480
    assert r["gps_required"] is True and r["previous_upload_allowed"] is True   # tests allow pairs


def test_upload_rules_default_refuse_previous(app, client, site):
    app.config["ALLOW_UPLOADED_PREVIOUS"] = False
    assert client.get("/api/images/rules", headers=site["h"]["worker"]).get_json()["previous_upload_allowed"] is False


def test_storage_rejects_unsafe_keys(tmp_path):
    storage = LocalStorage(tmp_path)
    for key in ("../escape.jpg", "/abs/path.jpg", "a/../../b.jpg", ""):
        with pytest.raises(ValueError):
            storage.save(key, b"x")
    storage.save("1/2/ok.jpg", b"x")
    assert storage.exists("1/2/ok.jpg") and storage.read("1/2/ok.jpg") == b"x"
    storage.delete("1/2/ok.jpg")
    assert not storage.exists("1/2/ok.jpg")
