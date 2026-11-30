import logging
import shutil
import tempfile
import time
from datetime import timedelta
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone as django_timezone
from rest_framework.test import APITestCase
from ..models import ContactAttempt, SiteVisit


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "middleware-test"}}
)
class RequestSecurityMiddlewareTestCase(TestCase):
    """Tests for RequestSecurityMiddleware — IP blocking, rate limiting, malicious patterns"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def tearDown(self):
        from django.core.cache import cache

        cache.clear()

    def test_blocked_ip_returns_403(self):
        """Temporarily blocked IP receives 403"""
        from django.core.cache import cache

        cache.set("temp_blocked_1.2.3.4", True, 3600)
        response = self.client.get("/api/health/", REMOTE_ADDR="1.2.3.4")
        self.assertEqual(response.status_code, 403)

    def test_rate_limiting_returns_429(self):
        """Exceeding rate limit returns 429"""
        from django.core.cache import cache

        # Set counter above threshold (use /api/categories/ — /api/health/ is exempt)
        cache.set("rate_limit_9.9.9.9", (time.time(), 100), 3600)
        response = self.client.get("/api/categories/", REMOTE_ADDR="9.9.9.9")
        self.assertEqual(response.status_code, 429)

    def test_health_check_exempt_from_rate_limiting(self):
        """Health check bypasses rate limiting even when IP is exhausted"""
        from django.core.cache import cache

        cache.set("rate_limit_127.0.0.1", (time.time(), 200), 3600)
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)

    def test_malicious_xss_in_path_blocked(self):
        """XSS pattern in URL path is blocked"""
        response = self.client.get("/api/<script>alert(1)</script>/", REMOTE_ADDR="11.11.11.11")
        self.assertEqual(response.status_code, 403)
        self.assertIn(b"Malicious", response.content)

    def test_malicious_sql_injection_in_query_param(self):
        """SQL injection pattern in query param is blocked"""
        response = self.client.get("/api/health/", {"q": "1 UNION SELECT * FROM users"}, REMOTE_ADDR="22.22.22.22")
        self.assertEqual(response.status_code, 403)

    def test_malicious_value_in_repeated_query_param_blocked(self):
        """A payload in a non-last value of a repeated key is still checked.

        QueryDict.items() yields only the last value per key, so the check
        used to pass `?q=<payload>&q=ok`.
        """
        cases = ("q=<script>x</script>&q=ok", "q=1 UNION SELECT 1&q=ok", "q=ok&q=<script>x</script>")
        # One IP per case: a detection temp-blocks the IP, which would also return 403
        for i, qs in enumerate(cases):
            with self.subTest(qs=qs):
                response = self.client.get(f"/api/health/?{qs}", REMOTE_ADDR=f"22.22.23.{i + 1}")
                self.assertEqual(response.status_code, 403)
                self.assertIn(b"Malicious", response.content)

    def test_path_traversal_blocked(self):
        """Path traversal pattern is blocked"""
        response = self.client.get("/api/../etc/passwd", REMOTE_ADDR="33.33.33.33")
        self.assertEqual(response.status_code, 403)

    def test_normal_request_passes(self):
        """Normal request passes through middleware"""
        response = self.client.get("/api/health/", REMOTE_ADDR="44.44.44.44")
        self.assertEqual(response.status_code, 200)

    def test_malicious_request_blocks_ip_temporarily(self):
        """Malicious request triggers temp IP block"""
        from django.core.cache import cache

        self.client.get("/api/<script>alert(1)</script>/", REMOTE_ADDR="55.55.55.55")
        self.assertTrue(cache.get("temp_blocked_55.55.55.55"))

    def test_block_escalation_increments_count(self):
        """Multiple blocks increment the block count"""
        from django.core.cache import cache

        from api.middleware import RequestSecurityMiddleware

        middleware = RequestSecurityMiddleware(lambda r: None)
        middleware.block_ip_temporarily("66.66.66.66")
        middleware.block_ip_temporarily("66.66.66.66")
        middleware.block_ip_temporarily("66.66.66.66")
        block_count = cache.get("block_count_66.66.66.66")
        self.assertEqual(block_count, 3)

    def test_malicious_post_body_blocked(self):
        """Malicious content in POST body is blocked"""
        response = self.client.post(
            "/api/health/",
            data="DROP TABLE users",
            content_type="text/plain",
            REMOTE_ADDR="77.77.77.77",
        )
        self.assertEqual(response.status_code, 403)

    # ---- False-positive regression guards ----
    # The attack patterns are specific (e.g. `union\s+select`, not bare `union`)
    # but regex changes under maintenance can accidentally broaden them. These
    # tests lock in the expectation that common English words which happen to
    # share a substring with an attack keyword are NOT blocked. A hit here
    # would lock legitimate users out of forms, comments, and search.

    def test_legitimate_union_word_not_blocked(self):
        """Bare 'union' (no 'select' follow-up) must pass through."""
        response = self.client.get(
            "/api/health/",
            {"q": "union workers meeting schedule"},
            REMOTE_ADDR="44.44.44.101",
        )
        self.assertEqual(response.status_code, 200)

    def test_legitimate_select_word_not_blocked(self):
        """Bare 'select' (no preceding 'union') must pass through."""
        response = self.client.get(
            "/api/health/",
            {"q": "please select your preferred option"},
            REMOTE_ADDR="44.44.44.102",
        )
        self.assertEqual(response.status_code, 200)

    def test_legitimate_script_word_not_blocked(self):
        """Bare 'script' (not a full <script> tag) must pass through."""
        response = self.client.get(
            "/api/health/",
            {"q": "typescript guide for beginners"},
            REMOTE_ADDR="44.44.44.103",
        )
        self.assertEqual(response.status_code, 200)

    def test_legitimate_drop_word_not_blocked(self):
        """Bare 'drop' (no 'table' follow-up) must pass through."""
        response = self.client.get(
            "/api/health/",
            {"q": "drop by our office on friday"},
            REMOTE_ADDR="44.44.44.104",
        )
        self.assertEqual(response.status_code, 200)

    def test_legitimate_insert_word_not_blocked(self):
        """Bare 'insert' (no 'into' follow-up) must pass through."""
        response = self.client.get(
            "/api/health/",
            {"q": "insert image here"},
            REMOTE_ADDR="44.44.44.105",
        )
        self.assertEqual(response.status_code, 200)


class RateLimitWindowTestCase(TestCase):
    """RequestSecurityMiddleware.is_rate_limited on FileBasedCache, the production backend.

    RequestSecurityMiddlewareTestCase uses LocMemCache, whose incr() keeps the
    key's expiry; BaseCache.incr(), which FileBasedCache inherits, resets it to
    the default TIMEOUT. The window bug therefore cannot reproduce there.
    """

    def setUp(self):
        from unittest.mock import patch

        from api.middleware import RequestSecurityMiddleware

        cache_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, cache_dir, ignore_errors=True)
        # Same backend and TIMEOUT as config/settings.py
        override = self.settings(
            CACHES={
                "default": {
                    "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
                    "LOCATION": cache_dir,
                    "TIMEOUT": 300,
                }
            }
        )
        override.enable()
        self.addCleanup(override.disable)

        self.now = 1_000_000.0
        clock = patch("time.time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

        self.middleware = RequestSecurityMiddleware(lambda r: None)

    def _requests(self, ip, count, gap):
        """Make `count` requests `gap` seconds apart; return the 1-based indices that were limited."""
        limited = []
        for i in range(1, count + 1):
            if self.middleware.is_rate_limited(ip):
                limited.append(i)
            self.now += gap
        return limited

    def test_101st_request_within_an_hour_is_limited(self):
        self.assertEqual(self._requests("10.0.0.1", 101, 1), [101])

    def test_steady_client_under_the_limit_is_never_limited(self):
        # 15 requests/hour for 8 hours. The old incr()-based counter never
        # expired with 4-minute gaps and limited request #101.
        self.assertEqual(self._requests("10.0.0.2", 120, 240), [])

    def test_counter_survives_a_gap_longer_than_the_default_timeout(self):
        # The old counter expired after any 5-minute pause, resetting to 0.
        self._requests("10.0.0.3", 100, 1)
        self.now += 360
        self.assertTrue(self.middleware.is_rate_limited("10.0.0.3"))

    def test_window_resets_one_hour_after_the_first_request(self):
        self._requests("10.0.0.4", 101, 1)
        self.now += 3600
        self.assertFalse(self.middleware.is_rate_limited("10.0.0.4"))

    def test_window_ends_on_time_for_a_client_straddling_the_boundary(self):
        # Fast requests across the window end must not keep extending it
        self._requests("10.0.0.6", 101, 1)
        self.now = 1_000_000.0 + 3600 - 2
        limited = self._requests("10.0.0.6", 8, 0.5)
        # Requests 1-4 land before the end (limited); 5-8 land at/after it (new window)
        self.assertEqual(limited, [1, 2, 3, 4])

    def test_legacy_int_counter_starts_a_new_window(self):
        from django.core.cache import cache

        # Format written before this change; must not raise on the first deploy
        cache.set("rate_limit_10.0.0.5", 100, 3600)
        self.assertFalse(self.middleware.is_rate_limited("10.0.0.5"))


class ContentSecurityMiddlewareTestCase(TestCase):
    """Tests for ContentSecurityMiddleware — security headers"""

    def test_csp_header_present(self):
        """Response includes Content-Security-Policy header"""
        response = self.client.get("/api/health/")
        self.assertIn("Content-Security-Policy", response)

    def test_x_content_type_options_header(self):
        """Response includes X-Content-Type-Options: nosniff"""
        response = self.client.get("/api/health/")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_x_frame_options_header(self):
        """Response includes X-Frame-Options: DENY"""
        response = self.client.get("/api/health/")
        self.assertEqual(response["X-Frame-Options"], "DENY")

    def test_legacy_xss_filter_is_disabled(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response["X-XSS-Protection"], "0")

    def test_referrer_policy_header(self):
        """Response includes Referrer-Policy header"""
        response = self.client.get("/api/health/")
        self.assertEqual(response["Referrer-Policy"], "strict-origin-when-cross-origin")

    def test_permissions_policy_header(self):
        """Response includes Permissions-Policy header"""
        response = self.client.get("/api/health/")
        self.assertIn("Permissions-Policy", response)
        self.assertIn("camera=()", response["Permissions-Policy"])


class APIResponseTimeMiddlewareTestCase(TestCase):
    """Tests for APIResponseTimeMiddleware"""

    @override_settings(DEBUG=True)
    def test_response_time_header_in_debug(self):
        """X-Response-Time header is set in debug mode"""
        response = self.client.get("/api/health/")
        self.assertIn("X-Response-Time", response)


class ContentSecurityMiddlewareServerHeaderTestCase(TestCase):
    """Cover middleware.py line 179 — Server header removal"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_server_header_removed(self):
        """ContentSecurityMiddleware removes Server header if present"""
        from django.http import HttpResponse
        from django.test import RequestFactory

        from api.middleware import ContentSecurityMiddleware

        factory = RequestFactory()
        request = factory.get("/api/health/")
        response = HttpResponse("OK")
        response["Server"] = "Apache/2.4"

        middleware = ContentSecurityMiddleware(lambda r: response)
        result = middleware(request)
        self.assertNotIn("Server", result)


class APIResponseTimeSlowRequestTestCase(TestCase):
    """Cover middleware.py line 196 — slow request logging"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_slow_request_logged(self):
        """Slow request (>3s) triggers warning log"""
        from unittest.mock import patch

        from django.http import HttpResponse
        from django.test import RequestFactory

        from api.middleware import APIResponseTimeMiddleware

        factory = RequestFactory()
        request = factory.get("/api/health/")

        response = HttpResponse("OK")
        middleware = APIResponseTimeMiddleware(lambda r: response)

        # Simulate 4-second gap between start and end of request
        with patch("api.middleware.time") as mock_time:
            mock_time.time.side_effect = [100.0, 104.0]
            with patch("api.middleware.logger") as mock_logger:
                middleware(request)
                mock_logger.warning.assert_called_once()
                self.assertIn("Slow request", mock_logger.warning.call_args[0][0])


class SecurityCheckCommandTestCase(TestCase):
    """Tests for security_check management command (0% -> ~80%)"""

    def setUp(self):
        from django.core.cache import cache
        from django.core.management import call_command

        cache.clear()
        self.call_command = call_command

    def test_check_action_default(self):
        """Default 'check' action runs security check and outputs results"""
        from io import StringIO

        out = StringIO()
        self.call_command("security_check", stdout=out)
        output = out.getvalue()
        self.assertIn("보안 상태 확인", output)

    def test_check_action_explicit(self):
        """Explicit --action=check runs security check"""
        from io import StringIO

        out = StringIO()
        self.call_command("security_check", "--action=check", stdout=out)
        output = out.getvalue()
        self.assertIn("보안 상태 확인", output)

    @override_settings(DEBUG=True)
    def test_check_reports_debug_mode(self):
        """Check action reports DEBUG mode issue"""
        from io import StringIO

        out = StringIO()
        self.call_command("security_check", "--action=check", stdout=out)
        output = out.getvalue()
        self.assertIn("DEBUG", output)

    @override_settings(CORS_ALLOW_ALL_ORIGINS=True)
    def test_check_reports_cors_all_origins(self):
        """Check action reports CORS_ALLOW_ALL_ORIGINS issue"""
        from io import StringIO

        out = StringIO()
        self.call_command("security_check", "--action=check", stdout=out)
        output = out.getvalue()
        self.assertIn("CORS_ALLOW_ALL_ORIGINS", output)

    def test_unblock_action_with_blocked_ip(self):
        """Unblock action removes temporary block for given IP"""
        from io import StringIO

        from django.core.cache import cache

        cache.set("temp_blocked_1.2.3.4", True, 3600)
        cache.set("rate_limit_1.2.3.4", 50, 3600)
        cache.set("block_count_1.2.3.4", 2, 86400)

        out = StringIO()
        self.call_command("security_check", "--action=unblock", "--ip=1.2.3.4", stdout=out)
        output = out.getvalue()
        self.assertIn("임시 차단이 해제되었습니다", output)
        self.assertIn("모든 제한이 해제되었습니다", output)
        self.assertIsNone(cache.get("temp_blocked_1.2.3.4"))
        self.assertIsNone(cache.get("rate_limit_1.2.3.4"))
        self.assertIsNone(cache.get("block_count_1.2.3.4"))

    def test_unblock_action_without_block(self):
        """Unblock action reports when IP is not blocked"""
        from io import StringIO

        out = StringIO()
        self.call_command("security_check", "--action=unblock", "--ip=5.5.5.5", stdout=out)
        output = out.getvalue()
        self.assertIn("임시 차단 상태가 아닙니다", output)

    def test_unblock_action_without_ip(self):
        """Unblock action without --ip shows error message"""
        from io import StringIO

        out = StringIO()
        err = StringIO()
        self.call_command("security_check", "--action=unblock", stdout=out, stderr=err)
        output = out.getvalue()
        self.assertIn("IP 주소를 제공해주세요", output)

    def test_stats_action(self):
        """Stats action displays security statistics"""
        from io import StringIO

        # Create some test data
        ContactAttempt.objects.create(ip_address="10.0.0.1", email="test@test.com", attempt_count=1)
        SiteVisit.objects.create(ip_address="10.0.0.1", user_agent="ua", page_path="/")

        out = StringIO()
        self.call_command("security_check", "--action=stats", stdout=out)
        output = out.getvalue()
        self.assertIn("보안 통계", output)
        self.assertIn("오늘 문의 시도", output)
        self.assertIn("오늘 사이트 방문", output)
        self.assertIn("주간 문의 시도", output)

    def test_stats_action_empty_db(self):
        """Stats action works with empty database"""
        from io import StringIO

        out = StringIO()
        self.call_command("security_check", "--action=stats", stdout=out)
        output = out.getvalue()
        self.assertIn("보안 통계", output)


class SecurityCacheKeyTestCase(TestCase):
    """The per-IP cache key strings are pinned: middleware writes them, security_check deletes them."""

    def test_key_strings(self):
        from ..constants import block_count_key, rate_limit_key, temp_block_key

        self.assertEqual(temp_block_key("1.2.3.4"), "temp_blocked_1.2.3.4")
        self.assertEqual(rate_limit_key("1.2.3.4"), "rate_limit_1.2.3.4")
        self.assertEqual(block_count_key("1.2.3.4"), "block_count_1.2.3.4")

    def test_clean_action_removed(self):
        """--action=clean only deleted hardcoded 192.168.1.x keys and was removed"""
        from django.core.management import call_command
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("security_check", "--action=clean")


class SecurityCheckEdgeCasesTestCase(TestCase):
    """Cover security_check.py lines 78, 150-151"""

    @override_settings(
        DEBUG=False,
        SECRET_KEY="a" * 50,
        ALLOWED_HOSTS=["emelmujiro.com"],
        CORS_ALLOW_ALL_ORIGINS=False,
        SECURE_CONTENT_TYPE_NOSNIFF=True,
        X_FRAME_OPTIONS="DENY",
        EMAIL_HOST_USER="user@example.com",
        RECAPTCHA_PUBLIC_KEY="test-key",
    )
    def test_security_check_all_pass(self):
        """security_check reports success when all settings are correct (line 78)"""
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("security_check", "--action=check", stdout=out)
        output = out.getvalue()
        self.assertIn("올바르게 구성되었습니다", output)

    @override_settings(SECRET_KEY="short")
    def test_security_check_short_secret_key(self):
        """security_check reports short SECRET_KEY (line 47)"""
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("security_check", "--action=check", stdout=out)
        output = out.getvalue()
        self.assertIn("SECRET_KEY", output)

    @override_settings(
        DEBUG=False,
        SECRET_KEY="a" * 50,
        ALLOWED_HOSTS=["emelmujiro.com"],
        SECURE_CONTENT_TYPE_NOSNIFF=False,
        X_FRAME_OPTIONS="",
    )
    def test_security_check_missing_headers(self):
        """security_check reports missing security headers (line 64)"""
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("security_check", "--action=check", stdout=out)
        output = out.getvalue()
        self.assertIn("SECURE_CONTENT_TYPE_NOSNIFF", output)
        self.assertIn("X_FRAME_OPTIONS", output)

    def test_security_check_stats_db_error(self):
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import call_command

        out = StringIO()
        with patch("api.models.SiteVisit.objects") as mock_qs:
            mock_qs.filter.side_effect = DatabaseError("DB error")
            call_command("security_check", "--action=stats", stdout=out)

        self.assertIn("오류 발생: DB error", out.getvalue())

    def test_security_check_stats_propagates_unexpected_errors(self):
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import call_command

        with patch("api.models.SiteVisit.objects") as mock_qs:
            mock_qs.filter.side_effect = RuntimeError("Unexpected error")
            with self.assertRaisesMessage(RuntimeError, "Unexpected error"):
                call_command("security_check", "--action=stats", stdout=StringIO())


class APIAccessLogTestCase(APITestCase):
    """The access log is the only request-level record of api.emelmujiro.com
    traffic — gunicorn writes none, Django's file logs sit at WARNING, and the
    backend container's logs are discarded on every deploy. These assert the
    three properties that make it usable for that job."""

    def _capture(self, path, **extra):
        with self.assertLogs("api.access", level="INFO") as captured:
            self.client.get(path, **extra)
            # assertLogs fails the test if nothing was logged, so emit a
            # sentinel to distinguish "nothing logged" from "logged nothing
            # useful" in the exclusion tests below.
            logging.getLogger("api.access").info("sentinel")
        return [r for r in captured.output if not r.endswith("sentinel")]

    def test_logs_api_request_with_referer_and_user_agent(self):
        """Referer and UA are the fields that separate first-party traffic
        from an external consumer. Without them the log cannot answer the
        question it exists for."""
        lines = self._capture(
            "/api/blog-posts/",
            HTTP_REFERER="https://emelmujiro.com/insights",
            HTTP_USER_AGENT="Mozilla/5.0 (probe)",
        )
        self.assertEqual(len(lines), 1)
        entry = lines[0]
        self.assertIn("GET /api/blog-posts/", entry)
        self.assertIn('ref="https://emelmujiro.com/insights"', entry)
        self.assertIn('ua="Mozilla/5.0 (probe)"', entry)
        self.assertIn("ip=", entry)

    def test_excludes_health_check(self):
        """The Docker probe hits /api/health/ every 30s (~2,880/day). Logging
        it would rotate real requests out of the file."""
        self.assertEqual(self._capture("/api/health/"), [])

    def test_ignores_non_api_paths(self):
        self.assertEqual(self._capture("/admin/"), [])


class CleanupSiteVisitsCommandTestCase(TestCase):
    """Tests for cleanup_sitevisits management command"""

    def setUp(self):
        from django.core.management import call_command

        self.call_command = call_command
        # Create old and recent visits
        now = django_timezone.now()
        SiteVisit.objects.create(ip_address="10.0.0.1", user_agent="ua", page_path="/old")
        SiteVisit.objects.create(ip_address="10.0.0.2", user_agent="ua", page_path="/recent")
        # Manually update visit_time for old visit
        old_visit = SiteVisit.objects.get(page_path="/old")
        SiteVisit.objects.filter(pk=old_visit.pk).update(visit_time=now - timedelta(days=100))

    def test_dry_run_does_not_delete(self):
        """Dry run shows count but does not delete records"""
        from io import StringIO

        out = StringIO()
        self.call_command("cleanup_sitevisits", "--dry-run", stdout=out)
        output = out.getvalue()
        self.assertIn("Would delete", output)
        self.assertEqual(SiteVisit.objects.count(), 2)

    def test_deletes_old_records(self):
        """Command deletes records older than default 90 days"""
        from io import StringIO

        out = StringIO()
        self.call_command("cleanup_sitevisits", stdout=out)
        output = out.getvalue()
        self.assertIn("Deleted", output)
        self.assertEqual(SiteVisit.objects.count(), 1)
        self.assertTrue(SiteVisit.objects.filter(page_path="/recent").exists())

    def test_custom_days(self):
        """Command respects custom --days parameter"""
        from io import StringIO

        out = StringIO()
        # With days=200, nothing should be deleted (oldest is 100 days)
        self.call_command("cleanup_sitevisits", "--days=200", stdout=out)
        output = out.getvalue()
        self.assertIn("No old SiteVisit records", output)
        self.assertEqual(SiteVisit.objects.count(), 2)

    def test_no_old_records(self):
        """Command handles case with no old records gracefully"""
        from io import StringIO

        SiteVisit.objects.all().delete()
        SiteVisit.objects.create(ip_address="10.0.0.1", user_agent="ua", page_path="/new")
        out = StringIO()
        self.call_command("cleanup_sitevisits", stdout=out)
        output = out.getvalue()
        self.assertIn("No old SiteVisit records", output)
        self.assertEqual(SiteVisit.objects.count(), 1)
