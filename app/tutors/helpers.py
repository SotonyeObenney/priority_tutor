from functools import wraps

from flask import abort
from flask_login import current_user


def tutor_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        profile = getattr(current_user, "tutor_profile", None)
        if current_user.is_tutor and profile and profile.is_approved:
            return func(*args, **kwargs)
        abort(403)

    return wrapper
