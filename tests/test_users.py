import io
from pathlib import Path

from app.extensions import db
from app.models import Review


# ---------------------------------------------------------------------------
# GET /users/profile
# ---------------------------------------------------------------------------

def test_users_profile_happy_path_with_reviews(
    user_factory, tutor_factory, video_factory, login_client
):
    """Authenticated user gets 200 with their profile details and authored reviews."""
    _, profile = tutor_factory(email="tutor@example.com")
    video = video_factory(profile, title="Algorithms 101", is_free=True, price=0.0)
    student = user_factory(
        email="alice@example.com",
        password="pw",
        full_name="Alice User",
        faculty="Engineering",
        department="Computer Engineering",
        level=400,
    )
    review = Review(
        video_id=video.id,
        student_id=student.id,
        rating=5,
        comment="Super helpful!",
    )
    db.session.add(review)
    db.session.commit()

    client = login_client("alice@example.com", "pw")
    resp = client.get("/users/profile")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["name"] == "Alice User"
    assert body["university"] == "Test University"
    assert body["faculty"] == "Engineering"
    assert body["department"] == "Computer Engineering"
    assert body["level"] == 400
    assert len(body["reviews"]) == 1
    assert body["reviews"][0]["video_title"] == "Algorithms 101"
    assert body["reviews"][0]["comment"] == "Super helpful!"
    assert body["reviews"][0]["rating"] == 5
    assert body["reviews"][0]["review_id"] == review.id
    assert body["reviews"][0]["video_id"] == video.id


def test_users_profile_allows_tutor_and_admin_roles(user_factory, login_client):
    """Tutor and admin accounts can also fetch /users/profile (no role restriction)."""
    user_factory(email="tutor@example.com", password="pw", is_tutor=True)
    assert login_client("tutor@example.com", "pw").get("/users/profile").status_code == 200

    user_factory(email="admin@example.com", password="pw", is_admin=True)
    assert login_client("admin@example.com", "pw").get("/users/profile").status_code == 200


def test_users_profile_not_logged_in(client):
    """Unauthenticated request to GET /users/profile returns 401."""
    resp = client.get("/users/profile")
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Unauthorized", "message": "Login required"}


def test_users_profile_wrong_method(user_factory, login_client):
    """POST /users/profile is rejected with 405 Method Not Allowed."""
    user_factory(email="alice@example.com", password="pw")
    client = login_client("alice@example.com", "pw")

    assert client.post("/users/profile").status_code == 405


# ---------------------------------------------------------------------------
# POST /users/upload_avatar
# ---------------------------------------------------------------------------

def test_upload_avatar_happy_path_and_replaces_old_file(
    app, tmp_path, user_factory, login_client
):
    """Authenticated user uploads an image, saves it to UPLOAD_FOLDER, and deletes any old file."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    old_file = tmp_path / "old_avatar.png"
    old_file.write_bytes(b"old-bytes")

    user = user_factory(
        email="avatar@example.com",
        password="pw",
        avatar_filename="old_avatar.png",
    )
    client = login_client("avatar@example.com", "pw")

    png_bytes = b"\x89PNG\r\n\x1a\nfake-png-payload"
    resp = client.post(
        "/users/upload_avatar",
        data={"avatar": (io.BytesIO(png_bytes), "portrait.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    assert resp.get_json() == {"message": "Upload Successful"}

    assert user.avatar_filename is not None
    assert user.avatar_filename != "old_avatar.png"
    assert user.avatar_filename.endswith(".png")
    assert not old_file.exists()
    saved_file = Path(tmp_path) / user.avatar_filename
    assert saved_file.exists()
    assert saved_file.read_bytes() == png_bytes


def test_upload_avatar_not_logged_in(app, tmp_path, client):
    """Unauthenticated POST /users/upload_avatar returns 401."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    resp = client.post(
        "/users/upload_avatar",
        data={"avatar": (io.BytesIO(b"\x89PNG\r\n\x1a\nfake-png"), "pic.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 401


def test_upload_avatar_missing_file_and_invalid_extension(
    app, tmp_path, user_factory, login_client
):
    """Missing file or non-image extension returns 400 validation errors."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    user_factory(email="avatar@example.com", password="pw")
    client = login_client("avatar@example.com", "pw")

    missing_resp = client.post(
        "/users/upload_avatar",
        data={},
        content_type="multipart/form-data",
    )
    assert missing_resp.status_code == 400
    assert "avatar" in missing_resp.get_json()["error"]

    bad_ext_resp = client.post(
        "/users/upload_avatar",
        data={"avatar": (io.BytesIO(b"plain text"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert bad_ext_resp.status_code == 400
    assert "Images only" in bad_ext_resp.get_json()["error"]["avatar"]

    spoofed_resp = client.post(
        "/users/upload_avatar",
        data={"avatar": (io.BytesIO(b"<script>alert(1)</script>"), "evil.png")},
        content_type="multipart/form-data",
    )
    assert spoofed_resp.status_code == 400
    assert "does not match a valid JPG or PNG image" in spoofed_resp.get_json()["error"]["avatar"][0]


def test_upload_avatar_rejects_oversized_payload(app, tmp_path, user_factory, login_client):
    """Uploading a file larger than MAX_CONTENT_LENGTH (2 MB) returns 413."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    user_factory(email="big@example.com", password="pw")
    client = login_client("big@example.com", "pw")

    oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * (2 * 1024 * 1024 + 1024))
    resp = client.post(
        "/users/upload_avatar",
        data={"avatar": (io.BytesIO(oversized), "huge.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 413


def test_upload_avatar_wrong_method(user_factory, login_client):
    """GET /users/upload_avatar is rejected with 405 Method Not Allowed."""
    user_factory(email="avatar@example.com", password="pw")
    client = login_client("avatar@example.com", "pw")

    assert client.get("/users/upload_avatar").status_code == 405


# ---------------------------------------------------------------------------
# DELETE /users/delete_avatar
# ---------------------------------------------------------------------------

def test_delete_avatar_happy_path(app, tmp_path, user_factory, login_client):
    """Authenticated user deletes their avatar file from disk and clears avatar_filename."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    avatar_file = tmp_path / "keep_me.jpg"
    avatar_file.write_bytes(b"jpg-bytes")

    user = user_factory(
        email="del@example.com",
        password="pw",
        avatar_filename="keep_me.jpg",
    )
    client = login_client("del@example.com", "pw")

    resp = client.delete("/users/delete_avatar")
    assert resp.status_code == 200
    assert resp.get_json() == {"message": "Deletion Successful"}
    assert user.avatar_filename is None
    assert not avatar_file.exists()


def test_delete_avatar_not_logged_in(client):
    """Unauthenticated DELETE /users/delete_avatar returns 401."""
    resp = client.delete("/users/delete_avatar")
    assert resp.status_code == 401


def test_delete_avatar_when_none_exists_and_wrong_method(
    app, tmp_path, user_factory, login_client
):
    """DELETE /users/delete_avatar with no existing avatar returns 400 and GET returns 405."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    user_factory(email="noavatar@example.com", password="pw", avatar_filename=None)
    client = login_client("noavatar@example.com", "pw")

    resp = client.delete("/users/delete_avatar")
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "No file to delete"}

    assert client.get("/users/delete_avatar").status_code == 405


# ---------------------------------------------------------------------------
# GET /users/get_avatar/<filename>
# ---------------------------------------------------------------------------

def test_get_avatar_happy_path_without_login(app, tmp_path, client):
    """GET /users/get_avatar/<filename> serves an existing avatar file without requiring login."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    avatar_file = tmp_path / "public_avatar.png"
    avatar_file.write_bytes(b"avatar-image-bytes")

    resp = client.get("/users/get_avatar/public_avatar.png")
    assert resp.status_code == 200
    assert resp.data == b"avatar-image-bytes"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


def test_get_avatar_missing_file_and_traversal_blocked(app, tmp_path, client):
    """Non-existent avatar filename or path traversal returns 404."""
    app.config["UPLOAD_FOLDER"] = str(tmp_path)

    assert client.get("/users/get_avatar/does_not_exist.png").status_code == 404
    assert client.get("/users/get_avatar/../config.py").status_code == 404
