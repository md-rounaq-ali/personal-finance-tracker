"""
Application Configuration — loads from .env
"""
import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'fintrack-dev-insecure-secret-key-change-in-prod')
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL',
        'mysql+pymysql://root:tabras@localhost:3306/personal_finance_tracker'
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 3,
        'max_overflow': 2,
        'pool_timeout': 10,
        'pool_recycle': 280,
        'pool_pre_ping': True,
        'connect_args': {
            'connect_timeout': 5,
            'read_timeout': 15,
            'write_timeout': 15,
        },
    }

    # Security & Cookie flags
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    # Enable secure cookie when running with HTTPS (e.g. Render)
    SESSION_COOKIE_SECURE = os.environ.get('RENDER', '').lower() in ('true', '1')

    # Session & Remember-Me Lifetime Configuration (60 Days Persistent Login)
    PERMANENT_SESSION_LIFETIME = timedelta(days=60)
    REMEMBER_COOKIE_DURATION = timedelta(days=60)
    REMEMBER_COOKIE_REFRESH_EACH_REQUEST = False
    SESSION_REFRESH_EACH_REQUEST = True
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_SECURE = os.environ.get('RENDER', '').lower() in ('true', '1')

    # Rate limiting defaults
    RATELIMIT_DEFAULT = "1000 per day, 200 per hour"
    RATELIMIT_STORAGE_URI = "memory://"


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
