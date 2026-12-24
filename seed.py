import os

from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import TutorProfile, University, User, Video

app = create_app()

admin_password = os.environ.get("SEED_ADMIN_PASSWORD")
tutor_password = os.environ.get("SEED_TUTOR_PASSWORD")
if not admin_password or not tutor_password:
    raise RuntimeError("Set SEED_ADMIN_PASSWORD and SEED_TUTOR_PASSWORD")


def get_or_create(model, lookup, **extra):
    """Return the row matching lookup. Create it only if it does not exist."""
    row = model.query.filter_by(**lookup).first()
    if row is None:
        row = model(**lookup, **extra)
        db.session.add(row)
        db.session.flush()  # gives the new row its id before the commit
    return row


with app.app_context():
    universities = [
        get_or_create(University, {"name": name}, country="Nigeria")
        for name in ["Test University A", "Test University B", "Test University C"]
    ]

    profile = {
        "faculty": "Computing",
        "department": "Software Engineering",
        "level": 300,
        "university_id": universities[0].id,
    }

    get_or_create(
        User, {"email": "admin@email.com"},
        password_hash=generate_password_hash(admin_password),
        full_name="Test Admin", is_admin=True, **profile,
    )
    tutor_user = get_or_create(
        User, {"email": "tutor1@email.com"},
        password_hash=generate_password_hash(tutor_password),
        full_name="Test Tutor", is_tutor=True, **profile,
    )
    tutor = get_or_create(
        TutorProfile, {"user_id": tutor_user.id},
        bio="I like teaching", courses="COS 202, COS 302", is_approved=True,
    )

    for title, course, is_free, price in [
        ("Free sample", "COS 202", True, 0),
        ("Paid sample", "COS 302", False, 500),
    ]:
        get_or_create(
            Video, {"tutor_id": tutor.id, "title": title},
            course_code=course, description="Test video",
            youtube_url="https://www.youtube.com/watch?v=AJbJYwEduso",
            is_free=is_free, price=price,
        )

    db.session.commit()
    print("Seeding done")