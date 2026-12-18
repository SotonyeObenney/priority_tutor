import pytest
from werkzeug.security import check_password_hash

from app.models import University, User


# ---------------------------------------------------------------------------
# GET /auth/me
# ---------------------------------------------------------------------------

def test_me_happy_path(user_factory, login_client, university):
    """Authenticated user receives 200 and their profile details."""
    user = user_factory(
        email="alice@example.com",
        password="secret",
        full_name="Alice Student",
        avatar_filename="avatar.png",
    )
    client = login_client("alice@example.com", "secret")

    resp = client.get("/auth/me")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "user": {
            "id": user.id,
            "email": "alice@example.com",
            "full_name": "Alice Student",
            "is_tutor": False,
            "is_admin": False,
            "university": university.name,
            "avatar_filename": "avatar.png",
        }
    }


def test_me_allows_tutor_and_admin_roles(user_factory, login_client):
    """Tutor and admin accounts can both access /auth/me with matching role flags."""
    user_factory(
        email="tutor@example.com",
        password="secret",
        full_name="Tutor User",
        is_tutor=True,
        is_admin=False,
    )
    tutor_resp = login_client("tutor@example.com", "secret").get("/auth/me")
    assert tutor_resp.status_code == 200
    assert tutor_resp.get_json()["user"]["is_tutor"] is True
    assert tutor_resp.get_json()["user"]["is_admin"] is False

    user_factory(
        email="admin@example.com",
        password="secret",
        full_name="Admin User",
        is_tutor=False,
        is_admin=True,
    )
    admin_resp = login_client("admin@example.com", "secret").get("/auth/me")
    assert admin_resp.status_code == 200
    assert admin_resp.get_json()["user"]["is_tutor"] is False
    assert admin_resp.get_json()["user"]["is_admin"] is True


def test_me_not_logged_in(client):
    """Unauthenticated request to /auth/me returns 401 JSON error."""
    resp = client.get("/auth/me")
    assert resp.status_code == 401
    assert resp.get_json() == {
        "error": "Unauthorized",
        "message": "Login required",
    }


def test_me_wrong_method(client):
    """POST /auth/me is rejected with 405 Method Not Allowed."""
    resp = client.post("/auth/me")
    assert resp.status_code == 405


# ---------------------------------------------------------------------------
# GET & POST /auth/register
# ---------------------------------------------------------------------------

def test_register_get_happy_path(client, university):
    """GET /auth/register returns 200 with all seeded universities."""
    resp = client.get("/auth/register")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "universities": [
            {
                "university_id": university.id,
                "university_name": university.name,
            }
        ]
    }


def test_register_get_empty(client):
    """GET /auth/register returns an empty universities list when none exist."""
    assert University.query.count() == 0
    resp = client.get("/auth/register")
    assert resp.status_code == 200
    assert resp.get_json() == {"universities": []}


def test_register_post_happy_path(client, university):
    """POST /auth/register creates a student user with hashed password and returns 201."""
    payload = {
        "email": "newstudent@example.com",
        "password": "strongpassword",
        "confirm_password": "strongpassword",
        "full_name": "New Student",
        "faculty": "Engineering",
        "department": "Electrical Engineering",
        "level": 300,
        "university_id": university.id,
    }
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201

    body = resp.get_json()
    assert body["message"] == "Registration successful."
    assert body["user"]["email"] == "newstudent@example.com"
    assert body["user"]["full_name"] == "New Student"

    created = User.query.filter_by(email="newstudent@example.com").first()
    assert created is not None
    assert created.is_student is True
    assert created.is_tutor is False
    assert created.is_admin is False
    assert check_password_hash(created.password_hash, "strongpassword")


def test_register_post_empty_json_object(client):
    """POST /auth/register with an empty JSON object returns 400."""
    resp = client.post("/auth/register", json={})
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Invalid or missing JSON body"}


def test_register_post_missing_required_fields(client, university):
    """POST /auth/register without email, password, or full_name returns 400."""
    resp = client.post(
        "/auth/register",
        json={
            "email": "incomplete@example.com",
            "password": "secret",
            "confirm_password": "secret",
            "faculty": "Science",
            "department": "Physics",
            "level": 100,
            "university_id": university.id,
        },
    )
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "All fields are required."}


def test_register_post_password_mismatch(client, university):
    """POST /auth/register with mismatched passwords returns 400."""
    resp = client.post(
        "/auth/register",
        json={
            "email": "mismatch@example.com",
            "password": "password1",
            "confirm_password": "password2",
            "full_name": "Mismatch User",
            "faculty": "Science",
            "department": "Math",
            "level": 100,
            "university_id": university.id,
        },
    )
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Passwords must match"}


def test_register_post_duplicate_email(client, user_factory, university):
    """POST /auth/register with an already-registered email returns 409."""
    user_factory(email="taken@example.com")
    resp = client.post(
        "/auth/register",
        json={
            "email": "taken@example.com",
            "password": "secret",
            "confirm_password": "secret",
            "full_name": "Duplicate User",
            "faculty": "Science",
            "department": "Chemistry",
            "level": 200,
            "university_id": university.id,
        },
    )
    assert resp.status_code == 409
    assert resp.get_json() == {"error": "email has already been registered"}


def test_register_post_invalid_level_or_university(client, university):
    """POST /auth/register with non-numeric level or university_id returns 409."""
    resp = client.post(
        "/auth/register",
        json={
            "email": "badint@example.com",
            "password": "secret",
            "confirm_password": "secret",
            "full_name": "Bad Int User",
            "faculty": "Science",
            "department": "Biology",
            "level": "not-a-number",
            "university_id": university.id,
        },
    )
    assert resp.status_code == 409
    assert resp.get_json() == {
        "error": "Level and university must be valid selections."
    }


def test_register_post_missing_json_body(client):
    """POST /auth/register with no JSON body should return 400."""
    resp = client.post("/auth/register")
    assert resp.status_code == 400



def test_register_post_missing_faculty_or_department(client, university):
    """POST /auth/register missing faculty or department should return 400."""
    resp = client.post(
        "/auth/register",
        json={
            "email": "nofaculty@example.com",
            "password": "secret",
            "confirm_password": "secret",
            "full_name": "No Faculty",
            "level": 100,
            "university_id": university.id,
        },
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# POST /auth/login
# ---------------------------------------------------------------------------

def test_login_happy_path(client, user_factory):
    """POST /auth/login with valid credentials returns 200 and authenticates session."""
    user = user_factory(
        email="login@example.com",
        password="correctpassword",
        full_name="Login User",
        is_tutor=True,
    )
    resp = client.post(
        "/auth/login",
        json={"email": "login@example.com", "password": "correctpassword"},
    )
    assert resp.status_code == 200
    assert resp.get_json() == {
        "message": "Login successful.",
        "user": {
            "id": user.id,
            "email": "login@example.com",
            "full_name": "Login User",
            "is_tutor": True,
        },
    }

    me_resp = client.get("/auth/me")
    assert me_resp.status_code == 200


def test_login_empty_or_missing_json(client):
    """POST /auth/login with missing or empty JSON body returns 400."""
    no_body_resp = client.post("/auth/login")
    assert no_body_resp.status_code == 400
    assert no_body_resp.get_json() == {"error": "Invalid or missing JSON body"}

    empty_resp = client.post("/auth/login", json={})
    assert empty_resp.status_code == 400
    assert empty_resp.get_json() == {"error": "Invalid or missing JSON body"}


def test_login_missing_email_or_password(client, user_factory):
    """POST /auth/login missing email or password returns 400."""
    user_factory(email="user@example.com", password="secret")

    no_pw_resp = client.post("/auth/login", json={"email": "user@example.com"})
    assert no_pw_resp.status_code == 400
    assert no_pw_resp.get_json() == {"error": "Email and password are required."}

    no_email_resp = client.post("/auth/login", json={"password": "secret"})
    assert no_email_resp.status_code == 400
    assert no_email_resp.get_json() == {"error": "Email and password are required."}


def test_login_unknown_email(client):
    """POST /auth/login with an unregistered email returns 401."""
    resp = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "anypassword"},
    )
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "No account found with that email."}


def test_login_wrong_password(client, user_factory):
    """POST /auth/login with an incorrect password returns 401."""
    user_factory(email="valid@example.com", password="rightpassword")
    resp = client.post(
        "/auth/login",
        json={"email": "valid@example.com", "password": "wrongpassword"},
    )
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Incorrect password. Please try again."}


def test_login_wrong_method(client):
    """GET /auth/login is rejected with 405 Method Not Allowed."""
    resp = client.get("/auth/login")
    assert resp.status_code == 405


# ---------------------------------------------------------------------------
# GET /auth/csrf-token & POST /auth/logout
# ---------------------------------------------------------------------------

def test_csrf_token_endpoint_returns_token(client):
    """GET /auth/csrf-token returns 200 with a CSRF token string."""
    resp = client.get("/auth/csrf-token")
    assert resp.status_code == 200
    assert isinstance(resp.get_json().get("csrf_token"), str)
    assert len(resp.get_json()["csrf_token"]) > 0


def test_logout_happy_path(user_factory, login_client):
    """POST /auth/logout clears the session and subsequent /auth/me returns 401."""
    user_factory(email="logout@example.com", password="secret")
    client = login_client("logout@example.com", "secret")

    resp = client.post("/auth/logout")
    assert resp.status_code == 200
    assert resp.get_json() == {"message": "Logged out."}

    me_resp = client.get("/auth/me")
    assert me_resp.status_code == 401


def test_logout_when_not_logged_in(client):
    """POST /auth/logout while unauthenticated still returns 200."""
    resp = client.post("/auth/logout")
    assert resp.status_code == 200
    assert resp.get_json() == {"message": "Logged out."}


def test_logout_wrong_method(client):
    """GET /auth/logout is rejected with 405 Method Not Allowed."""
    resp = client.get("/auth/logout")
    assert resp.status_code == 405
