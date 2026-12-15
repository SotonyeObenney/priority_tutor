import pytest

from app.extensions import db
from app.models import Review, TutorProfile


# ---------------------------------------------------------------------------
# GET /tutors/<int:user_id>
# ---------------------------------------------------------------------------

def test_tutor_profile_happy_path(
    user_factory, tutor_factory, video_factory, login_client
):
    """Authenticated user retrieves a tutor's profile info and uploaded videos (200)."""
    tutor_user, profile = tutor_factory(
        email="tutor@example.com",
        full_name="Grace Hopper",
        bio="Compiler pioneer",
        courses="COS 202, COS 301",
        is_approved=True,
    )
    profile.avg_rating = 4.5
    profile.total_reviews = 2
    db.session.commit()

    video = video_factory(profile, title="Compilers 101", course_code="COS 301")
    user_factory(email="viewer@example.com", password="pw")
    client = login_client("viewer@example.com", "pw")

    resp = client.get(f"/tutors/{tutor_user.id}")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "tutor_info": {
            "name": "Grace Hopper",
            "department": "Computer Science",
            "level": 200,
            "bio": "Compiler pioneer",
            "courses": "COS 202, COS 301",
            "is_approved": True,
            "avg_rating": 4.5,
            "total_reviews": 2,
        },
        "tutor_videos": [
            {
                "id": video.id,
                "title": "Compilers 101",
                "course_code": "COS 301",
            }
        ],
    }


def test_tutor_profile_not_logged_in(client, tutor_factory):
    """Unauthenticated GET /tutors/<user_id> returns 401."""
    tutor_user, _ = tutor_factory(email="tutor@example.com")
    resp = client.get(f"/tutors/{tutor_user.id}")
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Unauthorized", "message": "Login required"}


def test_tutor_profile_missing_tutor_or_bad_user_id(user_factory, login_client):
    """Non-tutor user_id, missing user_id, or non-integer id returns 404; POST returns 405."""
    non_tutor = user_factory(email="plainstudent@example.com", password="pw")
    client = login_client("plainstudent@example.com", "pw")

    assert client.get(f"/tutors/{non_tutor.id}").status_code == 404
    assert client.get("/tutors/99999").status_code == 404
    assert client.get("/tutors/not-an-id").status_code == 404
    assert client.post(f"/tutors/{non_tutor.id}").status_code == 405


# ---------------------------------------------------------------------------
# POST /tutors/apply
# ---------------------------------------------------------------------------

def test_tutor_apply_happy_path(user_factory, login_client):
    """Authenticated student without a TutorProfile can apply (201, is_approved=False)."""
    student = user_factory(email="applicant@example.com", password="pw")
    client = login_client("applicant@example.com", "pw")

    resp = client.post(
        "/tutors/apply",
        json={"bio": "I love teaching math.", "courses": "MTH 101, MTH 201"},
    )
    assert resp.status_code == 201
    assert resp.get_json() == {"message": "Application submitted"}

    profile = TutorProfile.query.filter_by(user_id=student.id).first()
    assert profile is not None
    assert profile.bio == "I love teaching math."
    assert profile.courses == "MTH 101, MTH 201"
    assert profile.is_approved is False


def test_tutor_apply_not_logged_in(client):
    """Unauthenticated POST /tutors/apply returns 401."""
    resp = client.post("/tutors/apply", json={"bio": "Bio", "courses": "COS 101"})
    assert resp.status_code == 401


def test_tutor_apply_already_has_profile_forbidden(tutor_factory, login_client):
    """User who already has a TutorProfile receives 403 when applying again."""
    tutor_user, _ = tutor_factory(email="existing@example.com", password="pw")
    client = login_client(tutor_user.email, "pw")

    resp = client.post(
        "/tutors/apply",
        json={"bio": "Second bio", "courses": "PHY 101"},
    )
    assert resp.status_code == 403
    assert resp.get_json() == {"error": "You are already registered to be a tutor"}


def test_tutor_apply_wrong_method(user_factory, login_client):
    """GET /tutors/apply is rejected with 405 Method Not Allowed."""
    user_factory(email="applicant@example.com", password="pw")
    client = login_client("applicant@example.com", "pw")

    assert client.get("/tutors/apply").status_code == 405


@pytest.mark.xfail(
    raises=AttributeError,
    strict=True,
    reason="tutors.apply calls data.get('bio') when request.get_json(silent=True) is None",
)
def test_tutor_apply_missing_json_body(user_factory, login_client):
    """POST /tutors/apply with no JSON body should return 400."""
    user_factory(email="applicant@example.com", password="pw")
    client = login_client("applicant@example.com", "pw")

    resp = client.post("/tutors/apply")
    assert resp.status_code == 400


@pytest.mark.xfail(
    raises=TypeError,
    strict=True,
    reason="tutors.apply has no else return when ApplyForm.validate_on_submit() is False",
)
def test_tutor_apply_missing_fields(user_factory, login_client):
    """POST /tutors/apply missing bio or courses should return 400."""
    user_factory(email="applicant@example.com", password="pw")
    client = login_client("applicant@example.com", "pw")

    resp = client.post("/tutors/apply", json={"bio": "Only bio"})
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# GET /tutors/dashboard
# ---------------------------------------------------------------------------

def test_tutor_dashboard_happy_path_aggregates_metrics(
    user_factory, tutor_factory, video_factory, purchase_factory, login_client
):
    """Authenticated tutor gets 200 with video count, earnings, views, reviews, and video list."""
    tutor_user, profile = tutor_factory(email="tutor@example.com", password="pw")
    v1 = video_factory(profile, title="Video 1", course_code="COS 101", price=1500.0)
    v2 = video_factory(profile, title="Video 2", course_code="COS 102", price=2000.0)
    v1.view_count = 4
    v2.view_count = 6

    student1 = user_factory(email="s1@example.com")
    student2 = user_factory(email="s2@example.com")
    purchase_factory(student1, v1, amount_paid=1500.0, reference="ref_dash_1")
    purchase_factory(student2, v2, amount_paid=2000.0, reference="ref_dash_2")

    db.session.add(Review(video_id=v1.id, student_id=student1.id, rating=5, comment="Great"))
    db.session.add(Review(video_id=v2.id, student_id=student2.id, rating=4, comment="Good"))
    db.session.commit()

    client = login_client(tutor_user.email, "pw")
    resp = client.get("/tutors/dashboard")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "video_count": 2,
        "amount_paid": 3500.0,
        "total_view_count": 10,
        "review_count": 2,
        "tutor_videos": [
            {"id": v1.id, "title": "Video 1", "course_code": "COS 101", "views": 4},
            {"id": v2.id, "title": "Video 2", "course_code": "COS 102", "views": 6},
        ],
    }


def test_tutor_dashboard_empty_videos(tutor_factory, login_client):
    """Authenticated tutor with no videos receives zeroed totals and empty tutor_videos."""
    tutor_user, _ = tutor_factory(email="newtutor@example.com", password="pw")
    client = login_client(tutor_user.email, "pw")

    resp = client.get("/tutors/dashboard")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "video_count": 0,
        "amount_paid": 0,
        "total_view_count": 0,
        "review_count": 0,
        "tutor_videos": [],
    }


def test_tutor_dashboard_not_logged_in(client):
    """Unauthenticated GET /tutors/dashboard returns 401."""
    resp = client.get("/tutors/dashboard")
    assert resp.status_code == 401


def test_tutor_dashboard_wrong_role_student_and_admin_forbidden(user_factory, login_client):
    """Non-tutor student and non-tutor admin receive 403 on GET /tutors/dashboard."""
    user_factory(email="student@example.com", password="pw", is_tutor=False, is_admin=False)
    assert login_client("student@example.com", "pw").get("/tutors/dashboard").status_code == 403

    user_factory(email="admin@example.com", password="pw", is_tutor=False, is_admin=True)
    assert login_client("admin@example.com", "pw").get("/tutors/dashboard").status_code == 403


def test_tutor_dashboard_wrong_method(tutor_factory, login_client):
    """POST /tutors/dashboard is rejected with 405 Method Not Allowed."""
    tutor_user, _ = tutor_factory(email="tutor@example.com", password="pw")
    client = login_client(tutor_user.email, "pw")

    assert client.post("/tutors/dashboard").status_code == 405
