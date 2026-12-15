import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Purchase, TutorProfile, University, User, Video
from config import TestConfig


@pytest.fixture
def app():
    """Create a Flask app configured with an isolated in-memory SQLite test database."""
    flask_app = create_app(TestConfig)
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """Return a Flask test client bound to the test application."""
    return app.test_client()


@pytest.fixture
def university(app):
    """Seed and return a default University record in the test database."""
    uni = University(name="Test University", country="Nigeria")
    db.session.add(uni)
    db.session.commit()
    return uni


@pytest.fixture
def user_factory(app, university):
    """Return a factory function that creates and persists User records."""
    def _create_user(
        email="student@example.com",
        password="password123",
        full_name="Test Student",
        faculty="Science",
        department="Computer Science",
        level=200,
        university_id=None,
        is_student=True,
        is_tutor=False,
        is_admin=False,
        avatar_filename=None,
    ):
        user = User(
            email=email,
            password_hash=generate_password_hash(password),
            full_name=full_name,
            faculty=faculty,
            department=department,
            level=level,
            university_id=university_id or university.id,
            is_student=is_student,
            is_tutor=is_tutor,
            is_admin=is_admin,
            avatar_filename=avatar_filename,
        )
        db.session.add(user)
        db.session.commit()
        return user

    return _create_user


@pytest.fixture
def login_client(client):
    """Return a helper that logs a user in via POST /auth/login."""
    def _login(email, password):
        resp = client.post(
            "/auth/login",
            json={"email": email, "password": password},
        )
        assert resp.status_code == 200
        return client

    return _login


@pytest.fixture
def tutor_factory(user_factory):
    """Return a factory function that creates a tutor User and TutorProfile."""
    def _create_tutor(
        email="tutor@example.com",
        password="password123",
        full_name="Test Tutor",
        bio="Experienced tutor",
        courses="COS 202, MTH 101",
        is_approved=True,
        is_tutor=True,
    ):
        user = user_factory(
            email=email,
            password=password,
            full_name=full_name,
            is_student=True,
            is_tutor=is_tutor,
            is_admin=False,
        )
        profile = TutorProfile(
            user_id=user.id,
            bio=bio,
            courses=courses,
            is_approved=is_approved,
        )
        db.session.add(profile)
        db.session.commit()
        return user, profile

    return _create_tutor


@pytest.fixture
def video_factory(app):
    """Return a factory function that creates and persists Video records."""
    def _create_video(
        tutor_profile,
        title="Sample Lecture",
        description="Lecture description",
        youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        course_code="COS 202",
        is_free=False,
        price=1500.0,
    ):
        video = Video(
            tutor_id=tutor_profile.id,
            title=title,
            description=description,
            youtube_url=youtube_url,
            course_code=course_code,
            is_free=is_free,
            price=price,
        )
        db.session.add(video)
        db.session.commit()
        return video

    return _create_video


@pytest.fixture
def purchase_factory(app):
    """Return a factory function that creates and persists Purchase records."""
    def _create_purchase(student, video, amount_paid=1500.0, reference="ref_default"):
        purchase = Purchase(
            student_id=student.id,
            video_id=video.id,
            amount_paid=amount_paid,
            paystack_reference=reference,
        )
        db.session.add(purchase)
        db.session.commit()
        return purchase

    return _create_purchase
