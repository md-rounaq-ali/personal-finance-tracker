"""
Personal Finance Tracker — Application Factory
"""
import threading
from flask import Flask, render_template, session, request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager, user_loaded_from_cookie
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import Config

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'info'
login_manager.session_protection = 'basic'
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=["1000 per day", "200 per hour"])


def _on_user_loaded_from_cookie(sender, user):
    session.permanent = True
    session['_remember'] = 'set'


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Trust reverse proxy headers (X-Forwarded-For / X-Forwarded-Proto) on Render
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.transactions import transactions_bp
    from app.routes.categories import categories_bp
    from app.routes.accounts import accounts_bp
    from app.routes.reports import reports_bp
    from app.routes.budgets import budgets_bp
    from app.routes.api import api_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(accounts_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp, url_prefix='/api/v1')

    # Exempt REST API from CSRF token requirements (API clients use JSON/Auth)
    csrf.exempt(api_bp)

    # Keep sessions restored from remember-me cookies permanent and refresh cookie
    @app.before_request
    def ensure_permanent_session():
        if session.get('_user_id') and not session.permanent:
            session.permanent = True

    user_loaded_from_cookie.connect(_on_user_loaded_from_cookie, sender=app)

    # Defer schema auto-sync to first non-health request so Gunicorn binds $PORT immediately on cold wake
    schema_state = {'done': False, 'lock': threading.Lock()}
    skip_sync_paths = ('/ping', '/health', '/api/health', '/api/v1/ping', '/api/v1/health', '/robots.txt', '/sitemap.xml')

    @app.before_request
    def ensure_schema_synced():
        if schema_state['done'] or app.config.get('TESTING'):
            return
        if request.path.startswith('/static/') or request.path in skip_sync_paths:
            return
        with schema_state['lock']:
            if schema_state['done']:
                return
            schema_state['done'] = True
            try:
                from sqlalchemy import inspect, text
                needs_sync = False
                try:
                    db.session.execute(text("SELECT is_admin, is_verified FROM users LIMIT 1"))
                    db.session.execute(text("SELECT 1 FROM otp_verifications LIMIT 1"))
                except Exception as check_err:
                    db.session.rollback()
                    err_msg = str(check_err).lower()
                    conn_failures = ("can't connect", "timed out", "connection refused", "lost connection", "10013", "2003", "2013")
                    if any(marker in err_msg for marker in conn_failures):
                        app.logger.warning(f"Database unavailable during startup sync check: {check_err}")
                    else:
                        needs_sync = True

                if needs_sync:
                    db.create_all()
                    inspector = inspect(db.engine)
                    if 'users' in inspector.get_table_names():
                        cols = [c['name'] for c in inspector.get_columns('users')]
                        with db.engine.connect() as conn:
                            if 'is_admin' not in cols:
                                conn.execute(text("ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT FALSE;"))
                                conn.commit()
                            if 'is_verified' not in cols:
                                conn.execute(text("ALTER TABLE users ADD COLUMN is_verified BOOLEAN DEFAULT TRUE;"))
                                conn.commit()
            except Exception as e:
                app.logger.warning(f"Database schema auto-sync notice: {e}")
            finally:
                db.session.remove()

    # Context processor — inject current year for templates
    @app.context_processor
    def inject_globals():
        from datetime import datetime
        return dict(current_year=datetime.now().year)

    # Error handlers
    @app.errorhandler(400)
    def bad_request(error):
        return render_template('errors/400.html', error=error), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template('errors/403.html', error=error), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html', error=error), 404

    @app.errorhandler(429)
    def ratelimit_handler(e):
        return render_template('errors/429.html', error=e), 429

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template('errors/500.html', error=error), 500

    return app
