"""Sending protected image bytes to the browser."""
import hashlib
import io

from flask import request, send_file


def send_private_image(data: bytes, mimetype: str):
    """Send bytes with an ETag and `no-cache`: the browser always asks the server (so a re-seeded database
    can never show an old picture under a reused id) but gets a cheap 304 when nothing changed."""
    response = send_file(io.BytesIO(data), mimetype=mimetype, max_age=0)
    response.set_etag(hashlib.sha256(data).hexdigest()[:32])
    response.headers["Cache-Control"] = "private, no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response.make_conditional(request)
