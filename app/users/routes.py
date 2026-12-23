import os
import uuid

from flask import current_app, jsonify, make_response, request, send_from_directory
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from werkzeug.utils import secure_filename

from ..extensions import db
from . import users

ALLOWED_AVATAR_EXTENSIONS = {"jpg", "jpeg", "png"}
IMAGE_MAGIC_BYTES = {
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
}


class AvatarForm(FlaskForm):
    avatar = FileField(
        "avatar",
        validators=[
            FileRequired(),
            FileAllowed(list(ALLOWED_AVATAR_EXTENSIONS), "Images only"),
        ],
    )


def _has_valid_image_header(file_storage, extension: str) -> bool:
    signatures = IMAGE_MAGIC_BYTES.get(extension)
    if not signatures:
        return False
    stream = file_storage.stream
    pos = stream.tell()
    header = stream.read(16)
    stream.seek(pos)
    return any(header.startswith(sig) for sig in signatures)


@users.route("/profile")
@login_required
def profile():
    return (
        jsonify(
            {
                "name": current_user.full_name,
                "university": current_user.university.name,
                "faculty": current_user.faculty,
                "department": current_user.department,
                "level": current_user.level,
                "reviews": [
                    {
                        "video_title": r.video.title,
                        "comment": r.comment,
                        "rating": r.rating,
                        "review_id": r.id,
                        "video_id": r.video.id,
                        "created_at": r.created_at,
                    }
                    for r in current_user.reviews
                ],
            }
        ),
        200,
    )


def avatar_path(filename):
    return os.path.join(current_app.config["UPLOAD_FOLDER"], filename)


def remove_avatar_file(filename):
    if not filename:
        return
    path = avatar_path(filename)
    if os.path.exists(path):
        os.remove(path)


@users.route("/upload_avatar", methods=["POST"])
@login_required
def upload_avatar():
    avatar_form = AvatarForm()
    file = request.files.get("avatar")
    if not avatar_form.validate_on_submit():
        return jsonify({"error": avatar_form.errors}), 400

    safe_name = secure_filename(file.filename or "")
    if "." not in safe_name:
        return jsonify({"error": {"avatar": ["Invalid filename extension."]}}), 400

    extension = safe_name.rsplit(".", 1)[1].lower()
    if extension not in ALLOWED_AVATAR_EXTENSIONS or not _has_valid_image_header(file, extension):
        return (
            jsonify(
                {
                    "error": {
                        "avatar": ["File content does not match a valid JPG or PNG image."]
                    }
                }
            ),
            400,
        )

    old_filename = current_user.avatar_filename
    filename = f"{uuid.uuid4().hex}.{extension}"
    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    file.save(avatar_path(filename))
    current_user.avatar_filename = filename
    db.session.commit()
    remove_avatar_file(old_filename)
    return jsonify({"message": "Upload Successful"}), 201


@users.route("/delete_avatar", methods=["DELETE"])
@login_required
def delete_avatar():
    if not current_user.avatar_filename:
        return jsonify({"error": "No file to delete"}), 400

    filename = current_user.avatar_filename
    remove_avatar_file(filename)
    current_user.avatar_filename = None
    db.session.commit()
    return jsonify({"message": "Deletion Successful"}), 200


@users.route("/get_avatar/<filename>")
def get_avatar(filename):
    response = make_response(
        send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
