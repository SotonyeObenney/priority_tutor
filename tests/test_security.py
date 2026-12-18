import hashlib
import hmac
import json

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Purchase, TutorProfile, University, User, Video
from config import TestConfig


class CSRFEnabledTestConfig(TestConfig):
    WTF_CSRF_ENABLED = True


def test_create_app_requires_secret_key_when_not_testing(monkeypatch):
    """Non-testing app creation raises RuntimeError when SECRET_KEY is unset."""
    class MissingSecretConfig(TestConfig):
        TESTING = False
        SECRET_KEY = None

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(MissingSecretConfig)


def test_csrf_blocks_missing_token_and_allows_valid_token():
    """With CSRF enabled, mutating requests fail without X-CSRFToken and succeed with it."""
    csrf_app = create_app(CSRFEnabledTestConfig)
    with csrf_app.app_context():
        db.create_all()
        uni = University(name="CSRF Uni", country="Nigeria")
        db.session.add(uni)
        db.session.flush()
        user = User(
            email="csrf@example.com",
            password_hash=generate_password_hash("secret"),
            full_name="CSRF User",
            faculty="Science",
            department="CS",
            level=100,
            university_id=uni.id,
        )
        db.session.add(user)
        db.session.commit()

        client = csrf_app.test_client()

        # POST without CSRF token is rejected with 400
        no_csrf = client.post(
            "/auth/login",
            json={"email": "csrf@example.com", "password": "secret"},
        )
        assert no_csrf.status_code == 400
        assert no_csrf.get_json()["error"] == "CSRF validation failed"

        # Fetch CSRF token and send via X-CSRFToken header
        token_resp = client.get("/auth/csrf-token")
        assert token_resp.status_code == 200
        token = token_resp.get_json()["csrf_token"]

        ok_login = client.post(
            "/auth/login",
            json={"email": "csrf@example.com", "password": "secret"},
            headers={"X-CSRFToken": token},
        )
        assert ok_login.status_code == 200

        # Refresh token or reuse valid session token for POST /auth/logout
        logout_no_csrf = client.post("/auth/logout")
        assert logout_no_csrf.status_code == 400

        logout_ok = client.post("/auth/logout", headers={"X-CSRFToken": token})
        assert logout_ok.status_code == 200

        db.session.remove()
        db.drop_all()


def test_paystack_webhook_is_csrf_exempt_when_csrf_enabled(monkeypatch):
    """Paystack webhook accepts valid HMAC-signed POSTs even when CSRF is enabled."""
    csrf_app = create_app(CSRFEnabledTestConfig)
    csrf_app.config["PAYSTACK_API_TEST_SKEY"] = "webhook-secret"

    with csrf_app.app_context():
        db.create_all()
        uni = University(name="Webhook Uni", country="Nigeria")
        db.session.add(uni)
        db.session.flush()
        tutor_user = User(
            email="tutor@example.com",
            password_hash=generate_password_hash("secret"),
            full_name="Tutor",
            faculty="Science",
            department="CS",
            level=400,
            university_id=uni.id,
            is_tutor=True,
        )
        student = User(
            email="student@example.com",
            password_hash=generate_password_hash("secret"),
            full_name="Student",
            faculty="Science",
            department="CS",
            level=100,
            university_id=uni.id,
        )
        db.session.add_all([tutor_user, student])
        db.session.flush()
        profile = TutorProfile(
            user_id=tutor_user.id, bio="Bio", courses="COS 101", is_approved=True
        )
        db.session.add(profile)
        db.session.flush()
        video = Video(
            tutor_id=profile.id,
            title="Video",
            youtube_url="https://youtu.be/dQw4w9WgXcQ",
            course_code="COS 101",
            is_free=False,
            price=1000.0,
        )
        db.session.add(video)
        db.session.commit()

        raw_body = json.dumps(
            {"event": "charge.success", "data": {"reference": "ref_csrf_exempt"}}
        ).encode("utf-8")
        signature = hmac.new(
            key=b"webhook-secret",
            msg=raw_body,
            digestmod=hashlib.sha512,
        ).hexdigest()

        monkeypatch.setattr(
            "app.videos.routes.verify_transaction",
            lambda ref: {
                "data": {
                    "status": "success",
                    "amount": 100000,
                    "currency": "NGN",
                    "metadata": {"video_id": video.id, "student_id": student.id},
                }
            },
        )

        client = csrf_app.test_client()
        resp = client.post(
            "/videos/payment_webhook",
            data=raw_body,
            content_type="application/json",
            headers={"x-paystack-signature": signature},
        )
        assert resp.status_code == 200
        assert Purchase.query.filter_by(paystack_reference="ref_csrf_exempt").count() == 1

        db.session.remove()
        db.drop_all()
