from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from ..models import (
    BlogComment,
    BlogLike,
    BlogPost,
    CommentLike,
    Contact,
    ContactAttempt,
    NewsletterSubscription,
    Notification,
    NotificationPreference,
    SiteVisit,
)
from ..utils import _is_valid_ip, get_client_ip


class BlogPostModelTestCase(TestCase):
    """Tests for BlogPost model"""

    def test_slug_auto_generation(self):
        """Test that slug is auto-generated from title"""
        post = BlogPost.objects.create(
            title="My Test Post",
            description="Desc",
            content="Content",
            category="ai",
        )
        self.assertTrue(len(post.slug) > 0)

    def test_slug_uniqueness(self):
        """Test that duplicate titles produce unique slugs"""
        post1 = BlogPost.objects.create(
            title="Same Title",
            description="Desc 1",
            content="Content 1",
            category="ai",
        )
        post2 = BlogPost.objects.create(
            title="Same Title",
            description="Desc 2",
            content="Content 2",
            category="ai",
        )
        self.assertNotEqual(post1.slug, post2.slug)

    def test_str_representation(self):
        """Test __str__ returns title"""
        post = BlogPost.objects.create(
            title="Test Title",
            description="Desc",
            content="Content",
            category="ai",
        )
        self.assertEqual(str(post), "Test Title")

    def test_default_ordering(self):
        """Test posts are ordered by -date by default"""
        BlogPost.objects.create(
            title="Old Post",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now() - timedelta(days=10),
        )
        BlogPost.objects.create(
            title="New Post",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now(),
        )
        posts = list(BlogPost.objects.all())
        self.assertEqual(posts[0].title, "New Post")
        self.assertEqual(posts[1].title, "Old Post")


class ContactModelTestCase(TestCase):
    """Tests for Contact and ContactAttempt models"""

    def test_contact_str(self):
        """Test Contact __str__"""
        contact = Contact.objects.create(
            name="Test User",
            email="test@example.com",
            subject="Test Subject",
            message="Test message content here.",
        )
        self.assertIn("Test User", str(contact))
        self.assertIn("Test Subject", str(contact))

    def test_contact_attempt_str(self):
        """Test ContactAttempt __str__"""
        attempt = ContactAttempt.objects.create(
            ip_address="192.168.1.1",
            email="test@example.com",
            attempt_count=3,
        )
        self.assertIn("192.168.1.1", str(attempt))
        self.assertIn("3", str(attempt))


class SiteVisitModelTestCase(TestCase):
    """Tests for SiteVisit model"""

    def test_site_visit_str(self):
        """Test SiteVisit __str__"""
        visit = SiteVisit.objects.create(
            ip_address="10.0.0.1",
            user_agent="TestAgent/1.0",
            page_path="/test",
        )
        self.assertIn("10.0.0.1", str(visit))
        self.assertIn("/test", str(visit))


class NewsletterSubscriptionModelTestCase(TestCase):
    """Tests for NewsletterSubscription model"""

    def test_active_subscription_str(self):
        """Test active subscription __str__"""
        sub = NewsletterSubscription.objects.create(
            email="test@example.com",
            name="Test",
        )
        result = str(sub)
        self.assertIn("test@example.com", result)
        self.assertIn("활성", result)

    def test_inactive_subscription_str(self):
        """Test inactive subscription __str__"""
        sub = NewsletterSubscription.objects.create(
            email="test@example.com",
            name="Test",
            is_active=False,
        )
        result = str(sub)
        self.assertIn("비활성", result)


class ModelAdditionalTestCase(TestCase):
    """Tests for models.py uncovered lines"""

    def test_blog_post_slug_fallback_for_empty_slugify(self):
        """Slug falls back to post-new when slugify returns empty"""
        # Non-Latin characters that slugify might handle differently
        post = BlogPost.objects.create(title="!!!", description="D", content="C", category="ai")
        self.assertTrue(len(post.slug) > 0)

    def test_blog_like_str(self):
        """BlogLike __str__ includes post title and IP"""
        post = BlogPost.objects.create(title="LikePost", description="D", content="C", category="ai")
        like = BlogLike.objects.create(post=post, ip_address="10.0.0.1")
        result = str(like)
        self.assertIn("LikePost", result)
        self.assertIn("10.0.0.1", result)

    def test_blog_comment_str(self):
        """BlogComment __str__ includes author and content preview"""
        post = BlogPost.objects.create(title="CmtPost", description="D", content="C", category="ai")
        comment = BlogComment.objects.create(post=post, author_name="Author", content="A comment here")
        result = str(comment)
        self.assertIn("Author", result)
        self.assertIn("A comment here", result)

    def test_comment_like_str(self):
        """CommentLike __str__ includes comment ID and IP"""
        post = BlogPost.objects.create(title="CLPost", description="D", content="C", category="ai")
        comment = BlogComment.objects.create(post=post, author_name="A", content="C")
        like = CommentLike.objects.create(comment=comment, ip_address="10.0.0.2")
        result = str(like)
        self.assertIn(str(comment.pk), result)
        self.assertIn("10.0.0.2", result)

    def test_notification_preference_str(self):
        """NotificationPreference __str__ includes username"""
        user = User.objects.create_user(username="prefuser", password="pass12345")
        pref = NotificationPreference.objects.create(user=user)
        result = str(pref)
        self.assertIn("prefuser", result)

    def test_notification_read_str(self):
        """Notification __str__ shows read status"""
        user = User.objects.create_user(username="readuser", password="pass12345")
        notif = Notification.objects.create(user=user, title="ReadNotif", message="Msg", is_read=True)
        result = str(notif)
        self.assertIn("읽음", result)


class UtilityFunctionTestCase(TestCase):
    """Tests for utility functions in views"""

    @classmethod
    def setUpTestData(cls):
        cls.factory = RequestFactory()

    def test_get_client_ip_direct(self):
        """Test get_client_ip with REMOTE_ADDR"""
        request = self.factory.get("/")
        request.META["REMOTE_ADDR"] = "192.168.1.100"
        ip = get_client_ip(request)
        self.assertEqual(ip, "192.168.1.100")

    def test_get_client_ip_x_forwarded_for_not_trusted(self):
        """X-Forwarded-For is NOT trusted — attackers can spoof it.

        Verifies the security-hardened behavior: with HTTP_X_FORWARDED_FOR set,
        the function ignores it and falls back to REMOTE_ADDR. Trusting the
        first element of XFF would let any client bypass IP-based rate limiting
        and view counting by sending that header.
        """
        request = self.factory.get("/")
        request.META["HTTP_X_FORWARDED_FOR"] = "10.0.0.1, 10.0.0.2"
        request.META["REMOTE_ADDR"] = "192.168.1.100"
        ip = get_client_ip(request)
        self.assertEqual(ip, "192.168.1.100")  # REMOTE_ADDR, not the spoofable XFF

    def test_get_client_ip_cloudflare(self):
        """Test get_client_ip with Cloudflare header"""
        request = self.factory.get("/")
        request.META["HTTP_CF_CONNECTING_IP"] = "203.0.113.50"
        ip = get_client_ip(request)
        self.assertEqual(ip, "203.0.113.50")

    def test_get_client_ip_fallback(self):
        """Test get_client_ip fallback to 127.0.0.1"""
        request = self.factory.get("/")
        # Remove REMOTE_ADDR
        request.META.pop("REMOTE_ADDR", None)
        ip = get_client_ip(request)
        self.assertEqual(ip, "127.0.0.1")

    def test_is_valid_ip_v4(self):
        """Test valid IPv4 addresses"""
        self.assertTrue(_is_valid_ip("192.168.1.1"))
        self.assertTrue(_is_valid_ip("10.0.0.1"))
        self.assertTrue(_is_valid_ip("255.255.255.255"))
        self.assertTrue(_is_valid_ip("0.0.0.0"))

    def test_is_valid_ip_invalid(self):
        """Test invalid IP addresses"""
        self.assertFalse(_is_valid_ip("999.999.999.999"))
        self.assertFalse(_is_valid_ip("not-an-ip"))
        self.assertFalse(_is_valid_ip(""))
        self.assertFalse(_is_valid_ip("192.168.1"))

    def test_is_valid_ip_v6(self):
        """Test valid IPv6 address"""
        self.assertTrue(_is_valid_ip("2001:0db8:85a3:0000:0000:8a2e:0370:7334"))


class IsValidIpEdgeCasesTestCase(TestCase):
    """Tests for _is_valid_ip edge cases (lines 104-105)"""

    def test_is_valid_ip_with_none(self):
        """None input returns False (catches TypeError)"""
        self.assertFalse(_is_valid_ip(None))

    def test_is_valid_ip_with_int(self):
        """Integer input returns False"""
        self.assertFalse(_is_valid_ip(12345))


class LogSiteVisitTestCase(TestCase):
    """Tests for log_site_visit (lines 172-173)"""

    def test_log_site_visit_exception_handling(self):
        """log_site_visit handles exceptions gracefully"""
        from unittest.mock import patch

        from api.views import log_site_visit

        factory = RequestFactory()
        request = factory.get("/test")
        request.META["REMOTE_ADDR"] = "10.0.0.1"
        request.session = type("Session", (), {"session_key": "abc123"})()

        with patch("api.views.SiteVisit.objects.create", side_effect=Exception("DB error")):
            # Should not raise, just log the error
            log_site_visit(request)

    def _log(self, referer):
        from api.views import log_site_visit

        request = RequestFactory().get("/test")
        request.META["REMOTE_ADDR"] = "10.0.0.1"
        if referer is not None:
            request.META["HTTP_REFERER"] = referer
        request.session = type("Session", (), {"session_key": "abc123"})()
        log_site_visit(request)
        return SiteVisit.objects.latest("visit_time").referer

    def test_log_site_visit_stores_valid_referer(self):
        """A well-formed http(s) Referer is stored unchanged"""
        self.assertEqual(self._log("https://example.com/path?q=1"), "https://example.com/path?q=1")

    def test_log_site_visit_missing_referer_is_empty(self):
        """No Referer header stores an empty string"""
        self.assertEqual(self._log(None), "")

    def test_log_site_visit_drops_non_http_scheme(self):
        """javascript:/data: schemes are dropped, never persisted"""
        for bad in ("javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "ftp://example.com/"):
            with self.subTest(referer=bad):
                self.assertEqual(self._log(bad), "")

    def test_log_site_visit_drops_non_url_garbage(self):
        """A Referer that is not a URL at all is dropped"""
        for bad in ("<script>alert(1)</script>", "not a url", "https://"):
            with self.subTest(referer=bad):
                self.assertEqual(self._log(bad), "")

    def test_log_site_visit_truncates_long_valid_referer(self):
        """A valid Referer longer than the field is cut to max_length, not rejected"""
        max_length = SiteVisit._meta.get_field("referer").max_length
        long_url = "https://example.com/" + "a" * 500
        stored = self._log(long_url)
        self.assertEqual(len(stored), max_length)
        self.assertEqual(stored, long_url[:max_length])

    def test_log_site_visit_truncation_cannot_rescue_invalid_referer(self):
        """Validation runs on the full value: an invalid URL padded past max_length is still dropped"""
        self.assertEqual(self._log("javascript:" + "a" * 500), "")


class HealthCheckAPITestCase(APITestCase):
    """Tests for Health Check API endpoint"""

    def test_health_check(self):
        """Test health check endpoint"""
        url = reverse("health-check")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(response.data["status"], "healthy")
        self.assertIn("timestamp", response.data)
        # Deployed commit is baked into the image at build time; defaults to
        # "unknown" outside a built container (tests, local dev).
        self.assertIn("commit", response.data)


class ValidatorTestCase(TestCase):
    """Tests for api/validators.py — file upload validation"""

    def _make_file(self, name="test.jpg", size=1024, content_type="image/jpeg"):
        """Create a mock uploaded file"""
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name=name, content=b"x" * size, content_type=content_type)

    def test_valid_jpg_file(self):
        """Valid .jpg file passes all validation"""
        from api.validators import validate_uploaded_file

        f = self._make_file(name="photo.jpg", size=1024, content_type="image/jpeg")
        validate_uploaded_file(f)  # Should not raise

    def test_valid_png_file(self):
        """Valid .png file passes all validation"""
        from api.validators import validate_uploaded_file

        f = self._make_file(name="image.png", size=1024, content_type="image/png")
        validate_uploaded_file(f)  # Should not raise

    def test_valid_pdf_file(self):
        """Valid .pdf file passes all validation"""
        from api.validators import validate_uploaded_file

        f = self._make_file(name="doc.pdf", size=1024, content_type="application/pdf")
        validate_uploaded_file(f)  # Should not raise

    def test_invalid_extension_rejected(self):
        """File with disallowed extension raises ValidationError"""
        from api.validators import validate_uploaded_file

        f = self._make_file(name="malware.exe", size=1024, content_type="application/octet-stream")
        with self.assertRaises(ValidationError) as ctx:
            validate_uploaded_file(f)
        self.assertIn(".exe", str(ctx.exception))

    def test_extension_case_insensitive(self):
        """Extension validation is case-insensitive"""
        from api.validators import validate_uploaded_file

        f = self._make_file(name="photo.JPG", size=1024, content_type="image/jpeg")
        validate_uploaded_file(f)  # Should not raise

    def test_mime_type_mismatch_content_type_rejected(self):
        """File with mismatched content_type MIME raises ValidationError"""
        from api.validators import validate_uploaded_file

        # .jpg extension but text/html content_type
        f = self._make_file(name="photo.jpg", size=1024, content_type="text/html")
        with self.assertRaises(ValidationError):
            validate_uploaded_file(f)

    def test_file_size_exceeds_limit(self):
        """File exceeding size limit raises ValidationError"""
        from api.validators import validate_uploaded_file

        max_size = getattr(settings, "FILE_UPLOAD_MAX_MEMORY_SIZE", 5242880)
        f = self._make_file(name="big.jpg", size=max_size + 1, content_type="image/jpeg")
        with self.assertRaises(ValidationError) as ctx:
            validate_uploaded_file(f)
        self.assertIn("MB", str(ctx.exception))

    def test_file_at_exactly_max_size_passes(self):
        """File at exactly the max size should pass"""
        from api.validators import validate_uploaded_file

        max_size = getattr(settings, "FILE_UPLOAD_MAX_MEMORY_SIZE", 5242880)
        f = self._make_file(name="exact.jpg", size=max_size, content_type="image/jpeg")
        validate_uploaded_file(f)  # Should not raise

    def test_mime_type_skip_for_unknown_extension(self):
        """Extension not in EXTENSION_MIME_MAP skips MIME check"""
        from django.core.files.uploadedfile import SimpleUploadedFile

        from api.validators import _validate_mime_type

        # .doc is in allowed extensions and in EXTENSION_MIME_MAP, but .docx with wrong MIME
        f = SimpleUploadedFile(name="file.docx", content=b"x", content_type="application/pdf")
        # .docx maps to a specific MIME, pdf doesn't match, should raise
        with self.assertRaises(ValidationError):
            _validate_mime_type(f)

    def test_validate_extension_with_gif(self):
        """Valid .gif extension passes"""
        from api.validators import _validate_extension

        _validate_extension("animation.gif")  # Should not raise

    def test_validate_extension_with_doc(self):
        """Valid .doc extension passes"""
        from api.validators import _validate_extension

        _validate_extension("resume.doc")  # Should not raise


class ValidatorMimeEdgeCaseTestCase(TestCase):
    """Cover validators.py lines 39, 51 — MIME type edge cases"""

    def _make_file(self, name="test.jpg", size=1024, content_type="image/jpeg"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name=name, content=b"x" * size, content_type=content_type)

    def test_mime_skip_for_extension_not_in_map(self):
        """Extension not in EXTENSION_MIME_MAP skips MIME validation entirely"""
        from api.validators import _validate_mime_type

        # .txt is not in EXTENSION_MIME_MAP — should return without raising
        f = self._make_file(name="readme.txt", size=10, content_type="text/plain")
        _validate_mime_type(f)  # Should not raise

    def test_guessed_mime_mismatch_raises(self):
        """File with matching content_type but wrong guessed MIME raises"""
        from unittest.mock import patch

        from api.validators import _validate_mime_type

        # .png extension, correct content_type, but mock guess_type to return wrong MIME
        f = self._make_file(name="image.png", size=10, content_type="image/png")
        with (
            patch("api.validators.mimetypes.guess_type", return_value=("text/plain", None)),
            self.assertRaises(ValidationError),
        ):
            _validate_mime_type(f)


class SerializerEdgeCaseTestCase(TestCase):
    """Tests for serializers.py uncovered edge cases"""

    def test_relative_date_years(self):
        """get_relative_date returns years for old posts"""
        from ..serializers import BlogPostSerializer

        post = BlogPost.objects.create(
            title="Old Post",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now() - timedelta(days=400),
        )
        serializer = BlogPostSerializer(post)
        self.assertIn("년 전", serializer.data["relative_date"])

    def test_relative_date_months(self):
        """get_relative_date returns months for posts 31-365 days old"""
        from ..serializers import BlogPostSerializer

        post = BlogPost.objects.create(
            title="Month Old",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now() - timedelta(days=60),
        )
        serializer = BlogPostSerializer(post)
        self.assertIn("개월 전", serializer.data["relative_date"])

    def test_relative_date_hours(self):
        """get_relative_date returns hours for posts a few hours old"""
        from ..serializers import BlogPostSerializer

        post = BlogPost.objects.create(
            title="Hours Old",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now() - timedelta(hours=3),
        )
        serializer = BlogPostSerializer(post)
        self.assertIn("시간 전", serializer.data["relative_date"])

    def test_relative_date_minutes(self):
        """get_relative_date returns minutes for posts a few minutes old"""
        from ..serializers import BlogPostSerializer

        post = BlogPost.objects.create(
            title="Minutes Old",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now() - timedelta(minutes=5),
        )
        serializer = BlogPostSerializer(post)
        self.assertIn("분 전", serializer.data["relative_date"])

    def test_relative_date_just_now(self):
        """get_relative_date returns just now for very recent posts"""
        from ..serializers import BlogPostSerializer

        post = BlogPost.objects.create(
            title="Just Now", description="D", content="C", category="ai", date=django_timezone.now()
        )
        serializer = BlogPostSerializer(post)
        self.assertEqual(serializer.data["relative_date"], "방금 전")

    def test_blog_write_serializer_invalid_category(self):
        """BlogPostWriteSerializer rejects invalid category"""
        from ..serializers import BlogPostWriteSerializer

        data = {"title": "T", "description": "D", "content": "C", "category": "invalid_cat"}
        serializer = BlogPostWriteSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_blog_comment_validate_author_name_too_short(self):
        """BlogCommentSerializer rejects author_name shorter than 2 chars"""
        from ..serializers import BlogCommentSerializer

        post = BlogPost.objects.create(title="P", description="D", content="C", category="ai")
        data = {"post": post.pk, "author_name": "A", "content": "Some content here"}
        serializer = BlogCommentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("author_name", serializer.errors)

    def test_blog_comment_validate_content_empty(self):
        """BlogCommentSerializer rejects empty content"""
        from ..serializers import BlogCommentSerializer

        post = BlogPost.objects.create(title="P2", description="D", content="C", category="ai")
        data = {"post": post.pk, "author_name": "TestUser", "content": "   "}
        serializer = BlogCommentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_blog_comment_validate_content_too_long(self):
        """BlogCommentSerializer rejects content over 1000 chars"""
        from ..serializers import BlogCommentSerializer

        post = BlogPost.objects.create(title="P3", description="D", content="C", category="ai")
        data = {"post": post.pk, "author_name": "TestUser", "content": "x" * 1001}
        serializer = BlogCommentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_contact_name_with_special_chars(self):
        """ContactSerializer rejects names with special characters"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test@User!",
            "email": "t@test.com",
            "subject": "Hello there!",
            "message": "This is a valid message for testing.",
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("name", serializer.errors)

    def test_contact_blocked_email_domain(self):
        """ContactSerializer rejects blocked email domains"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "test@tempmail.org",
            "subject": "Hello there!",
            "message": "This is a valid message for testing.",
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)

    def test_contact_phone_empty_passes(self):
        """ContactSerializer allows empty phone"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "valid@example.com",
            "subject": "Hello there!",
            "message": "This is a valid message for testing.",
            "phone": "",
        }
        serializer = ContactSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_contact_subject_too_short(self):
        """ContactSerializer rejects subject shorter than 5 chars"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "valid@example.com",
            "subject": "Hi",
            "message": "This is a valid message for testing.",
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("subject", serializer.errors)

    def test_contact_subject_too_long(self):
        """ContactSerializer rejects subject over 200 chars"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "valid@example.com",
            "subject": "A" * 201,
            "message": "This is a valid message for testing.",
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("subject", serializer.errors)

    def test_contact_message_too_long(self):
        """ContactSerializer rejects message over 2000 chars"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "valid@example.com",
            "subject": "Valid Subject",
            "message": "A" * 2001,
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("message", serializer.errors)

    def test_contact_spam_keyword_detection(self):
        """ContactSerializer rejects messages with 2+ spam keywords"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "valid@example.com",
            "subject": "Valid Subject",
            "message": "대출 받으시고 투자 하세요 이것은 충분히 긴 메시지입니다",
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("message", serializer.errors)

    def test_contact_company_too_long(self):
        """ContactSerializer rejects company name over 100 chars"""
        from ..serializers import ContactSerializer

        data = {
            "name": "Test User",
            "email": "valid@example.com",
            "subject": "Valid Subject",
            "message": "This is a valid message for testing.",
            "company": "A" * 101,
        }
        serializer = ContactSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("company", serializer.errors)

    def test_newsletter_name_too_short(self):
        """NewsletterSubscriptionSerializer rejects name shorter than 2 chars"""
        from ..serializers import NewsletterSubscriptionSerializer

        data = {"email": "test@example.com", "name": "A"}
        serializer = NewsletterSubscriptionSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("name", serializer.errors)

    def test_newsletter_name_with_special_chars(self):
        """NewsletterSubscriptionSerializer rejects names with special characters"""
        from ..serializers import NewsletterSubscriptionSerializer

        data = {"email": "test@example.com", "name": "Test@123"}
        serializer = NewsletterSubscriptionSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("name", serializer.errors)

    def test_newsletter_valid_email_lowered(self):
        """NewsletterSubscriptionSerializer lowercases email"""
        from ..serializers import NewsletterSubscriptionSerializer

        data = {"email": "Test@Example.COM", "name": ""}
        serializer = NewsletterSubscriptionSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["email"], "test@example.com")

    def test_blog_comment_replies_for_child(self):
        """BlogCommentSerializer returns empty replies for child comments"""
        from ..serializers import BlogCommentSerializer

        post = BlogPost.objects.create(title="PR", description="D", content="C", category="ai")
        parent = BlogComment.objects.create(post=post, author_name="Parent", content="Parent comment")
        child = BlogComment.objects.create(post=post, author_name="Child", content="Reply", parent=parent)
        serializer = BlogCommentSerializer(child)
        self.assertEqual(serializer.data["replies"], [])


class SerializerRelativeDateDaysTestCase(TestCase):
    """Cover serializers.py line 123 — relative_date 'days' branch (1-30 days)"""

    def test_relative_date_days(self):
        """get_relative_date returns days for posts 1-30 days old"""
        from ..serializers import BlogPostSerializer

        post = BlogPost.objects.create(
            title="Days Old",
            description="D",
            content="C",
            category="ai",
            date=django_timezone.now() - timedelta(days=5),
        )
        serializer = BlogPostSerializer(post)
        self.assertIn("일 전", serializer.data["relative_date"])


class SerializerValidationEdgeCasesTestCase(TestCase):
    """Cover serializers.py lines 165, 197, 303, 328 via direct validator calls.

    DRF's built-in field validators (ChoiceField, max_length) run before custom
    validate_* methods, so we call the validators directly to cover those branches.
    """

    def test_blog_write_serializer_invalid_category(self):
        """BlogPostWriteSerializer.validate_category rejects invalid category (line 165)"""
        from ..serializers import BlogPostWriteSerializer

        serializer = BlogPostWriteSerializer()
        with self.assertRaises(serializers.ValidationError):
            serializer.validate_category("nonexistent_category")

    def test_blog_write_serializer_valid_category(self):
        """BlogPostWriteSerializer.validate_category accepts valid category"""
        from ..serializers import BlogPostWriteSerializer

        serializer = BlogPostWriteSerializer()
        result = serializer.validate_category("ai")
        self.assertEqual(result, "ai")

    def test_comment_content_empty_after_strip(self):
        """BlogCommentSerializer.validate_content rejects whitespace-only content (line 197)"""
        from ..serializers import BlogCommentSerializer

        serializer = BlogCommentSerializer()
        with self.assertRaises(serializers.ValidationError):
            serializer.validate_content("   ")

    def test_comment_content_over_1000_chars(self):
        """BlogCommentSerializer.validate_content rejects > 1000 chars"""
        from ..serializers import BlogCommentSerializer

        serializer = BlogCommentSerializer()
        with self.assertRaises(serializers.ValidationError):
            serializer.validate_content("x" * 1001)

    def test_contact_subject_too_long(self):
        """ContactSerializer.validate_subject rejects > 200 chars (line 303)"""
        from ..serializers import ContactSerializer

        serializer = ContactSerializer()
        with self.assertRaises(serializers.ValidationError):
            serializer.validate_subject("A" * 201)

    def test_contact_company_too_long(self):
        """ContactSerializer.validate_company rejects > 100 chars (line 328)"""
        from ..serializers import ContactSerializer

        serializer = ContactSerializer()
        with self.assertRaises(serializers.ValidationError):
            serializer.validate_company("C" * 101)


class UrlsDebugBranchTestCase(TestCase):
    """Cover urls.py line 94: DEBUG=True conditional URL registration"""

    def test_debug_urls_include_send_test_email(self):
        """When DEBUG=True, send-test-email URL is registered (line 94)"""
        import importlib

        from api import urls as urls_module

        with override_settings(DEBUG=True):
            importlib.reload(urls_module)
            url_names = [getattr(p, "name", None) for p in urls_module.urlpatterns]
            self.assertIn("send-test-email", url_names)

        # Reload with original settings to avoid side effects
        importlib.reload(urls_module)
