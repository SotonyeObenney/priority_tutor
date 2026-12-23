import hashlib
import hmac
import json

from app.models import Purchase, Review, Video


# ---------------------------------------------------------------------------
# GET /videos/
# ---------------------------------------------------------------------------

def test_videos_index_happy_path(user_factory, tutor_factory, video_factory, login_client):
    """Authenticated user retrieves all videos and can filter by ?course=."""
    _, profile = tutor_factory(email="t1@example.com", full_name="Ada Lovelace")
    v1 = video_factory(profile, title="Intro CS", course_code="COS 202", price=1000.0)
    video_factory(profile, title="Calculus", course_code="MTH 101", is_free=True, price=0.0)
    user_factory(email="student@example.com", password="pw")
    client = login_client("student@example.com", "pw")

    all_resp = client.get("/videos/")
    assert all_resp.status_code == 200
    assert len(all_resp.get_json()["videos"]) == 2

    filtered_resp = client.get("/videos/?course=COS%20202")
    assert filtered_resp.status_code == 200
    assert filtered_resp.get_json() == {
        "videos": [
            {
                "id": v1.id,
                "title": "Intro CS",
                "course_code": "COS 202",
                "price": 1000.0,
                "is_free": False,
                "view_count": 0,
                "tutor_name": "Ada Lovelace",
            }
        ],
        "pagination": {
            "page": 1,
            "per_page": 20,
            "total": 1,
            "pages": 1,
        },
    }

    search_resp = client.get("/videos/?q=calc&page=1&per_page=1")
    assert search_resp.status_code == 200
    search_json = search_resp.get_json()
    assert len(search_json["videos"]) == 1
    assert search_json["videos"][0]["title"] == "Calculus"
    assert search_json["pagination"]["total"] == 1


def test_videos_index_not_logged_in(client):
    """Unauthenticated request to GET /videos/ returns 401."""
    resp = client.get("/videos/")
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Unauthorized", "message": "Login required"}


def test_videos_index_bad_course_filter_and_wrong_method(user_factory, login_client):
    """Unknown course filter returns an empty list (200) and POST /videos/ returns 405."""
    user_factory(email="student@example.com", password="pw")
    client = login_client("student@example.com", "pw")

    resp = client.get("/videos/?course=UNKNOWN999")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "videos": [],
        "pagination": {
            "page": 1,
            "per_page": 20,
            "total": 0,
            "pages": 0,
        },
    }

    post_resp = client.post("/videos/")
    assert post_resp.status_code == 405


# ---------------------------------------------------------------------------
# GET /videos/show_video/<int:video_id>
# ---------------------------------------------------------------------------

def test_show_video_happy_path_purchased_and_free(
    user_factory, tutor_factory, video_factory, purchase_factory, login_client
):
    """Student with access (purchased or free) gets 200, VIDEO_ID, and increments view_count."""
    _, profile = tutor_factory(email="t1@example.com")
    paid_video = video_factory(
        profile,
        title="Paid Lecture",
        youtube_url="https://youtu.be/dQw4w9WgXcQ",
        is_free=False,
        price=2000.0,
    )
    free_video = video_factory(
        profile,
        title="Free Lecture",
        youtube_url="https://www.youtube.com/watch?v=AJbJYwEduso",
        is_free=True,
        price=0.0,
    )
    student = user_factory(email="student@example.com", password="pw")
    purchase_factory(student, paid_video, amount_paid=2000.0, reference="ref_paid_1")
    client = login_client("student@example.com", "pw")

    paid_resp = client.get(f"/videos/show_video/{paid_video.id}")
    assert paid_resp.status_code == 200
    paid_data = paid_resp.get_json()
    assert paid_data["message"] == "Video Paid for"
    assert paid_data["video"]["access"] is True
    assert paid_data["video"]["is_owner"] is False
    assert paid_data["video"]["VIDEO_ID"] == "dQw4w9WgXcQ"
    assert paid_video.view_count == 1

    free_resp = client.get(f"/videos/show_video/{free_video.id}")
    assert free_resp.status_code == 200
    assert free_resp.get_json()["message"] == "Video Free"
    assert free_resp.get_json()["video"]["VIDEO_ID"] == "AJbJYwEduso"


def test_show_video_owner_has_access(tutor_factory, video_factory, login_client):
    """Tutor who owns a paid video can watch it with is_owner=True."""
    tutor_user, profile = tutor_factory(email="owner@example.com", password="pw")
    video = video_factory(profile, is_free=False, price=2500.0)
    client = login_client(tutor_user.email, "pw")

    resp = client.get(f"/videos/show_video/{video.id}")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["message"] == "Owner of the Video"
    assert body["video"]["access"] is True
    assert body["video"]["is_owner"] is True


def test_show_video_not_logged_in(client, tutor_factory, video_factory):
    """Unauthenticated request to show_video returns 401."""
    _, profile = tutor_factory()
    video = video_factory(profile)

    resp = client.get(f"/videos/show_video/{video.id}")
    assert resp.status_code == 401


def test_show_video_unpurchased_returns_402(user_factory, tutor_factory, video_factory, login_client):
    """Student without a purchase for a paid video gets 402 and view_count stays 0."""
    _, profile = tutor_factory(email="t1@example.com")
    paid_video = video_factory(profile, is_free=False, price=2000.0)
    user_factory(email="student@example.com", password="pw")
    client = login_client("student@example.com", "pw")

    resp = client.get(f"/videos/show_video/{paid_video.id}")
    assert resp.status_code == 402
    body = resp.get_json()
    assert body["error"] == "You must buy this video to watch it"
    assert body["video"]["access"] is False
    assert "VIDEO_ID" not in body["video"]
    assert paid_video.view_count == 0


def test_unpurchased_student_cannot_access_stream_url_or_video_id(
    user_factory, tutor_factory, video_factory, purchase_factory, login_client
):
    """Non-purchaser cannot retrieve youtube_url or VIDEO_ID even if another student bought it."""
    _, profile = tutor_factory(email="t1@example.com")
    stream_id = "xYz987AbC12"
    stream_url = f"https://www.youtube.com/watch?v={stream_id}"
    paid_video = video_factory(
        profile,
        title="Secret Stream",
        youtube_url=stream_url,
        is_free=False,
        price=2500.0,
    )
    other_student = user_factory(email="other_buyer@example.com", password="pw")
    purchase_factory(other_student, paid_video, amount_paid=2500.0, reference="ref_other")

    user_factory(email="nonbuyer@example.com", password="pw")
    client = login_client("nonbuyer@example.com", "pw")

    index_resp = client.get("/videos/")
    assert index_resp.status_code == 200
    index_text = index_resp.get_data(as_text=True)
    assert stream_url not in index_text
    assert stream_id not in index_text
    assert "youtube_url" not in index_text

    show_resp = client.get(f"/videos/show_video/{paid_video.id}")
    assert show_resp.status_code == 402
    show_json = show_resp.get_json()
    show_text = show_resp.get_data(as_text=True)
    assert show_json["video"]["access"] is False
    assert "VIDEO_ID" not in show_json["video"]
    assert "youtube_url" not in show_json["video"]
    assert stream_url not in show_text
    assert stream_id not in show_text
    assert paid_video.view_count == 0


def test_purchased_student_can_access_stream_id_after_purchase(
    user_factory, tutor_factory, video_factory, purchase_factory, login_client
):
    """Student is blocked from stream ID before purchase and granted VIDEO_ID after purchase."""
    _, profile = tutor_factory(email="t1@example.com")
    stream_id = "xYz987AbC12"
    paid_video = video_factory(
        profile,
        title="Premium Course",
        youtube_url=f"https://www.youtube.com/watch?v={stream_id}",
        is_free=False,
        price=2500.0,
    )
    buyer = user_factory(email="buyer@example.com", password="pw")
    client = login_client("buyer@example.com", "pw")

    before_resp = client.get(f"/videos/show_video/{paid_video.id}")
    assert before_resp.status_code == 402
    assert stream_id not in before_resp.get_data(as_text=True)
    assert paid_video.view_count == 0

    purchase_factory(buyer, paid_video, amount_paid=2500.0, reference="ref_buyer_1")

    after_resp = client.get(f"/videos/show_video/{paid_video.id}")
    assert after_resp.status_code == 200
    after_json = after_resp.get_json()
    assert after_json["video"]["access"] is True
    assert after_json["video"]["VIDEO_ID"] == stream_id
    assert paid_video.view_count == 1


def test_show_video_missing_or_bad_id(user_factory, login_client):
    """Non-existent or non-integer video_id returns 404."""
    user_factory(email="student@example.com", password="pw")
    client = login_client("student@example.com", "pw")

    assert client.get("/videos/show_video/99999").status_code == 404
    assert client.get("/videos/show_video/not-an-id").status_code == 404


# ---------------------------------------------------------------------------
# POST /videos/upload
# ---------------------------------------------------------------------------

def test_upload_video_happy_path(tutor_factory, login_client):
    """Authenticated tutor can upload a video and persist it in the test DB."""
    tutor_user, profile = tutor_factory(email="tutor@example.com", password="pw")
    client = login_client(tutor_user.email, "pw")

    resp = client.post(
        "/videos/upload",
        json={
            "title": "Linear Algebra 1",
            "course_code": "MTH 201",
            "description": "Vectors and matrices",
            "youtube_url": "https://www.youtube.com/watch?v=abcdefghijk",
            "price": 1200.0,
            "is_free": False,
        },
    )
    assert resp.status_code == 201
    assert resp.get_json()["message"] == "Video Uploaded Successfully"

    saved = Video.query.filter_by(title="Linear Algebra 1").first()
    assert saved is not None
    assert resp.get_json()["video_id"] == saved.id
    assert saved.tutor_id == profile.id
    assert saved.price == 1200.0

    free_resp = client.post(
        "/videos/upload",
        json={
            "title": "Free Intro",
            "course_code": "MTH 101",
            "description": "Free overview",
            "youtube_url": "https://youtu.be/abcdefghijk",
            "price": 5000.0,
            "is_free": True,
        },
    )
    assert free_resp.status_code == 201
    free_saved = Video.query.filter_by(title="Free Intro").first()
    assert free_saved.is_free is True
    assert free_saved.price == 0.0


def test_upload_video_not_logged_in(client):
    """Unauthenticated POST /videos/upload returns 401."""
    resp = client.post("/videos/upload", json={"title": "Test"})
    assert resp.status_code == 401


def test_upload_video_wrong_role_student_forbidden(user_factory, login_client):
    """Non-tutor student attempting POST /videos/upload receives 403 Forbidden."""
    user_factory(email="student@example.com", password="pw", is_tutor=False)
    client = login_client("student@example.com", "pw")

    resp = client.post(
        "/videos/upload",
        json={
            "title": "Blocked",
            "course_code": "COS 101",
            "description": "Should fail",
            "youtube_url": "https://youtu.be/abcdefghijk",
            "price": 500.0,
        },
    )
    assert resp.status_code == 403


def test_upload_video_unapproved_tutor_forbidden(tutor_factory, login_client):
    """Tutor whose TutorProfile is not yet approved receives 403 on POST /videos/upload."""
    tutor_user, _ = tutor_factory(
        email="unapproved@example.com", password="pw", is_approved=False, is_tutor=True
    )
    client = login_client(tutor_user.email, "pw")

    resp = client.post(
        "/videos/upload",
        json={
            "title": "Pending Tutor Video",
            "course_code": "COS 101",
            "description": "Should be blocked",
            "youtube_url": "https://youtu.be/abcdefghijk",
            "price": 500.0,
            "is_free": False,
        },
    )
    assert resp.status_code == 403


def test_upload_video_bad_or_missing_input(tutor_factory, login_client):
    """POST /videos/upload with missing body, missing fields, bad URL, or invalid price returns 400."""
    tutor_user, _ = tutor_factory(email="tutor@example.com", password="pw")
    client = login_client(tutor_user.email, "pw")

    no_body = client.post("/videos/upload")
    assert no_body.status_code == 400
    assert no_body.get_json() == {"error": "Invalid or missing JSON body"}

    missing_fields = client.post("/videos/upload", json={"title": "Only Title"})
    assert missing_fields.status_code == 400
    assert "course_code" in missing_fields.get_json()["error"]

    bad_url = client.post(
        "/videos/upload",
        json={
            "title": "Bad URL",
            "course_code": "COS 101",
            "description": "Not YouTube",
            "youtube_url": "https://example.com/video.mp4",
            "price": 500.0,
            "is_free": False,
        },
    )
    assert bad_url.status_code == 400
    assert "youtube_url" in bad_url.get_json()["error"]

    zero_paid_price = client.post(
        "/videos/upload",
        json={
            "title": "Zero Paid Price",
            "course_code": "COS 101",
            "description": "Must be > 0",
            "youtube_url": "https://youtu.be/abcdefghijk",
            "price": 0.0,
            "is_free": False,
        },
    )
    assert zero_paid_price.status_code == 400
    assert "price" in zero_paid_price.get_json()["error"]

    bad_price = client.post(
        "/videos/upload",
        json={
            "title": "Bad Price",
            "course_code": "COS 101",
            "description": "Invalid float",
            "youtube_url": "https://youtu.be/abcdefghijk",
            "price": "not-a-number",
        },
    )
    assert bad_price.status_code == 400
    assert "price" in bad_price.get_json()["error"]


# ---------------------------------------------------------------------------
# POST /videos/review/<int:video_id>
# ---------------------------------------------------------------------------

def test_review_video_happy_path(
    user_factory, tutor_factory, video_factory, purchase_factory, login_client
):
    """Student with video access posts a review, returning 201 and updating tutor rating."""
    _, profile = tutor_factory(email="t1@example.com")
    video = video_factory(profile, is_free=False, price=1000.0)
    student = user_factory(email="student@example.com", password="pw")
    purchase_factory(student, video, amount_paid=1000.0, reference="ref_rev_1")
    client = login_client("student@example.com", "pw")

    resp = client.post(
        f"/videos/review/{video.id}",
        json={"rating": 5, "comment": "Very clear explanation!"},
    )
    assert resp.status_code == 201
    assert resp.get_json() == {"message": "Review successfully made"}

    review = Review.query.filter_by(video_id=video.id, student_id=student.id).first()
    assert review is not None
    assert review.rating == 5
    assert profile.avg_rating == 5.0
    assert profile.total_reviews == 1


def test_review_video_not_logged_in(client, tutor_factory, video_factory):
    """Unauthenticated POST /videos/review/<id> returns 401."""
    _, profile = tutor_factory()
    video = video_factory(profile, is_free=True)

    resp = client.post(f"/videos/review/{video.id}", json={"rating": 5, "comment": "Nice"})
    assert resp.status_code == 401


def test_review_video_forbidden_for_owner_and_non_purchaser(
    user_factory, tutor_factory, video_factory, login_client
):
    """Video owner and non-purchasing student are both blocked with 403 when reviewing."""
    tutor_user, profile = tutor_factory(email="tutor@example.com", password="pw")
    paid_video = video_factory(profile, is_free=False, price=1500.0)
    free_video = video_factory(profile, is_free=True, price=0.0)
    user_factory(email="student@example.com", password="pw")

    student_client = login_client("student@example.com", "pw")
    unpaid_resp = student_client.post(
        f"/videos/review/{paid_video.id}",
        json={"rating": 4, "comment": "Haven't bought it"},
    )
    assert unpaid_resp.status_code == 403
    assert unpaid_resp.get_json() == {"message": "Purchase required"}

    student_client.post("/auth/logout")
    tutor_client = login_client(tutor_user.email, "pw")
    owner_resp = tutor_client.post(
        f"/videos/review/{free_video.id}",
        json={"rating": 5, "comment": "Self review"},
    )
    assert owner_resp.status_code == 403
    assert owner_resp.get_json() == {"message": "Owner of the Video"}


def test_review_video_bad_missing_duplicate_and_not_found(
    user_factory, tutor_factory, video_factory, login_client
):
    """Missing body/comment returns 400, duplicate review returns 409, missing video returns 404."""
    _, profile = tutor_factory(email="tutor@example.com")
    free_video = video_factory(profile, is_free=True, price=0.0)
    user_factory(email="student@example.com", password="pw")
    client = login_client("student@example.com", "pw")

    assert client.post(f"/videos/review/{free_video.id}").status_code == 400
    assert client.post("/videos/review/99999", json={"rating": 5, "comment": "Hi"}).status_code == 404

    missing_comment = client.post(f"/videos/review/{free_video.id}", json={"rating": 4})
    assert missing_comment.status_code == 400
    assert "comment" in missing_comment.get_json()["errors"]

    for bad_rating in (None, "abc", 0, 6):
        payload = {"comment": "Check rating"}
        if bad_rating is not None:
            payload["rating"] = bad_rating
        bad_rating_resp = client.post(f"/videos/review/{free_video.id}", json=payload)
        assert bad_rating_resp.status_code == 400
        assert "rating" in bad_rating_resp.get_json()["errors"]

    first = client.post(f"/videos/review/{free_video.id}", json={"rating": 4, "comment": "Good"})
    assert first.status_code == 201
    dup = client.post(f"/videos/review/{free_video.id}", json={"rating": 5, "comment": "Again"})
    assert dup.status_code == 409
    assert dup.get_json() == {"message": "You have already reviewed this video"}


# ---------------------------------------------------------------------------
# POST /videos/buy/<int:video_id>
# ---------------------------------------------------------------------------

def test_buy_video_happy_path(
    monkeypatch, user_factory, tutor_factory, video_factory, login_client
):
    """Authenticated user initializes Paystack checkout via POST and receives 200 with auth_url."""
    _, profile = tutor_factory(email="tutor@example.com")
    video = video_factory(profile, is_free=False, price=2500.0)
    student = user_factory(email="buyer@example.com", password="pw")
    captured = {}

    def fake_initialize(email, amount, callback_url, metadata):
        captured.update(
            email=email,
            amount=amount,
            callback_url=callback_url,
            metadata=metadata,
        )
        return "https://checkout.paystack.com/test123"

    monkeypatch.setattr("app.videos.routes.initialize_transaction", fake_initialize)
    client = login_client("buyer@example.com", "pw")

    resp = client.post(f"/videos/buy/{video.id}")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "message": "Payment Initialization successful",
        "auth_url": "https://checkout.paystack.com/test123",
    }
    assert captured["email"] == "buyer@example.com"
    assert captured["amount"] == 250000
    assert captured["metadata"] == {"video_id": video.id, "student_id": student.id}


def test_buy_video_not_logged_in(client, tutor_factory, video_factory):
    """Unauthenticated POST /videos/buy/<id> returns 401."""
    _, profile = tutor_factory()
    video = video_factory(profile)

    resp = client.post(f"/videos/buy/{video.id}")
    assert resp.status_code == 401


def test_buy_video_already_purchased_free_owner_missing_or_gateway_failure(
    monkeypatch, user_factory, tutor_factory, video_factory, purchase_factory, login_client
):
    """Owner/purchased return 403, free returns 400, missing returns 404, GET returns 405, failure returns 500."""
    tutor_user, profile = tutor_factory(email="tutor@example.com", password="pw")
    owned_video = video_factory(profile, title="Owned", price=1000.0)
    other_video = video_factory(profile, title="Other", price=1000.0)
    free_video = video_factory(profile, title="Free", is_free=True, price=0.0)
    student = user_factory(email="buyer@example.com", password="pw")
    purchase_factory(student, owned_video, amount_paid=1000.0, reference="ref_owned")
    client = login_client("buyer@example.com", "pw")

    assert client.get(f"/videos/buy/{other_video.id}").status_code == 405

    already_resp = client.post(f"/videos/buy/{owned_video.id}")
    assert already_resp.status_code == 403
    assert already_resp.get_json() == {"error": "You have already purchased this video"}

    free_resp = client.post(f"/videos/buy/{free_video.id}")
    assert free_resp.status_code == 400
    assert free_resp.get_json() == {"error": "This video is free and does not require purchase"}

    assert client.post("/videos/buy/99999").status_code == 404

    monkeypatch.setattr("app.videos.routes.initialize_transaction", lambda *args: False)
    fail_resp = client.post(f"/videos/buy/{other_video.id}")
    assert fail_resp.status_code == 500
    assert fail_resp.get_json() == {"message": "Payment Initialization failed"}

    client.post("/auth/logout")
    tutor_client = login_client(tutor_user.email, "pw")
    owner_resp = tutor_client.post(f"/videos/buy/{other_video.id}")
    assert owner_resp.status_code == 403
    assert owner_resp.get_json() == {"error": "You cannot purchase your own video"}


# ---------------------------------------------------------------------------
# GET /videos/payment/callback
# ---------------------------------------------------------------------------

def test_payment_callback_happy_path_without_login(
    monkeypatch, app, client, user_factory, tutor_factory, video_factory
):
    """Payment callback verifies, records the purchase idempotently, and redirects to the video page."""
    app.config["PAYSTACK_API_TEST_SKEY"] = "test-paystack-secret"
    _, profile = tutor_factory(email="tutor@example.com")
    video = video_factory(profile, price=2500.0)
    student = user_factory(email="buyer@example.com")

    monkeypatch.setattr(
        "app.videos.routes.verify_transaction",
        lambda ref: {
            "data": {
                "status": "success",
                "amount": 250000,
                "currency": "NGN",
                "metadata": {"video_id": video.id, "student_id": student.id},
            }
        }
        if ref == "ref_ok"
        else False,
    )

    resp1 = client.get("/videos/payment/callback?reference=ref_ok")
    assert resp1.status_code == 302
    assert resp1.headers["Location"] == f"{app.config['FRONTEND_BASE_URL']}videos/show_video/{video.id}"

    # Re-visiting callback or receiving webhook for the same reference must not duplicate Purchase
    resp2 = client.get("/videos/payment/callback?reference=ref_ok")
    assert resp2.status_code == 302

    raw_body = json.dumps(
        {"event": "charge.success", "data": {"reference": "ref_ok"}}
    ).encode("utf-8")
    sig = _sign_payload("test-paystack-secret", raw_body)
    webhook_resp = client.post(
        "/videos/payment_webhook",
        data=raw_body,
        content_type="application/json",
        headers={"x-paystack-signature": sig},
    )
    assert webhook_resp.status_code == 200
    assert Purchase.query.filter_by(student_id=student.id, video_id=video.id).count() == 1


def test_payment_callback_missing_or_failed_verification(monkeypatch, app, client):
    """Missing reference or failed Paystack verification redirects with error=payment_failed."""
    monkeypatch.setattr(
        "app.videos.routes.verify_transaction",
        lambda ref: {"data": {"status": "failed"}} if ref else False,
    )

    missing_ref = client.get("/videos/payment/callback")
    assert missing_ref.status_code == 302
    assert (
        missing_ref.headers["Location"]
        == f"{app.config['FRONTEND_BASE_URL']}videos?error=payment_failed"
    )

    failed_ref = client.get("/videos/payment/callback?reference=bad_ref")
    assert failed_ref.status_code == 302
    assert (
        failed_ref.headers["Location"]
        == f"{app.config['FRONTEND_BASE_URL']}videos?error=payment_failed"
    )


# ---------------------------------------------------------------------------
# POST /videos/payment_webhook
# ---------------------------------------------------------------------------

def _sign_payload(secret: str, raw_body: bytes) -> str:
    return hmac.new(
        key=secret.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha512,
    ).hexdigest()


def test_payment_webhook_happy_path_and_idempotent(
    monkeypatch, app, client, user_factory, tutor_factory, video_factory
):
    """Valid signed Paystack webhook records the purchase once and returns 200 OK."""
    app.config["PAYSTACK_API_TEST_SKEY"] = "test-paystack-secret"
    _, profile = tutor_factory(email="tutor@example.com")
    video = video_factory(profile, price=3000.0)
    student = user_factory(email="buyer@example.com")

    payload = {"event": "charge.success", "data": {"reference": "ref_wh_1"}}
    raw_body = json.dumps(payload).encode("utf-8")
    signature = _sign_payload("test-paystack-secret", raw_body)

    monkeypatch.setattr(
        "app.videos.routes.verify_transaction",
        lambda ref: {
            "data": {
                "status": "success",
                "amount": 300000,
                "metadata": {"video_id": video.id, "student_id": student.id},
            }
        },
    )

    resp = client.post(
        "/videos/payment_webhook",
        data=raw_body,
        content_type="application/json",
        headers={"x-paystack-signature": signature},
    )
    assert resp.status_code == 200
    assert resp.get_data(as_text=True) == "OK"

    purchases = Purchase.query.filter_by(student_id=student.id, video_id=video.id).all()
    assert len(purchases) == 1
    assert purchases[0].amount_paid == 3000.0
    assert purchases[0].paystack_reference == "ref_wh_1"

    # Re-delivering the same webhook should not create a duplicate purchase
    dup_resp = client.post(
        "/videos/payment_webhook",
        data=raw_body,
        content_type="application/json",
        headers={"x-paystack-signature": signature},
    )
    assert dup_resp.status_code == 200
    assert Purchase.query.filter_by(student_id=student.id, video_id=video.id).count() == 1


def test_payment_webhook_missing_signature_returns_401(app, client):
    """Webhook request without x-paystack-signature header is rejected with 401."""
    app.config["PAYSTACK_API_TEST_SKEY"] = "test-paystack-secret"
    resp = client.post("/videos/payment_webhook", json={"data": {"reference": "ref"}})
    assert resp.status_code == 401


def test_payment_webhook_bad_signature_failed_verify_and_wrong_method(
    monkeypatch, app, client
):
    """Invalid signature or failed verification returns 400, and GET returns 405."""
    app.config["PAYSTACK_API_TEST_SKEY"] = "test-paystack-secret"
    raw_body = json.dumps({"data": {"reference": "ref_bad"}}).encode("utf-8")

    bad_sig_resp = client.post(
        "/videos/payment_webhook",
        data=raw_body,
        content_type="application/json",
        headers={"x-paystack-signature": "invalid-signature"},
    )
    assert bad_sig_resp.status_code == 400

    valid_sig = _sign_payload("test-paystack-secret", raw_body)
    monkeypatch.setattr(
        "app.videos.routes.verify_transaction",
        lambda ref: {"data": {"status": "failed"}},
    )
    failed_verify_resp = client.post(
        "/videos/payment_webhook",
        data=raw_body,
        content_type="application/json",
        headers={"x-paystack-signature": valid_sig},
    )
    assert failed_verify_resp.status_code == 400

    assert client.get("/videos/payment_webhook").status_code == 405


def test_payment_webhook_rejects_underpaid_wrong_currency_and_missing_secret(
    monkeypatch, app, client, user_factory, tutor_factory, video_factory
):
    """Webhook rejects underpaid/wrong-currency payloads (400), ignores other events (200), and 500s if unconfigured."""
    app.config["PAYSTACK_API_TEST_SKEY"] = None
    assert client.post("/videos/payment_webhook", json={}).status_code == 500

    app.config["PAYSTACK_API_TEST_SKEY"] = "test-paystack-secret"
    _, profile = tutor_factory(email="tutor@example.com")
    video = video_factory(profile, price=3000.0)
    student = user_factory(email="buyer@example.com")

    underpaid_body = json.dumps(
        {"event": "charge.success", "data": {"reference": "ref_under"}}
    ).encode("utf-8")
    underpaid_sig = _sign_payload("test-paystack-secret", underpaid_body)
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
    assert (
        client.post(
            "/videos/payment_webhook",
            data=underpaid_body,
            content_type="application/json",
            headers={"x-paystack-signature": underpaid_sig},
        ).status_code
        == 400
    )

    monkeypatch.setattr(
        "app.videos.routes.verify_transaction",
        lambda ref: {
            "data": {
                "status": "success",
                "amount": 300000,
                "currency": "USD",
                "metadata": {"video_id": video.id, "student_id": student.id},
            }
        },
    )
    assert (
        client.post(
            "/videos/payment_webhook",
            data=underpaid_body,
            content_type="application/json",
            headers={"x-paystack-signature": underpaid_sig},
        ).status_code
        == 400
    )
    assert Purchase.query.filter_by(student_id=student.id, video_id=video.id).count() == 0

    other_event_body = json.dumps(
        {"event": "invoice.create", "data": {"reference": "ref_ignore"}}
    ).encode("utf-8")
    other_sig = _sign_payload("test-paystack-secret", other_event_body)
    ignore_resp = client.post(
        "/videos/payment_webhook",
        data=other_event_body,
        content_type="application/json",
        headers={"x-paystack-signature": other_sig},
    )
    assert ignore_resp.status_code == 200
    assert Purchase.query.count() == 0


def test_payment_webhook_rejects_reused_reference_for_different_student_or_video(
    monkeypatch, app, client, user_factory, tutor_factory, video_factory, purchase_factory
):
    """Replaying an existing paystack_reference with different student/video metadata returns 400."""
    app.config["PAYSTACK_API_TEST_SKEY"] = "test-paystack-secret"
    _, profile = tutor_factory(email="tutor@example.com")
    v1 = video_factory(profile, title="V1", price=2000.0)
    v2 = video_factory(profile, title="V2", price=2000.0)
    s1 = user_factory(email="s1@example.com")
    s2 = user_factory(email="s2@example.com")
    purchase_factory(s1, v1, amount_paid=2000.0, reference="ref_taken")

    raw_body = json.dumps(
        {"event": "charge.success", "data": {"reference": "ref_taken"}}
    ).encode("utf-8")
    sig = _sign_payload("test-paystack-secret", raw_body)
    monkeypatch.setattr(
        "app.videos.routes.verify_transaction",
        lambda ref: {
            "data": {
                "status": "success",
                "amount": 200000,
                "currency": "NGN",
                "metadata": {"video_id": v2.id, "student_id": s2.id},
            }
        },
    )

    resp = client.post(
        "/videos/payment_webhook",
        data=raw_body,
        content_type="application/json",
        headers={"x-paystack-signature": sig},
    )
    assert resp.status_code == 400
    assert Purchase.query.filter_by(student_id=s2.id, video_id=v2.id).count() == 0
