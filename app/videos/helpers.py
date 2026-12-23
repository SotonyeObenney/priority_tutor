from urllib.parse import parse_qs, urlparse
import re

from sqlalchemy import func

from ..models import Purchase, Review, Video


def can_access_video(user: object, video: object) -> tuple[bool, bool, str]:
    """Return (has_access, is_owner, reason_message) for a user and video."""
    video_id = video.id
    user_id = user.id
    tutor_id = video.tutor.user_id

    if user_id == tutor_id:
        return True, True, "Owner of the Video"
    if video.is_free:
        return True, False, "Video Free"
    if Purchase.query.filter_by(student_id=user_id, video_id=video_id).first():
        return True, False, "Video Paid for"
    return False, False, "Purchase required"


def extract_video_id(url: str) -> str | None:
    """Extract the 11-character YouTube video ID from any standard YouTube URL style."""
    if not url:
        return None

    url = url.strip()

    regex_patterns = [
        r"youtu\.be/([^?&\s]+)",
        r"youtube\.com/embed/([^?&\s]+)",
        r"youtube\.com/shorts/([^?&\s]+)",
        r"youtube\.com/v/([^?&\s]+)",
    ]

    for pattern in regex_patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)[:11]

    try:
        parsed_url = urlparse(url)
        if "youtube.com" in parsed_url.netloc:
            query_params = parse_qs(parsed_url.query)
            if "v" in query_params:
                return query_params["v"][0][:11]
    except Exception:
        pass

    return None


def recalculate_tutor_rating(video: object, db_object: object):
    """Recalculate a tutor's average rating and total review count in SQL."""
    avg_rating, total_reviews = (
        db_object.session.query(func.avg(Review.rating), func.count(Review.id))
        .join(Video, Review.video_id == Video.id)
        .filter(Video.tutor_id == video.tutor_id)
        .one()
    )

    video.tutor.total_reviews = total_reviews or 0
    video.tutor.avg_rating = float(avg_rating) if avg_rating is not None else 0.0
    db_object.session.commit()
