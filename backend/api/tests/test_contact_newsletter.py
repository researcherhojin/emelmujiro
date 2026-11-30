import requests
from django.conf import settings
from django.core.mail import BadHeaderError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from ..constants import MAX_FAILED_CONTACT_ATTEMPTS
from ..models import Contact, ContactAttempt, NewsletterSubscription
from ..views import ContactView

# Disable throttling for all tests to avoid rate-limit interference
NO_THROTTLE = {
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {},
}


@override_settings(
    REST_FRAMEWORK={
        "DEFAULT_THROTTLE_CLASSES": [],
        "DEFAULT_THROTTLE_RATES": {"anon": None, "user": None, "contact": None, "newsletter": None},
    },
    RECAPTCHA_PRIVATE_KEY=None,
    DEBUG=True,
)
class ContactAPITestCase(APITestCase):
    """Tests for Contact API endpoints"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # Reset view-level ContactRateThrottle counters

    def test_create_contact(self):
        """Test creating a new contact"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@example.com",
            "company": "Test Company",
            "phone": "010-1234-5678",
            "inquiry_type": "general",
            "subject": "Test Subject",
            "message": "This is a test message with sufficient length.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Contact.objects.count(), 1)
        contact = Contact.objects.first()
        assert contact is not None
        self.assertEqual(contact.name, "Test User")

    def test_invalid_email_contact(self):
        """Test contact creation with invalid email"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "invalid-email",
            "subject": "Test Subject",
            "message": "This is a test message with sufficient length.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        assert response.data is not None
        self.assertIn("details", response.data)
        self.assertIn("email", response.data["details"])

    def test_short_message_contact(self):
        """Test contact creation with too short message"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@example.com",
            "subject": "Test Subject",
            "message": "Short",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        assert response.data is not None
        self.assertIn("details", response.data)
        self.assertIn("message", response.data["details"])

    def test_missing_required_fields(self):
        """Test contact creation with missing required fields"""
        url = reverse("contact-create")
        data = {"name": "Test User"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_short_name_rejected(self):
        """Test contact with single-character name is rejected"""
        url = reverse("contact-create")
        data = {
            "name": "A",
            "email": "test@example.com",
            "subject": "Test Subject Here",
            "message": "This is a test message with sufficient length.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_short_subject_rejected(self):
        """Test contact with short subject is rejected"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@example.com",
            "subject": "Hi",
            "message": "This is a test message with sufficient length.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_spam_message_rejected(self):
        """Test contact with spam keywords is rejected"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@example.com",
            "subject": "Test Subject Here",
            "message": "대출 상품 투자 수익을 보장합니다. 지금 바로 확인하세요.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_tempmail_domain_rejected(self):
        """Test contact with temporary email domain is rejected"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@tempmail.org",
            "subject": "Test Subject Here",
            "message": "This is a valid test message content.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_phone_rejected(self):
        """Test contact with invalid phone format is rejected"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@example.com",
            "phone": "123-abc-defg",
            "subject": "Test Subject Here",
            "message": "This is a valid test message content.",
        }
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(
    REST_FRAMEWORK={
        "DEFAULT_THROTTLE_CLASSES": [],
        "DEFAULT_THROTTLE_RATES": {"anon": None, "user": None, "contact": None, "newsletter": None},
    }
)
class NewsletterAPITestCase(APITestCase):
    """Tests for Newsletter Subscription API endpoints"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # Reset view-level NewsletterRateThrottle counters

    def test_newsletter_subscription(self):
        """Test newsletter subscription"""
        url = reverse("newsletter-subscribe")
        data = {"email": "subscriber@example.com", "name": "Test Subscriber"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(NewsletterSubscription.objects.count(), 1)

    def test_duplicate_newsletter_subscription(self):
        """Test duplicate newsletter subscription returns 200 (already subscribed)"""
        NewsletterSubscription.objects.create(email="subscriber@example.com", name="First Subscriber")
        url = reverse("newsletter-subscribe")
        data = {"email": "subscriber@example.com", "name": "Second Subscriber"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        # View's resubscription logic handles duplicates gracefully
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(NewsletterSubscription.objects.count(), 1)

    def test_resubscribe_inactive_newsletter(self):
        """Test resubscribing an inactive newsletter subscription reactivates it"""
        sub = NewsletterSubscription.objects.create(email="inactive@example.com", name="Inactive", is_active=False)
        url = reverse("newsletter-subscribe")
        data = {"email": "inactive@example.com", "name": "Resubscriber"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        sub.refresh_from_db()
        self.assertTrue(sub.is_active)

    def test_invalid_email_newsletter(self):
        """Test newsletter with invalid email"""
        url = reverse("newsletter-subscribe")
        data = {"email": "not-an-email", "name": "Test"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_newsletter_email_normalized(self):
        """Test that newsletter email is lowercased"""
        url = reverse("newsletter-subscribe")
        data = {"email": "TEST@Example.COM", "name": "Test"}
        response: Response = self.client.post(url, data, format="json")  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        sub = NewsletterSubscription.objects.first()
        assert sub is not None
        self.assertEqual(sub.email, "test@example.com")


@override_settings(
    REST_FRAMEWORK={**NO_THROTTLE},
    RECAPTCHA_PRIVATE_KEY="test-secret-key",
)
class VerifyRecaptchaTestCase(TestCase):
    """Tests for verify_recaptcha function (lines 114-153)"""

    def test_empty_recaptcha_response_returns_false(self):
        """Empty recaptcha response returns False"""
        from api.views import verify_recaptcha

        self.assertFalse(verify_recaptcha(""))

    def test_too_long_recaptcha_response_returns_false(self):
        """Excessively long recaptcha response returns False"""
        from api.views import verify_recaptcha

        self.assertFalse(verify_recaptcha("x" * 1001))

    def test_recaptcha_success(self):
        """Successful reCAPTCHA verification returns True"""
        from unittest.mock import MagicMock, patch

        from api.views import verify_recaptcha

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"success": True}

        with patch("api.views.requests.post", return_value=mock_response):
            self.assertTrue(verify_recaptcha("valid-token", "1.2.3.4"))

    def test_recaptcha_failure(self):
        """Failed reCAPTCHA verification returns False"""
        from unittest.mock import MagicMock, patch

        from api.views import verify_recaptcha

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"success": False, "error-codes": ["invalid-input-response"]}

        with patch("api.views.requests.post", return_value=mock_response):
            self.assertFalse(verify_recaptcha("invalid-token"))

    def test_recaptcha_non_200_status(self):
        """Non-200 status from reCAPTCHA API returns False"""
        from unittest.mock import MagicMock, patch

        from api.views import verify_recaptcha

        mock_response = MagicMock()
        mock_response.status_code = 500

        with patch("api.views.requests.post", return_value=mock_response):
            self.assertFalse(verify_recaptcha("some-token"))

    def test_recaptcha_network_error(self):
        """Network error during reCAPTCHA returns False"""
        from unittest.mock import patch

        from api.views import verify_recaptcha

        with patch("api.views.requests.post", side_effect=requests.RequestException("timeout")):
            self.assertFalse(verify_recaptcha("some-token"))

    def test_recaptcha_json_decode_error(self):
        """JSON decode error returns False"""
        from unittest.mock import MagicMock, patch

        from api.views import verify_recaptcha

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.side_effect = ValueError("bad json")

        with patch("api.views.requests.post", return_value=mock_response):
            self.assertFalse(verify_recaptcha("some-token"))

    def test_recaptcha_unexpected_exception(self):
        """Unexpected exception returns False"""
        from unittest.mock import patch

        from api.views import verify_recaptcha

        with patch("api.views.requests.post", side_effect=RuntimeError("unexpected")):
            self.assertFalse(verify_recaptcha("some-token"))

    @override_settings(RECAPTCHA_PRIVATE_KEY=None, DEBUG=True)
    def test_recaptcha_not_configured_passes_in_debug(self):
        """When RECAPTCHA_PRIVATE_KEY is not set in DEBUG mode, verification passes"""
        from api.views import verify_recaptcha

        self.assertTrue(verify_recaptcha("any-token"))

    @override_settings(RECAPTCHA_PRIVATE_KEY=None, DEBUG=False)
    def test_recaptcha_not_configured_raises_in_production(self):
        """When RECAPTCHA_PRIVATE_KEY is not set in production, raises ImproperlyConfigured"""
        from django.core.exceptions import ImproperlyConfigured

        from api.views import verify_recaptcha

        with self.assertRaises(ImproperlyConfigured):
            verify_recaptcha("any-token")


@override_settings(
    REST_FRAMEWORK={**NO_THROTTLE},
    RECAPTCHA_PRIVATE_KEY=None,
    DEBUG=True,
)
class ContactSpamCheckTestCase(APITestCase):
    """Tests for ContactView spam checking (lines 379, 387, 451, 460, 464-471, 492)"""

    def _contact_data(self, **overrides):
        data = {
            "name": "Valid User",
            "email": "valid@example.com",
            "subject": "Valid Subject Here",
            "message": "This is a valid test message with enough length.",
        }
        data.update(overrides)
        return data

    def test_spam_detection_ip_limit(self):
        """IP with 3+ attempts in last hour is rejected as spam"""
        ContactAttempt.objects.create(
            ip_address="127.0.0.1",
            email="",
            attempt_count=3,
        )
        url = reverse("contact-create")
        response = self.client.post(url, self._contact_data(), format="json")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_spam_detection_email_limit(self):
        """Email with 2+ attempts in last day is rejected as spam"""
        ContactAttempt.objects.create(
            ip_address="10.0.0.1",
            email="victim@example.com",
            attempt_count=2,
        )
        url = reverse("contact-create")
        response = self.client.post(url, self._contact_data(email="victim@example.com"), format="json")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_suspicious_email_pattern_rejected(self):
        """Email with suspicious pattern (repeated chars) triggers spam"""
        url = reverse("contact-create")
        response = self.client.post(url, self._contact_data(email="aaaaaa@example.com"), format="json")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_suspicious_email_spam_keyword(self):
        """Email with spam keyword is rejected"""
        url = reverse("contact-create")
        response = self.client.post(url, self._contact_data(email="spam@example.com"), format="json")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_is_suspicious_content_long_numbers(self):
        """Email with excessively long numbers is suspicious"""
        view = ContactView()
        self.assertTrue(view._is_suspicious_content("user12345678901@example.com"))

    def test_is_suspicious_content_test_pattern(self):
        """Email with test pattern is suspicious"""
        view = ContactView()
        self.assertTrue(view._is_suspicious_content("test@test.com"))

    def test_is_suspicious_content_normal_email(self):
        """Normal email is not suspicious"""
        view = ContactView()
        self.assertFalse(view._is_suspicious_content("john@example.com"))

    def test_contact_bad_header_error(self):
        """BadHeaderError during email send returns 400"""
        from unittest.mock import patch

        url = reverse("contact-create")
        with patch("api.views.send_mail", side_effect=BadHeaderError("bad header")):
            response = self.client.post(url, self._contact_data(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_contact_generic_exception(self):
        """Generic exception during contact processing returns 500"""
        from unittest.mock import patch

        url = reverse("contact-create")
        with patch("api.views.send_mail", side_effect=Exception("SMTP down")):
            response = self.client.post(url, self._contact_data(), format="json")
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)

    def test_log_contact_attempt_increments_on_existing(self):
        """_log_contact_attempt increments count on existing record"""
        view = ContactView()
        view._log_contact_attempt("10.0.0.1", "test@example.com", True)
        view._log_contact_attempt("10.0.0.1", "test@example.com", True)
        attempt = ContactAttempt.objects.get(ip_address="10.0.0.1", email="test@example.com")
        self.assertEqual(attempt.attempt_count, 2)
        self.assertEqual(attempt.failure_count, 0)

    def test_log_contact_attempt_tracks_failures(self):
        """Failed attempts increment failure_count; successes do not"""
        view = ContactView()
        view._log_contact_attempt("10.0.0.2", "fail@example.com", False)
        view._log_contact_attempt("10.0.0.2", "fail@example.com", True)
        view._log_contact_attempt("10.0.0.2", "fail@example.com", False)
        attempt = ContactAttempt.objects.get(ip_address="10.0.0.2", email="fail@example.com")
        self.assertEqual(attempt.attempt_count, 3)
        self.assertEqual(attempt.failure_count, 2)

    def test_is_spam_attempt_blocks_on_repeated_failures(self):
        """Accumulated failed attempts from an IP are rejected as spam"""
        # attempt_count stays below the IP rate-limit threshold (3) so the
        # failure_count branch is what triggers the block, not the rate limit.
        ContactAttempt.objects.create(
            ip_address="10.0.0.3",
            email="bot@example.com",
            attempt_count=1,
            failure_count=MAX_FAILED_CONTACT_ATTEMPTS,
        )
        view = ContactView()
        self.assertTrue(view._is_spam_attempt("10.0.0.3", "different@example.com"))

    def test_log_contact_attempt_exception_handling(self):
        """_log_contact_attempt handles exceptions gracefully"""
        from unittest.mock import patch

        view = ContactView()
        with patch("api.views.ContactAttempt.objects.get_or_create", side_effect=Exception("DB error")):
            # Should not raise
            view._log_contact_attempt("10.0.0.1", "err@example.com", False)

    def test_is_spam_attempt_exception_returns_true(self):
        """Exception during spam check returns True (fail closed)"""
        from unittest.mock import patch

        view = ContactView()
        with patch("api.views.ContactAttempt.objects.filter", side_effect=Exception("DB error")):
            self.assertTrue(view._is_spam_attempt("10.0.0.1", "test@example.com"))

    def test_is_blocked_ip_returns_spam(self):
        """IP with is_blocked=True is immediately rejected as spam"""
        ContactAttempt.objects.create(
            ip_address="192.168.1.1",
            email="",
            attempt_count=1,
            is_blocked=True,
            block_reason="Manual block",
        )
        view = ContactView()
        self.assertTrue(view._is_spam_attempt("192.168.1.1", "legit@example.com"))

    def test_is_blocked_email_returns_spam(self):
        """Email with is_blocked=True is immediately rejected as spam"""
        ContactAttempt.objects.create(
            ip_address="10.0.0.99",
            email="blocked@example.com",
            attempt_count=1,
            is_blocked=True,
            block_reason="Spam email",
        )
        view = ContactView()
        self.assertTrue(view._is_spam_attempt("10.0.0.1", "blocked@example.com"))

    def test_is_blocked_false_does_not_trigger(self):
        """Record with is_blocked=False does not trigger blocked check"""
        ContactAttempt.objects.create(
            ip_address="192.168.1.2",
            email="",
            attempt_count=1,
            is_blocked=False,
        )
        view = ContactView()
        self.assertFalse(view._is_spam_attempt("192.168.1.2", "clean@example.com"))


@override_settings(
    REST_FRAMEWORK={**NO_THROTTLE},
    RECAPTCHA_PRIVATE_KEY=None,
    DEBUG=True,
)
class ContactRecaptchaFailureTestCase(APITestCase):
    """Tests for ContactView reCAPTCHA failure path (line 379)"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    @override_settings(RECAPTCHA_PRIVATE_KEY="test-key", REST_FRAMEWORK={**NO_THROTTLE})
    def test_recaptcha_failure_rejects_contact(self):
        """Failed reCAPTCHA verification rejects contact form"""
        from unittest.mock import MagicMock, patch

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"success": False, "error-codes": ["invalid"]}

        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "test@example.com",
            "subject": "Test Subject Here",
            "message": "This is a valid test message with enough length.",
            "recaptcha_token": "bad-token",
        }
        with patch("api.views.requests.post", return_value=mock_response):
            response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(
    REST_FRAMEWORK={**NO_THROTTLE},
)
class NewsletterExceptionTestCase(APITestCase):
    """Tests for Newsletter exception handling (lines 591-593)"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # Reset view-level NewsletterRateThrottle counters

    def test_newsletter_exception_returns_500(self):
        """Generic exception during newsletter subscription returns 500"""
        from unittest.mock import patch

        url = reverse("newsletter-subscribe")
        data = {"email": "new@example.com", "name": "Test"}
        with patch("api.views.NewsletterSubscription.objects.filter", side_effect=Exception("DB error")):
            response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)


@override_settings(
    REST_FRAMEWORK={**NO_THROTTLE},
    ROOT_URLCONF="api.tests_urls",
)
class SendTestEmailTestCase(APITestCase):
    """Tests for send_test_email view function (lines 609-625)"""

    @override_settings(DEBUG=True, DEFAULT_FROM_EMAIL="test@test.com", ADMIN_EMAIL="admin@test.com")
    def test_send_test_email_success(self):
        """Test email sends successfully in debug mode"""
        from unittest.mock import patch

        with patch("api.views.send_mail"):
            response = self.client.get("/send-test-email/")
        self.assertEqual(response.status_code, 200)

    @override_settings(DEBUG=False)
    def test_send_test_email_forbidden_in_production(self):
        """Test email is forbidden in non-debug mode"""
        response = self.client.get("/send-test-email/")
        self.assertEqual(response.status_code, 403)

    @override_settings(DEBUG=True, DEFAULT_FROM_EMAIL="test@test.com", ADMIN_EMAIL="admin@test.com")
    def test_send_test_email_bad_header(self):
        """BadHeaderError returns 400"""
        from unittest.mock import patch

        with patch("api.views.send_mail", side_effect=BadHeaderError("bad")):
            response = self.client.get("/send-test-email/")
        self.assertEqual(response.status_code, 400)

    @override_settings(DEBUG=True, DEFAULT_FROM_EMAIL="test@test.com", ADMIN_EMAIL="admin@test.com")
    def test_send_test_email_generic_error(self):
        """Generic send_mail exception returns 500"""
        from unittest.mock import patch

        with patch("api.views.send_mail", side_effect=Exception("SMTP down")):
            response = self.client.get("/send-test-email/")
        self.assertEqual(response.status_code, 500)


class ContactEmailValidationEdgeCaseTestCase(TestCase):
    """Cover serializers.py lines 271-272 — ContactSerializer.validate_email invalid email"""

    def test_contact_validate_email_direct_invalid(self):
        """Calling validate_email directly with invalid email raises ValidationError"""
        from rest_framework.exceptions import ValidationError as DRFValidationError

        from ..serializers import ContactSerializer

        serializer = ContactSerializer()
        with self.assertRaises(DRFValidationError):
            serializer.validate_email("not-an-email")

    def test_contact_invalid_email_via_serializer(self):
        """ContactSerializer rejects malformed email addresses"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Valid Name",
            "email": "not-an-email",
            "subject": "Valid Subject Here",
            "message": "This is a valid message for testing purposes.",
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)


class NewsletterEmailValidationEdgeCaseTestCase(TestCase):
    """Cover serializers.py lines 346-347 — NewsletterSubscriptionSerializer.validate_email invalid email"""

    def test_newsletter_validate_email_direct_invalid(self):
        """Calling validate_email directly with invalid email raises ValidationError"""
        from rest_framework.exceptions import ValidationError as DRFValidationError

        from ..serializers import NewsletterSubscriptionSerializer

        serializer = NewsletterSubscriptionSerializer()
        with self.assertRaises(DRFValidationError):
            serializer.validate_email("not-an-email")

    def test_newsletter_invalid_email_via_serializer(self):
        """NewsletterSubscriptionSerializer rejects malformed email addresses"""
        from ..serializers import NewsletterSubscriptionSerializer

        data = {"email": "not-an-email-at-all", "name": ""}
        serializer = NewsletterSubscriptionSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)


@override_settings(
    REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": [], "DEFAULT_THROTTLE_RATES": {}},
    RECAPTCHA_PRIVATE_KEY=None,
    DEBUG=True,
)
class ContactSpamIpLimitTestCase(APITestCase):
    """Cover views.py lines 451, 464-465: IP spam limit hit + suspicious email"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_ip_based_spam_limit(self):
        """Contact form blocked when IP has >= 3 attempts today (line 451)"""
        ContactAttempt.objects.create(
            ip_address="44.44.44.44",
            email="test@example.com",
            attempt_count=3,
            last_attempt=django_timezone.now(),
        )
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "legit@example.com",
            "subject": "Valid Subject Here",
            "message": "A valid message with enough content.",
        }
        response = self.client.post(url, data, format="json", REMOTE_ADDR="44.44.44.44")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


@override_settings(
    REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": [], "DEFAULT_THROTTLE_RATES": {}},
    RECAPTCHA_PRIVATE_KEY=None,
    DEBUG=True,
)
class ContactSuspiciousEmailTestCase(APITestCase):
    """Cover views.py lines 464-465: suspicious email pattern detection"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_suspicious_email_with_spam_keyword(self):
        """Email containing spam keyword is flagged as suspicious"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "spammer@example.com",
            "subject": "Valid Subject Here",
            "message": "A valid message with enough content here.",
        }
        response = self.client.post(url, data, format="json", REMOTE_ADDR="66.66.66.66")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_suspicious_email_with_repeated_chars(self):
        """Email with repeated characters is flagged"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "aaaaaa@example.com",
            "subject": "Valid Subject Here",
            "message": "A valid message with enough content here.",
        }
        response = self.client.post(url, data, format="json", REMOTE_ADDR="67.67.67.67")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_suspicious_email_with_long_numbers(self):
        """Email with excessively long numbers is flagged"""
        url = reverse("contact-create")
        data = {
            "name": "Test User",
            "email": "12345678901@example.com",
            "subject": "Valid Subject Here",
            "message": "A valid message with enough content here.",
        }
        response = self.client.post(url, data, format="json", REMOTE_ADDR="68.68.68.68")
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class NewsletterThrottleTestCase(APITestCase):
    """NewsletterRateThrottle caps signups at the 'newsletter' scope rate (3/hour).

    Regression guard: NewsletterView used a bare AnonRateThrottle, whose scope is
    'anon', so the configured newsletter rate was dead config and signups got the
    100/hour anon bucket instead.
    """

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def tearDown(self):
        from django.core.cache import cache

        cache.clear()

    def test_newsletter_throttled_after_rate_exceeded(self):
        """The 4th signup from one IP within the hour returns 429."""
        url = reverse("newsletter-subscribe")
        statuses = [
            self.client.post(
                url, {"email": f"sub{i}@example.com", "name": "Test"}, format="json", REMOTE_ADDR="203.0.113.9"
            ).status_code
            for i in range(4)
        ]
        self.assertEqual(statuses[:3], [status.HTTP_201_CREATED] * 3)
        self.assertEqual(statuses[3], status.HTTP_429_TOO_MANY_REQUESTS)

    def test_newsletter_throttle_scope_is_wired_to_settings(self):
        """The scope resolves to the configured rate, with no inline override."""
        from django.conf import settings

        from api.views import NewsletterRateThrottle

        self.assertEqual(NewsletterRateThrottle.scope, "newsletter")
        self.assertIsNone(NewsletterRateThrottle.__dict__.get("rate"))
        self.assertEqual(
            NewsletterRateThrottle().rate,
            settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["newsletter"],
        )
