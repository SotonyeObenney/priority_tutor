from app.models import TutorProfile, User


# ---------------------------------------------------------------------------
# GET /admin/applications
# ---------------------------------------------------------------------------

def test_admin_applications_happy_path_filters_unapproved(
    user_factory, tutor_factory, login_client
):
    """Admin receives 200 with only unapproved tutor applications."""
    _, pending_profile = tutor_factory(
        email="pending@example.com",
        full_name="Pending Tutor",
        bio="Teach physics",
        courses="PHY 101",
        is_approved=False,
        is_tutor=False,
    )
    tutor_factory(
        email="approved@example.com",
        full_name="Approved Tutor",
        bio="Teach chem",
        courses="CHM 101",
        is_approved=True,
        is_tutor=True,
    )
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    resp = client.get("/admin/applications")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "applications": [
            {
                "tutor_id": pending_profile.id,
                "tutor_name": "Pending Tutor",
                "bio": "Teach physics",
                "courses": "PHY 101",
            }
        ]
    }


def test_admin_applications_empty_when_none_pending(user_factory, login_client):
    """Admin receives 200 with an empty applications list when none are pending."""
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    resp = client.get("/admin/applications")
    assert resp.status_code == 200
    assert resp.get_json() == {"applications": []}


def test_admin_applications_not_logged_in(client):
    """Unauthenticated GET /admin/applications returns 401."""
    resp = client.get("/admin/applications")
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Unauthorized", "message": "Login required"}


def test_admin_applications_wrong_role_student_and_tutor_forbidden(
    user_factory, tutor_factory, login_client
):
    """Non-admin student and tutor accounts receive 403 on GET /admin/applications."""
    user_factory(email="student@example.com", password="pw", is_admin=False)
    assert login_client("student@example.com", "pw").get("/admin/applications").status_code == 403

    tutor_user, _ = tutor_factory(email="tutor@example.com", password="pw", is_tutor=True)
    assert login_client(tutor_user.email, "pw").get("/admin/applications").status_code == 403


def test_admin_applications_wrong_method(user_factory, login_client):
    """POST /admin/applications is rejected with 405 Method Not Allowed."""
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    assert client.post("/admin/applications").status_code == 405


# ---------------------------------------------------------------------------
# GET /admin/approve/<int:tutor_id>
# ---------------------------------------------------------------------------

def test_admin_approve_happy_path(user_factory, tutor_factory, login_client):
    """Admin approves a pending tutor profile, setting is_approved and user.is_tutor to True."""
    applicant, profile = tutor_factory(
        email="applicant@example.com",
        is_approved=False,
        is_tutor=False,
    )
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    resp = client.post(f"/admin/approve/{profile.id}")
    assert resp.status_code == 201
    assert resp.get_json() == {"message": "Tutor profile approved."}
    assert profile.is_approved is True
    assert applicant.is_tutor is True


def test_admin_approve_not_logged_in(client, tutor_factory):
    """Unauthenticated GET /admin/approve/<tutor_id> returns 401."""
    _, profile = tutor_factory(email="applicant@example.com", is_approved=False, is_tutor=False)
    resp = client.post(f"/admin/approve/{profile.id}")
    assert resp.status_code == 401

#The tests here are failing downwards

def test_admin_approve_wrong_role_forbidden(user_factory, tutor_factory, login_client):
    """Non-admin student and tutor receive 403 and leave profile unapproved."""
    applicant, profile = tutor_factory(
        email="applicant@example.com",
        is_approved=False,
        is_tutor=False,
    )
    user_factory(email="student@example.com", password="pw", is_admin=False)
    assert (
        login_client("student@example.com", "pw").post(f"/admin/approve/{profile.id}").status_code
        == 403
    )

    other_tutor, _ = tutor_factory(email="tutor@example.com", password="pw", is_tutor=True)
    assert (
        login_client(other_tutor.email, "pw").post(f"/admin/approve/{profile.id}").status_code
        == 403
    )
    assert profile.is_approved is False
    assert applicant.is_tutor is False


def test_admin_approve_bad_or_missing_id_and_wrong_method(user_factory, tutor_factory, login_client):
    """Missing, non-existent, or non-integer tutor_id returns 404; GET returns 405."""
    _, profile = tutor_factory(email="applicant@example.com", is_approved=False, is_tutor=False)
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    assert client.post("/admin/approve/99999").status_code == 404
    assert client.post("/admin/approve/not-an-id").status_code == 404
    assert client.post("/admin/approve/").status_code == 404
    assert client.get(f"/admin/approve/{profile.id}").status_code == 405


# ---------------------------------------------------------------------------
# GET /admin/reject/<int:tutor_id>
# ---------------------------------------------------------------------------

def test_admin_reject_happy_path(user_factory, tutor_factory, login_client):
    """Admin rejects a tutor application, deleting TutorProfile while keeping the User."""
    applicant, profile = tutor_factory(
        email="applicant@example.com",
        is_approved=False,
        is_tutor=False,
    )
    profile_id = profile.id
    applicant_id = applicant.id
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    resp = client.post(f"/admin/reject/{profile_id}")
    assert resp.status_code == 201
    assert resp.get_json() == {"message": "Tutor profile rejected."}
    assert TutorProfile.query.get(profile_id) is None
    assert User.query.get(applicant_id) is not None


def test_admin_reject_not_logged_in(client, tutor_factory):
    """Unauthenticated GET /admin/reject/<tutor_id> returns 401."""
    _, profile = tutor_factory(email="applicant@example.com", is_approved=False, is_tutor=False)
    resp = client.post(f"/admin/reject/{profile.id}")
    assert resp.status_code == 401


def test_admin_reject_wrong_role_forbidden(user_factory, tutor_factory, login_client):
    """Non-admin student and tutor receive 403 and do not delete the TutorProfile."""
    _, profile = tutor_factory(
        email="applicant@example.com",
        is_approved=False,
        is_tutor=False,
    )
    user_factory(email="student@example.com", password="pw", is_admin=False)
    assert (
        login_client("student@example.com", "pw").post(f"/admin/reject/{profile.id}").status_code
        == 403
    )

    other_tutor, _ = tutor_factory(email="tutor@example.com", password="pw", is_tutor=True)
    assert (
        login_client(other_tutor.email, "pw").post(f"/admin/reject/{profile.id}").status_code
        == 403
    )
    assert TutorProfile.query.get(profile.id) is not None


def test_admin_reject_bad_or_missing_id_and_wrong_method(user_factory, tutor_factory, login_client):
    """Missing, non-existent, or non-integer tutor_id returns 404; DELETE returns 405."""
    _, profile = tutor_factory(email="applicant@example.com", is_approved=False, is_tutor=False)
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    assert client.post("/admin/reject/99999").status_code == 404
    assert client.post("/admin/reject/not-an-id").status_code == 404
    assert client.post("/admin/reject/").status_code == 404
    assert client.delete(f"/admin/reject/{profile.id}").status_code == 405


def test_admin_reject_approved_profile_returns_409(user_factory, tutor_factory, login_client):
    """Admin cannot reject/delete an already-approved tutor profile (409)."""
    _, profile = tutor_factory(
        email="approved@example.com",
        is_approved=True,
        is_tutor=True,
    )
    user_factory(email="admin@example.com", password="pw", is_admin=True)
    client = login_client("admin@example.com", "pw")

    resp = client.post(f"/admin/reject/{profile.id}")
    assert resp.status_code == 409
    assert TutorProfile.query.get(profile.id) is not None
