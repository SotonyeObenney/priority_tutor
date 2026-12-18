import os
from datetime import datetime as dt

from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import TutorProfile, University, User, Video

app = create_app()

seed_password = os.environ.get("SEED_TUTOR_PASSWORD")
if not seed_password:
    raise RuntimeError("Set SEED_TUTOR_PASSWORD in your environment before running seed.py")

with app.app_context():
    if not University.query.first():
        uni = University(name="Default University", country="Nigeria")
        db.session.add(uni)
        db.session.flush()
        university_id = uni.id
    else:
        university_id = University.query.first().id

    new_user = User(
        email="tutor1@email.com",
        password_hash=generate_password_hash(seed_password),
        full_name="Tutor 1",
        faculty="Computing",
        department="Computer Science",
        level=300,
        university_id=university_id,
        is_student=True,
        is_tutor=True,
        is_admin=False,
    )
    db.session.add(new_user)
    db.session.flush()

    new_tutor = TutorProfile(
        user_id=new_user.id,
        bio="I like teaching",
        courses="COS 202, PHY 102, MTH 102, BUS 202",
        is_approved=True,
    )
    db.session.add(new_tutor)
    db.session.flush()

    sample_videos = [
        Video(
            tutor_id=new_tutor.id,
            title="Test video for tutor profile 11",
            description="Learn to code",
            youtube_url="https://www.youtube.com/watch?v=AJbJYwEduso",
            course_code="COS 202",
            created_at=dt.now(),
        ),
        Video(
            tutor_id=new_tutor.id,
            title="COS 302 Sample",
            description="Learn to code",
            youtube_url="https://www.youtube.com/watch?v=AJbJYwEduso",
            course_code="COS 302",
            created_at=dt.now(),
        ),
    ]
    db.session.add_all(sample_videos)
    db.session.commit()
