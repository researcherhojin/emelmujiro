from datetime import timedelta
from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

# Disable throttling for all tests to avoid rate-limit interference
NO_THROTTLE = {
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {},
}


class AuthenticationAPITestCase(APITestCase):
    """Tests for Authentication API endpoints"""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="testuser", email="test@example.com", password="testpass12345")

    def test_user_login(self):
        """Test user login"""
        url = reverse("login")
        data = {"username": "testuser", "password": "testpass12345"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertIn("user", response.data)
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        # Tokens are now in httpOnly cookies only
        self.assertIn("access_token", response.cookies)
        self.assertIn("refresh_token", response.cookies)

    def test_login_with_email(self):
        """Test login using email instead of username"""
        url = reverse("login")
        data = {"username": "test@example.com", "password": "testpass12345"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertIn("user", response.data)
        # Tokens are now in httpOnly cookies only
        self.assertIn("access_token", response.cookies)

    def test_invalid_login(self):
        """Test login with invalid credentials"""
        url = reverse("login")
        data = {"username": "testuser", "password": "wrongpassword"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_nonexistent_email(self):
        """Test login with non-existent email"""
        url = reverse("login")
        data = {"username": "nobody@example.com", "password": "testpass12345"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_missing_fields(self):
        """Test login with missing fields"""
        url = reverse("login")
        data = {"username": "testuser"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_get_user_authenticated(self):
        """Test getting user info when authenticated"""
        self.client.force_authenticate(user=self.user)
        url = reverse("get_user")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(response.data["username"], "testuser")
        self.assertEqual(response.data["email"], "test@example.com")

    def test_get_user_unauthenticated(self):
        """Test getting user info when not authenticated"""
        url = reverse("get_user")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_update_user(self):
        """Test updating user info"""
        self.client.force_authenticate(user=self.user)
        url = reverse("update_user")
        data = {"first_name": "Updated", "last_name": "Name"}
        response: Response = self.client.put(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertEqual(self.user.last_name, "Name")

    def test_update_user_email(self):
        """Test updating user email"""
        self.client.force_authenticate(user=self.user)
        url = reverse("update_user")
        data = {"email": "newemail@example.com"}
        response: Response = self.client.put(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "newemail@example.com")

    def test_update_user_duplicate_email(self):
        """Test updating to an email already in use"""
        User.objects.create_user(username="other", email="taken@example.com", password="testpass12345")
        self.client.force_authenticate(user=self.user)
        url = reverse("update_user")
        data = {"email": "taken@example.com"}
        response: Response = self.client.put(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_user_unauthenticated(self):
        """Test updating user info when not authenticated"""
        url = reverse("update_user")
        data = {"first_name": "Hacker"}
        response: Response = self.client.put(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password(self):
        """Test changing password"""
        self.client.force_authenticate(user=self.user)
        url = reverse("change_password")
        data = {"old_password": "testpass12345", "new_password": "brandnewpass12"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertIn("success", response.data)
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        # Tokens are now in httpOnly cookies only
        self.assertIn("access_token", response.cookies)
        self.assertIn("refresh_token", response.cookies)
        # Verify new password works
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("brandnewpass12"))

    def test_change_password_wrong_old(self):
        """Test changing password with wrong old password"""
        self.client.force_authenticate(user=self.user)
        url = reverse("change_password")
        data = {"old_password": "wrongoldpass", "new_password": "brandnewpass12"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password_too_short(self):
        """Test changing password to a short one"""
        self.client.force_authenticate(user=self.user)
        url = reverse("change_password")
        data = {"old_password": "testpass12345", "new_password": "short"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        assert response.data is not None
        self.assertIn("12", response.data["error"])

    def test_change_password_missing_fields(self):
        """Test changing password with missing fields"""
        self.client.force_authenticate(user=self.user)
        url = reverse("change_password")
        data = {"old_password": "testpass12345"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_success(self):
        """Test successful logout blacklists the refresh token"""
        self.client.force_authenticate(user=self.user)
        refresh = RefreshToken.for_user(self.user)
        url = reverse("logout")
        data = {"refresh": str(refresh)}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_logout_invalid_token(self):
        """Test logout with invalid refresh token returns 400"""
        self.client.force_authenticate(user=self.user)
        url = reverse("logout")
        data = {"refresh": "invalid-token"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_missing_token(self):
        """Test logout without refresh token"""
        self.client.force_authenticate(user=self.user)
        url = reverse("logout")
        data = {}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_logout_unauthenticated(self):
        """Test logout when not authenticated"""
        url = reverse("logout")
        data = {"refresh": "fake-token"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class CookieJWTAuthenticationTestCase(APITestCase):
    """Tests for CookieJWTAuthentication (httpOnly cookie auth)"""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="cookieuser", email="cookie@example.com", password="testpass12345")
        cls.refresh = RefreshToken.for_user(cls.user)
        cls.access_token = str(cls.refresh.access_token)

    def test_auth_via_cookie(self):
        """Request with valid access_token cookie is authenticated"""
        self.client.cookies["access_token"] = self.access_token
        response = self.client.get(reverse("get_user"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "cookie@example.com")

    def test_auth_via_authorization_header(self):
        """Request with Authorization header (fallback) is authenticated"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access_token}")
        response = self.client.get(reverse("get_user"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "cookie@example.com")

    def test_invalid_cookie_falls_back_to_header(self):
        """Invalid cookie is ignored, valid header succeeds"""
        self.client.cookies["access_token"] = "invalid-token"
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access_token}")
        response = self.client.get(reverse("get_user"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_invalid_cookie_no_header_fails(self):
        """Invalid cookie with no header returns 401"""
        self.client.cookies["access_token"] = "invalid-token"
        response = self.client.get(reverse("get_user"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_no_credentials_fails(self):
        """No cookie and no header returns 401"""
        response = self.client.get(reverse("get_user"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class TokenRefreshTestCase(APITestCase):
    """Tests for custom token_refresh endpoint (cookie + body support)"""

    def setUp(self):
        # Cannot use setUpTestData: token rotation blacklists tokens, requiring fresh tokens per test
        self.user = User.objects.create_user(
            username="refreshuser", email="refresh@example.com", password="testpass12345"
        )
        self.refresh = RefreshToken.for_user(self.user)

    def test_refresh_via_body(self):
        """Refresh token in request body returns new access token in cookies"""
        url = reverse("token_refresh")
        response = self.client.post(url, {"refresh": str(self.refresh)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("success", response.data)
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        # Tokens are now in httpOnly cookies only
        self.assertIn("access_token", response.cookies)
        self.assertIn("refresh_token", response.cookies)

    def test_refresh_via_cookie(self):
        """Refresh token in cookie returns new access token in cookies"""
        url = reverse("token_refresh")
        self.client.cookies["refresh_token"] = str(self.refresh)
        response = self.client.post(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("success", response.data)
        self.assertNotIn("access", response.data)
        # Tokens are now in httpOnly cookies only
        self.assertIn("access_token", response.cookies)

    def test_refresh_sets_cookies(self):
        """Successful refresh sets access_token and refresh_token cookies"""
        url = reverse("token_refresh")
        response = self.client.post(url, {"refresh": str(self.refresh)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", response.cookies)
        self.assertIn("refresh_token", response.cookies)

    def test_refresh_without_token_fails(self):
        """Missing refresh token returns 400"""
        url = reverse("token_refresh")
        response = self.client.post(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_refresh_with_invalid_token_fails(self):
        """Invalid refresh token returns 401"""
        url = reverse("token_refresh")
        response = self.client.post(url, {"refresh": "invalid-token"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_rotates_token(self):
        """Token rotation: old refresh token is blacklisted after use"""
        url = reverse("token_refresh")
        old_refresh = str(self.refresh)
        response = self.client.post(url, {"refresh": old_refresh}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Old refresh token should be blacklisted
        response2 = self.client.post(url, {"refresh": old_refresh}, format="json")
        self.assertEqual(response2.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_sets_cookies(self):
        """Login endpoint sets httpOnly JWT cookies"""
        url = reverse("login")
        response = self.client.post(url, {"username": "refreshuser", "password": "testpass12345"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", response.cookies)
        self.assertIn("refresh_token", response.cookies)
        # Verify httpOnly flag
        self.assertTrue(response.cookies["access_token"]["httponly"])
        self.assertTrue(response.cookies["refresh_token"]["httponly"])

    def test_logout_clears_cookies(self):
        """Logout endpoint clears JWT cookies"""
        # Login first to get cookies
        login_url = reverse("login")
        login_resp = self.client.post(
            login_url, {"username": "refreshuser", "password": "testpass12345"}, format="json"
        )
        # Tokens are now in cookies, not response body
        access_token = login_resp.cookies["access_token"].value
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        logout_url = reverse("logout")
        response = self.client.post(logout_url, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Cookies should be deleted (max-age=0)
        self.assertIn("access_token", response.cookies)
        self.assertEqual(response.cookies["access_token"]["max-age"], 0)


@override_settings(
    REST_FRAMEWORK={**NO_THROTTLE},
    SIMPLE_JWT={
        "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
        "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
        "ROTATE_REFRESH_TOKENS": False,
        "BLACKLIST_AFTER_ROTATION": False,
        "AUTH_HEADER_TYPES": ("Bearer",),
    },
)
class TokenRefreshNoRotationTestCase(APITestCase):
    """Cover auth.py lines 238-239 — token refresh without rotation"""

    def setUp(self):
        self.user = User.objects.create_user(username="norotuser", email="norot@example.com", password="testpass12345")
        self.refresh = RefreshToken.for_user(self.user)

    def test_refresh_without_rotation(self):
        """Token refresh without rotation keeps same refresh token in cookies"""
        url = reverse("token_refresh")
        refresh_str = str(self.refresh)
        response = self.client.post(url, {"refresh": refresh_str}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("success", response.data)
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        # Cookies should be set
        self.assertIn("access_token", response.cookies)
        self.assertIn("refresh_token", response.cookies)
        # Refresh token cookie should be the same as sent (no rotation)
        self.assertEqual(response.cookies["refresh_token"].value, refresh_str)


class LoginThrottleTestCase(APITestCase):
    """LoginRateThrottle caps login attempts at the 'login' scope rate (10/hour)."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        User.objects.create_user(username="throttleuser", email="throttle@example.com", password="testpass12345")

    def tearDown(self):
        from django.core.cache import cache

        cache.clear()

    def test_login_throttled_after_rate_exceeded(self):
        """The 11th login attempt from one IP within the hour returns 429."""
        url = reverse("login")
        data = {"username": "throttleuser", "password": "wrongpassword"}
        statuses = [
            self.client.post(url, data, format="json", REMOTE_ADDR="203.0.113.7").status_code for _ in range(11)
        ]
        # First 10 are processed (401 invalid creds), the 11th is throttled.
        self.assertEqual(statuses[9], status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(statuses[10], status.HTTP_429_TOO_MANY_REQUESTS)
