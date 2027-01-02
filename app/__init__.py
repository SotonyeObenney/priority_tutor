from flask import Flask, jsonify
from flask_wtf.csrf import CSRFError

from config import Config
from .extensions import cors, csrf, db, login_manager, migrate, limiter




def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if not app.config.get("TESTING") and not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY environment variable must be set")

    migrate.init_app(app, db)
    db.init_app(app)
    limiter.init_app(app) #Rate Limiter
    cors.init_app(
        app,
        supports_credentials=True,
        origins=app.config.get("CORS_ORIGINS", ["http://localhost:5173"]),
    )
    csrf.init_app(app)
    login_manager.init_app(app)

    @login_manager.unauthorized_handler
    def unauthorized():
        return jsonify({"error": "Unauthorized", "message": "Login required"}), 401

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return jsonify({"error": "CSRF validation failed", "message": error.description}), 400

    @app.errorhandler(429)
    def too_many(e):
      return jsonify({"error": "Too many attempts. Try again later."}), 429

    from .admin import admin as admin_blueprint
    from .auth import auth as auth_blueprint
    from .home import home as home_blueprint
    from .tutors import tutors as tutors_blueprint
    from .users import users as users_blueprint
    from .videos import videos as videos_blueprint

    app.register_blueprint(auth_blueprint, url_prefix="/auth")
    app.register_blueprint(videos_blueprint, url_prefix="/videos")
    app.register_blueprint(tutors_blueprint, url_prefix="/tutors")
    app.register_blueprint(admin_blueprint, url_prefix="/admin")
    app.register_blueprint(home_blueprint)
    app.register_blueprint(users_blueprint, url_prefix="/users")

    return app
