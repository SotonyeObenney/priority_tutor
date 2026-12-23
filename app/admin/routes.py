from flask import abort, current_app, jsonify, request
from flask_login import current_user, login_required

from app.models import TutorProfile
from ..extensions import db
from . import admin


@admin.before_request
def require_admin():
    if request.method == "OPTIONS":
        return None
    if not current_user.is_authenticated:
        return current_app.login_manager.unauthorized()
    if not current_user.is_admin:
        abort(403)


@admin.route("/applications")
@login_required
def index():
    applications = TutorProfile.query.filter_by(is_approved=False).all()
    return (
        jsonify(
            {
                "applications": [
                    {
                        "tutor_id": a.id,
                        "tutor_name": a.user.full_name,
                        "bio": a.bio,
                        "courses": a.courses,
                    }
                    for a in applications
                ]
            }
        ),
        200,
    )


@admin.route("/approve/<int:tutor_id>", methods=["POST"])
@login_required
def approve(tutor_id):
    profile = db.get_or_404(TutorProfile, tutor_id)
    profile.user.is_tutor = True
    profile.is_approved = True
    db.session.commit()
    return jsonify({"message": "Tutor profile approved."}), 201


@admin.route("/reject/<int:tutor_id>", methods=["POST"])
@login_required
def reject(tutor_id):
    profile = db.get_or_404(TutorProfile, tutor_id)
    if profile.is_approved or profile.videos:
        return jsonify({"error": "Cannot reject an approved tutor or tutor with videos."}), 409
    db.session.delete(profile)
    db.session.commit()
    return jsonify({"message": "Tutor profile rejected."}), 201