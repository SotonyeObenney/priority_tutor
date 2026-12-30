
from flask import current_app
from ..extensions import db
from ..models import User

from itsdangerous import URLSafeTimedSerializer, BadSignature

def serializer():
    return URLSafeTimedSerializer(
        current_app.config["SECRET_KEY"], salt="password-reset")

def make_reset_token(user):
    return serializer().dumps(
        {"id": user.id, "pw": user.password_hash[-10:]})

def read_reset_token(token):
    try:
        data = serializer().loads(token, max_age=1800)
    except BadSignature:
        return None
    user = db.session.get(User, data["id"])
    if not user or user.password_hash[-10:] != data["pw"]:
        return None
    return user


