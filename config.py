import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URI") or "sqlite:///priority_tutor.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PAYSTACK_PUBLIC_KEY = (
        os.environ.get("PAYSTACK_PUBLIC_KEY")
        or os.environ.get("PAYSTACK_API_TEST_PKEY")
    )
    PAYSTACK_SECRET_KEY = (
        os.environ.get("PAYSTACK_SECRET_KEY")
        or os.environ.get("PAYSTACK_API_TEST_SKEY")
    )
    PAYSTACK_API_TEST_PKEY = PAYSTACK_PUBLIC_KEY
    PAYSTACK_API_TEST_SKEY = PAYSTACK_SECRET_KEY
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "app/static/avatars")
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # 2 MB upload limit
    WTF_CSRF_ENABLED = True
    WTF_CSRF_SSL_STRICT = os.environ.get("WTF_CSRF_SSL_STRICT", "true").lower() == "true"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    FRONTEND_BASE_URL = os.environ.get("FRONTEND_BASE_URL", "http://localhost:5173/")
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    ]


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test-secret-key"
    SESSION_COOKIE_SECURE = False
    PAYSTACK_PUBLIC_KEY = None
    PAYSTACK_SECRET_KEY = None
    PAYSTACK_API_TEST_PKEY = None
    PAYSTACK_API_TEST_SKEY = None