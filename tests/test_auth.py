"""
Tests for User Authentication flows, OTP Email Verification, and Password Reset
"""
from unittest.mock import patch
from app import db
from app.models import User, OTPVerification


def test_register_and_verify_otp_flow(client, app):
    # Mock OTP generator so we know the exact code to test
    with patch('app.utils.email_service.generate_otp', return_value='123456'):
        # Step 1: Fill registration form
        response = client.post('/register', data={
            'username': 'newuser',
            'email': 'newuser@domain.com',
            'password': 'Password123',
            'confirm_password': 'Password123'
        }, follow_redirects=True)

        assert response.status_code == 200
        assert b'Verify Your Email' in response.data

        # Verify user does not exist in DB yet before OTP confirmation
        with app.app_context():
            assert User.query.filter_by(username='newuser').first() is None

        # Step 2: Invalid OTP check
        invalid_resp = client.post('/verify-otp', data={'otp': '999999'}, follow_redirects=True)
        assert b'Invalid verification code' in invalid_resp.data

        # Step 3: Valid OTP confirmation
        valid_resp = client.post('/verify-otp', data={'otp': '123456'}, follow_redirects=True)
        assert valid_resp.status_code == 200
        assert b'Email verified and account created successfully' in valid_resp.data

        # Verify user is now created in DB with categories and account
        with app.app_context():
            user = User.query.filter_by(username='newuser').first()
            assert user is not None
            assert user.is_verified is True
            assert user.categories.count() >= 14
            assert user.accounts.count() >= 1


def test_register_duplicate_email(client, test_user):
    response = client.post('/register', data={
        'username': 'differentuser',
        'email': 'test@example.com',
        'password': 'Password123',
        'confirm_password': 'Password123'
    }, follow_redirects=True)

    assert b'Email is already registered' in response.data


def test_update_profile_username(auth_client, app, test_user):
    # Test user can edit their display name
    response = auth_client.post('/profile', data={
        'username': 'New Updated Name',
        'currency': '₹'
    }, follow_redirects=True)

    assert response.status_code == 200
    assert b'Profile updated successfully' in response.data

    with app.app_context():
        u = db.session.get(User, test_user)
        assert u.username == 'New Updated Name'


def test_forgot_and_reset_password_flow(client, app, test_user):
    with patch('app.utils.email_service.generate_otp', return_value='654321'):
        # Step 1: Request reset
        req_resp = client.post('/forgot-password', data={
            'email': 'test@example.com'
        }, follow_redirects=True)
        assert req_resp.status_code == 200
        assert b'Reset Password' in req_resp.data

        # Step 2: Submit OTP and new password
        reset_resp = client.post('/reset-password', data={
            'otp': '654321',
            'password': 'BrandNewPassword123!',
            'confirm_password': 'BrandNewPassword123!'
        }, follow_redirects=True)
        assert reset_resp.status_code == 200
        assert b'Password reset successfully' in reset_resp.data

        # Step 3: Verify login with new password works
        login_resp = client.post('/login', data={
            'username': 'testuser',
            'password': 'BrandNewPassword123!'
        }, follow_redirects=True)
        assert b'Welcome back' in login_resp.data


def test_login_and_logout(client, test_user):
    # Valid login
    login_resp = client.post('/login', data={
        'username': 'testuser',
        'password': 'Secret123!'
    }, follow_redirects=True)
    assert login_resp.status_code == 200
    assert login_resp.request.path == '/dashboard'
    assert b'Welcome back' in login_resp.data

    # Logout must clear both session and remember_token cookies and land on /login
    logout_resp = client.get('/logout', follow_redirects=True)
    assert logout_resp.status_code == 200
    assert logout_resp.request.path == '/login'
    assert b'Sign In' in logout_resp.data
    assert b'You have been logged out' in logout_resp.data

    # Verify protected routes remain inaccessible after logout
    dash_after_logout = client.get('/dashboard', follow_redirects=False)
    assert dash_after_logout.status_code == 302
    assert '/login' in dash_after_logout.headers['Location']

    # Unregistered user login redirect to register
    unregistered_resp = client.post('/login', data={
        'email': 'unknown_person@example.com',
        'password': 'AnyPassword123!'
    }, follow_redirects=True)
    assert unregistered_resp.status_code == 200
    assert b'No account found with this email' in unregistered_resp.data
    assert b'unknown_person@example.com' in unregistered_resp.data


def test_unauthorized_access(client):
    response = client.get('/transactions', follow_redirects=True)
    assert b'Please log in to access this page' in response.data


def test_persistent_session_and_remember_cookie(client, test_user):
    # Log in and check that remember_token and persistent session cookies are issued
    response = client.post('/login', data={
        'username': 'testuser',
        'password': 'Secret123!'
    }, follow_redirects=False)

    assert response.status_code == 302
    set_cookie_headers = response.headers.getlist('Set-Cookie')
    assert any('remember_token=' in cookie for cookie in set_cookie_headers)

    # Simulate browser restart clearing only temporary state while keeping remember_token
    client.delete_cookie('session')
    dash_resp = client.get('/dashboard', follow_redirects=False)
    assert dash_resp.status_code == 200

    # Explicit logout must revoke remember_token cleanly
    raw_logout = client.get('/logout', follow_redirects=False)
    assert raw_logout.status_code == 302
    assert '/login' in raw_logout.headers['Location']
    logout_cookies = raw_logout.headers.getlist('Set-Cookie')
    assert any('remember_token=;' in c and 'Max-Age=0' in c for c in logout_cookies)
