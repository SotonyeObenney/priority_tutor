import hashlib
import hmac

from flask import abort, current_app, jsonify, redirect, request
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from sqlalchemy import or_
from sqlalchemy.orm import joinedload
from wtforms import FloatField, IntegerField, StringField
from wtforms.validators import DataRequired, NumberRange, Optional

from ..extensions import csrf, db
from ..models import Purchase, Review, TutorProfile, Video
from ..tutors.helpers import tutor_required
from . import videos
from .helpers import can_access_video, extract_video_id, recalculate_tutor_rating
from .paystack import (
    get_paystack_secret_key,
    initialize_transaction,
    record_purchase,
    verify_transaction,
)


class UploadVideoForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired()])
    course_code = StringField("Course Code", validators=[DataRequired()])
    description = StringField("Description", validators=[DataRequired()])
    youtube_url = StringField("Youtube URL", validators=[DataRequired()])
    price = FloatField("Price", validators=[Optional()])


class ReviewForm(FlaskForm):
    comment = StringField("Leave a comment", validators=[DataRequired()])
    rating = IntegerField(
        "Rating",
        validators=[DataRequired(), NumberRange(min=1, max=5)],
    )


def _serialize_review(review_obj: Review) -> dict:
    return {
        "id": review_obj.id,
        "rating": review_obj.rating,
        "comment": review_obj.comment,
        "full_name": review_obj.student.full_name,
        "avatar_filename": review_obj.student.avatar_filename,
    }


def _parse_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


@videos.route("/")
@login_required
def index():
    course = (request.args.get("course") or "").strip()
    search_query = (request.args.get("q") or "").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 20, type=int), 1), 50)

    query = Video.query.options(
        joinedload(Video.tutor).joinedload(TutorProfile.user)
    )

    if course:
        query = query.filter(Video.course_code.ilike(f"%{course}%"))

    if search_query:
        query = query.filter(
            or_(
                Video.title.ilike(f"%{search_query}%"),
                Video.course_code.ilike(f"%{search_query}%"),
            )
        )

    pagination = query.order_by(Video.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    video_list = [
        {
            "id": v.id,
            "title": v.title,
            "course_code": v.course_code,
            "price": v.price,
            "is_free": v.is_free,
            "view_count": v.view_count,
            "tutor_name": v.tutor.user.full_name,
        }
        for v in pagination.items
    ]
    return jsonify(
        {
            "videos": video_list,
            "pagination": {
                "page": pagination.page,
                "per_page": pagination.per_page,
                "total": pagination.total,
                "pages": pagination.pages,
            },
        }
    ), 200


@videos.route("/show_video/<int:video_id>")
@login_required
def show_video(video_id):
    current_video = (
        Video.query.options(
            joinedload(Video.tutor).joinedload(TutorProfile.user),
            joinedload(Video.reviews).joinedload(Review.student),
        )
        .filter_by(id=video_id)
        .first_or_404()
    )

    video_access, owner, message = can_access_video(current_user, current_video)
    base_video = {
        "access": video_access,
        "id": current_video.id,
        "is_owner": owner,
        "price": current_video.price,
        "title": current_video.title,
        "course_code": current_video.course_code,
        "description": current_video.description,
        "tutor": current_video.tutor.user.full_name,
        "tutor_user_id": current_video.tutor.user.id,
        "reviews": [_serialize_review(r) for r in current_video.reviews],
    }

    if not video_access:
        return jsonify(
            {
                "error": "You must buy this video to watch it",
                "video": base_video,
            }
        ), 402

    has_review = (
        Review.query.filter_by(
            video_id=video_id, student_id=current_user.id
        ).first()
        is not None
    )

    Video.query.filter_by(id=video_id).update(
        {Video.view_count: Video.view_count + 1}
    )
    db.session.commit()

    base_video["has_review"] = has_review
    base_video["VIDEO_ID"] = extract_video_id(current_video.youtube_url)

    return jsonify({"message": message, "video": base_video}), 200


@videos.route("/upload", methods=["POST"])
@login_required
@tutor_required
def upload_video():
    tutor_profile = current_user.tutor_profile
    if not tutor_profile or not tutor_profile.is_approved:
        abort(403)

    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid or missing JSON body"}), 400

    upload_video_form = UploadVideoForm()
    if not upload_video_form.validate_on_submit():
        return jsonify({"error": upload_video_form.errors}), 400

    youtube_url = upload_video_form.youtube_url.data.strip()
    if not extract_video_id(youtube_url):
        return jsonify({"error": {"youtube_url": ["Invalid YouTube URL."]}}), 400

    is_free = _parse_bool(data.get("is_free", False))
    price = 0.0 if is_free else upload_video_form.price.data
    if not is_free and (price is None or price <= 0):
        return jsonify(
            {"error": {"price": ["Paid videos must have a price greater than 0."]}}
        ), 400

    new_video = Video(
        tutor_id=tutor_profile.id,
        title=upload_video_form.title.data.strip(),
        course_code=upload_video_form.course_code.data.strip(),
        description=upload_video_form.description.data.strip(),
        youtube_url=youtube_url,
        is_free=is_free,
        price=float(price),
    )
    db.session.add(new_video)
    db.session.commit()
    return jsonify({"message": "Video Uploaded Successfully", "video_id": new_video.id}), 201


@videos.route("/review/<int:video_id>", methods=["POST"])
@login_required
def review(video_id):
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid or missing JSON body"}), 400

    current_video = db.session.get(Video, video_id)
    if current_video is None:
        abort(404)

    video_access, owner, message = can_access_video(current_user, current_video)
    if not video_access or owner:
        return jsonify({"message": message}), 403

    existing = Review.query.filter_by(
        video_id=video_id, student_id=current_user.id
    ).first()
    if existing:
        return jsonify({"message": "You have already reviewed this video"}), 409

    review_form = ReviewForm()
    if not review_form.validate_on_submit():
        return jsonify({"error": review_form.errors}), 400

    new_review = Review(
        video_id=video_id,
        student_id=current_user.id,
        rating=review_form.rating.data,
        comment=review_form.comment.data.strip(),
    )
    db.session.add(new_review)
    db.session.commit()
    recalculate_tutor_rating(current_video, db)

    return jsonify({"message": "Review successfully made"}), 201


@videos.route("/buy/<int:video_id>", methods=["POST"])
@login_required
def buy(video_id):
    current_video = db.session.get(Video, video_id)
    if current_video is None:
        abort(404)

    if current_video.tutor.user_id == current_user.id:
        return jsonify({"error": "You cannot purchase your own video"}), 403

    if current_video.is_free or not current_video.price or current_video.price <= 0:
        return jsonify({"error": "This video is free and does not require purchase"}), 400

    if Purchase.query.filter_by(
        student_id=current_user.id, video_id=video_id
    ).first():
        return jsonify({"error": "You have already purchased this video"}), 403

    amount = int(round(float(current_video.price) * 100))
    frontend_base_url = current_app.config["FRONTEND_BASE_URL"]
    callback_url = f"{frontend_base_url}/videos/show_video/{current_video.id}"
    metadata = {"video_id": video_id, "student_id": current_user.id}

    auth_url = initialize_transaction(
        current_user.email, amount, callback_url, metadata
    )
    if not auth_url:
        return jsonify({"message": "Payment Initialization failed"}), 500

    return jsonify(
        {
            "message": "Payment Initialization successful",
            "auth_url": auth_url,
        }
    ), 200


def _verify_and_record_payment(reference: str) -> tuple[bool, int | None, int]:
    """Verify a Paystack reference and record the purchase idempotently."""
    if not reference:
        return False, None, 400

    verified = verify_transaction(reference)
    tx_data = verified.get("data") if isinstance(verified, dict) else None
    if not tx_data or tx_data.get("status") != "success":
        return False, None, 400

    metadata = tx_data.get("metadata") or {}
    video_id = metadata.get("video_id")
    student_id = metadata.get("student_id")
    if not video_id or not student_id:
        return False, None, 400

    try:
        video_id_int = int(video_id)
        student_id_int = int(student_id)
    except (TypeError, ValueError):
        return False, None, 400

    video = db.session.get(Video, video_id_int)
    if video is None:
        return False, None, 400

    amount_paid = (tx_data.get("amount") or 0) / 100
    currency = tx_data.get("currency")
    if amount_paid < float(video.price) or (currency and currency != "NGN"):
        return False, None, 400

    _, status_code = record_purchase(
        student_id_int, video.id, amount_paid, reference, db
    )
    if status_code != 200:
        return False, None, status_code

    return True, video.id, 200

@videos.route("/payment/callback", methods=["GET"])
def payment_callback():
    reference = request.args.get("reference")
    frontend_base_url = current_app.config["FRONTEND_BASE_URL"]
    ok, video_id, _ = _verify_and_record_payment(reference)
    if not ok or video_id is None:
        return redirect(f"{frontend_base_url}/videos?error=payment_failed")

    return redirect(f"{frontend_base_url}/videos/show_video/{video_id}")


@videos.route("/payment_webhook", methods=["POST"])
@csrf.exempt
def handle_paystack_webhook():
    secret_key = get_paystack_secret_key()
    if not secret_key:
        abort(500)

    paystack_signature = request.headers.get("x-paystack-signature")
    if not paystack_signature:
        abort(401)

    raw_payload = request.get_data()
    computed_hash = hmac.new(
        key=secret_key.encode("utf-8"),
        msg=raw_payload,
        digestmod=hashlib.sha512,
    ).hexdigest()

    if not hmac.compare_digest(computed_hash, paystack_signature):
        abort(400)

    payload = request.get_json(silent=True) or {}
    event = payload.get("event")
    if event and event != "charge.success":
        return "OK", 200

    reference = (payload.get("data") or {}).get("reference")
    ok, _, status_code = _verify_and_record_payment(reference)
    if not ok:
        abort(status_code)

    return "OK", 200
