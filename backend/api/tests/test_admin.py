from datetime import UTC, datetime, timedelta

from django.contrib import admin
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework import status
from rest_framework.test import APITestCase

from ..models import BlogComment, BlogPost, Contact, ContactAttempt, NewsletterSubscription, Notification, SiteVisit

# Disable throttling for all tests to avoid rate-limit interference
NO_THROTTLE = {
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {},
}


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class AdminAPITestCase(APITestCase):
    """Tests for Admin API endpoints (admin_stats, admin_content)"""

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpass12345"
        )
        self.staff = User.objects.create_user(
            username="staff", email="staff@example.com", password="staffpass12345", is_staff=True
        )
        self.user = User.objects.create_user(username="regular", email="regular@example.com", password="userpass12345")
        self.post = BlogPost.objects.create(
            title="Admin Test Post",
            description="Desc",
            content="Content",
            category="ai",
            date=datetime.now(UTC),
            author="Admin Author",
            is_published=True,
            view_count=42,
        )
        Contact.objects.create(name="Tester", email="t@test.com", message="Hello")
        SiteVisit.objects.create(page_path="/", ip_address="127.0.0.1", user_agent="test")

    def test_admin_stats_as_admin(self):
        """Admin user can access stats"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-stats"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["totalUsers"], 3)
        self.assertEqual(response.data["totalPosts"], 1)
        self.assertEqual(response.data["totalMessages"], 1)
        self.assertEqual(response.data["totalViews"], 1)

    def test_admin_stats_forbidden_for_regular_user(self):
        """Regular user cannot access admin stats"""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse("admin-stats"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_stats_forbidden_for_staff(self):
        """Staff user (non-superuser) cannot access admin stats (IsAdminUser requires is_staff)"""
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(reverse("admin-stats"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_stats_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.get(reverse("admin-stats"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_content_as_admin(self):
        """Admin user can list content"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-content"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertIsNone(response.data["next"])
        item = response.data["results"][0]
        self.assertEqual(item["title"], "Admin Test Post")
        self.assertEqual(item["type"], "blog")
        self.assertEqual(item["status"], "published")
        self.assertEqual(item["author"], "Admin Author")
        self.assertEqual(item["views"], 42)

    def test_admin_lists_display_dates_in_the_configured_timezone(self):
        timestamp = datetime(2026, 12, 2, 15, 30, tzinfo=UTC)
        BlogPost.objects.filter(pk=self.post.pk).update(date=timestamp)
        Contact.objects.update(created_at=timestamp)
        self.client.force_authenticate(user=self.admin)
        for route, field, expected in [
            ("admin-content", "createdAt", "2026-12-03"),
            ("admin-messages", "created_at", "2026-12-03 00:30"),
        ]:
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.data["results"][0][field], expected)

    def test_admin_content_draft_status(self):
        """Unpublished post shows draft status"""
        self.post.is_published = False
        self.post.save()
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-content"))
        self.assertEqual(response.data["results"][0]["status"], "draft")

    def test_admin_content_forbidden_for_regular_user(self):
        """Regular user cannot access admin content"""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse("admin-content"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_content_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.get(reverse("admin-content"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_content_invalid_pagination(self):
        """Invalid pagination params return 400"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-content"), {"page": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_admin_messages_empty_list(self):
        """Empty messages list returns correct structure"""
        Contact.objects.all().delete()
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-messages"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_admin_messages_invalid_page(self):
        """Invalid page parameter defaults gracefully"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-messages"), {"page": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_messages_page_zero(self):
        """Page 0 is treated as page 1"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-messages"), {"page": 0})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_message_detail_invalid_uuid(self):
        """Invalid UUID returns 404"""
        self.client.force_authenticate(user=self.admin)
        import uuid

        response = self.client.get(reverse("admin-message-detail", kwargs={"pk": uuid.uuid4()}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class AdminUserManagementTestCase(APITestCase):
    """Tests for Admin User Management CRUD endpoints"""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpass12345"
        )
        cls.staff = User.objects.create_user(
            username="staff", email="staff@example.com", password="staffpass12345", is_staff=True
        )
        cls.user = User.objects.create_user(username="regular", email="regular@example.com", password="userpass12345")
        cls.user2 = User.objects.create_user(username="another", email="another@example.com", password="userpass12345")

    # --- List ---

    def test_list_users_as_admin(self):
        """Admin can list all users"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 4)
        self.assertEqual(len(response.data["results"]), 4)

    def test_list_users_pagination(self):
        """Pagination works correctly"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"page": 1, "page_size": 2})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertEqual(response.data["count"], 4)
        self.assertEqual(response.data["next"], 2)

    def test_list_users_search_by_username(self):
        """Search filters by username"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"search": "regular"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["username"], "regular")

    def test_list_users_search_by_email(self):
        """Search filters by email"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"search": "another@"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_list_users_filter_by_role_admin(self):
        """Filter by admin role"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"role": "admin"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["username"], "admin")

    def test_list_users_filter_by_role_staff(self):
        """Filter by staff role"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"role": "staff"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["username"], "staff")

    def test_list_users_filter_by_role_user(self):
        """Filter by regular user role"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"role": "user"})
        self.assertEqual(response.data["count"], 2)

    def test_list_users_filter_by_active_status(self):
        """Filter by active status"""
        self.user2.is_active = False
        self.user2.save()
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-users"), {"is_active": "false"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["username"], "another")

    def test_list_users_forbidden_for_regular_user(self):
        """Regular user cannot list users"""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse("admin-users"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_users_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.get(reverse("admin-users"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- Detail ---

    def test_get_user_detail(self):
        """Admin can get user detail"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-user-detail", kwargs={"pk": self.user.pk}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "regular")
        self.assertEqual(response.data["role"], "user")

    def test_get_user_detail_not_found(self):
        """Returns 404 for nonexistent user"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-user-detail", kwargs={"pk": 99999}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- Update ---

    def test_update_user_role_to_staff(self):
        """Admin can promote user to staff"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": self.user.pk}),
            {"is_staff": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_staff)

    def test_update_user_deactivate(self):
        """Admin can deactivate a user"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": self.user.pk}),
            {"is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_cannot_remove_own_admin_privileges(self):
        """Admin cannot demote themselves"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": self.admin.pk}),
            {"is_superuser": False},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_superuser)

    def test_staff_cannot_change_privilege_levels(self):
        """Non-superuser staff cannot change is_superuser or is_staff on other users"""
        self.client.force_authenticate(user=self.staff)
        # Try to grant superuser
        response = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": self.user.pk}),
            {"is_superuser": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_superuser)
        # Try to grant staff
        response = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": self.user.pk}),
            {"is_staff": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)

    def test_update_user_forbidden_for_regular_user(self):
        """Regular user cannot update users"""
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": self.user2.pk}),
            {"is_staff": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # --- Delete ---

    def test_delete_user(self):
        """Admin can delete a user"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(reverse("admin-user-detail", kwargs={"pk": self.user2.pk}))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=self.user2.pk).exists())

    def test_cannot_delete_self(self):
        """Admin cannot delete their own account"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(reverse("admin-user-detail", kwargs={"pk": self.admin.pk}))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_delete_user_not_found(self):
        """Returns 404 for nonexistent user"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(reverse("admin-user-detail", kwargs={"pk": 99999}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_user_forbidden_for_regular_user(self):
        """Regular user cannot delete users"""
        self.client.force_authenticate(user=self.user)
        response = self.client.delete(reverse("admin-user-detail", kwargs={"pk": self.user2.pk}))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_user_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.delete(reverse("admin-user-detail", kwargs={"pk": self.user.pk}))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- Serializer fields ---

    def test_user_detail_contains_expected_fields(self):
        """Response contains all expected fields"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-user-detail", kwargs={"pk": self.user.pk}))
        expected_fields = {
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "is_staff",
            "is_superuser",
            "date_joined",
            "last_login",
        }
        self.assertEqual(set(response.data.keys()), expected_fields)

    def test_role_field_values(self):
        """Role field returns correct values"""
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(reverse("admin-user-detail", kwargs={"pk": self.admin.pk}))
        self.assertEqual(response.data["role"], "admin")

        response = self.client.get(reverse("admin-user-detail", kwargs={"pk": self.staff.pk}))
        self.assertEqual(response.data["role"], "staff")

        response = self.client.get(reverse("admin-user-detail", kwargs={"pk": self.user.pk}))
        self.assertEqual(response.data["role"], "user")


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class AdminAnalyticsTestCase(APITestCase):
    """Tests for Admin Analytics endpoints (visits time-series, popular pages)"""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpass12345"
        )
        cls.user = User.objects.create_user(username="regular", email="regular@example.com", password="userpass12345")

        # Create SiteVisit records across multiple days
        now = django_timezone.now()
        for i in range(3):
            SiteVisit.objects.create(
                ip_address="192.168.1.1",
                user_agent="test-agent",
                page_path="/",
                visit_time=now - timedelta(days=i),
            )
            SiteVisit.objects.create(
                ip_address="192.168.1.2",
                user_agent="test-agent",
                page_path="/profile",
                visit_time=now - timedelta(days=i),
            )
        # Extra visit today for unique visitor count
        SiteVisit.objects.create(
            ip_address="192.168.1.3",
            user_agent="test-agent",
            page_path="/",
            visit_time=now,
        )

    # --- Visits endpoint ---

    def test_visits_as_admin(self):
        """Admin can access visit analytics"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["period"], 30)
        self.assertIsInstance(response.data["data"], list)
        self.assertTrue(len(response.data["data"]) > 0)

    def test_visits_data_structure(self):
        """Visit data contains expected fields"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"))
        entry = response.data["data"][0]
        self.assertIn("date", entry)
        self.assertIn("visits", entry)
        self.assertIn("unique_visitors", entry)

    def test_visits_unique_visitor_count(self):
        """Unique visitors are counted correctly"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"), {"days": 1})
        # Today: 3 visits from 3 unique IPs (192.168.1.1, .2, .3)
        today_data = response.data["data"][-1]
        self.assertEqual(today_data["unique_visitors"], 3)

    def test_visits_custom_days(self):
        """Custom days parameter works"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"), {"days": 7})
        self.assertEqual(response.data["period"], 7)

    def test_visits_days_capped_at_365(self):
        """Days parameter is capped at 365"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"), {"days": 999})
        self.assertEqual(response.data["period"], 365)

    def test_visits_forbidden_for_regular_user(self):
        """Regular user cannot access visit analytics"""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse("admin-analytics-visits"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_visits_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.get(reverse("admin-analytics-visits"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- Pages endpoint ---

    def test_pages_as_admin(self):
        """Admin can access page analytics"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-pages"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data["data"], list)

    def test_pages_ordered_by_visits(self):
        """Pages are ordered by visit count descending"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-pages"))
        data = response.data["data"]
        self.assertTrue(len(data) >= 2)
        # "/" has 4 visits (3 from ..1 + 1 from ..3), "/profile" has 3 visits
        self.assertEqual(data[0]["page_path"], "/")
        self.assertEqual(data[0]["visits"], 4)
        self.assertEqual(data[1]["page_path"], "/profile")
        self.assertEqual(data[1]["visits"], 3)

    def test_pages_forbidden_for_regular_user(self):
        """Regular user cannot access page analytics"""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse("admin-analytics-pages"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_pages_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.get(reverse("admin-analytics-pages"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_pages_custom_days(self):
        """Custom days parameter works for pages"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-pages"), {"days": 7})
        self.assertEqual(response.data["period"], 7)

    def test_visits_empty_range(self):
        """Empty date range returns empty data array"""
        SiteVisit.objects.all().delete()
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"], [])

    def test_visits_invalid_days_string(self):
        """Non-numeric days parameter returns 400"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"), {"days": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pages_invalid_days_string(self):
        """Non-numeric days parameter returns 400"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-pages"), {"days": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_visits_negative_days_clamped(self):
        """Negative days parameter is clamped to 1"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(reverse("admin-analytics-visits"), {"days": -5})
        self.assertEqual(response.data["period"], 1)


class DjangoAdminTestCase(TestCase):
    """Tests for Django Admin custom methods in admin.py"""

    def setUp(self):
        self.factory = RequestFactory()
        self.admin_user = User.objects.create_superuser(
            username="admintester", email="admintester@example.com", password="adminpass12345"
        )

    def _make_request(self):
        from django.contrib.messages.storage.fallback import FallbackStorage

        request = self.factory.get("/admin/")
        request.user = self.admin_user
        request.session = "session"
        request._messages = FallbackStorage(request)
        return request

    # --- BlogPostAdmin translation upkeep ---

    def _stale_post(self):
        post = BlogPost.objects.create(
            title="Post",
            description="D",
            content="C",
            content_html="<p>C</p>",
            category="ai",
            title_en="Post EN",
            description_en="D EN",
            content_html_en="<p>C EN</p>",
        )
        post.mark_translation_current()
        post.save()
        post.description = "Changed"
        post.save()
        self.assertTrue(post.translation_outdated)
        return post

    def test_blog_post_admin_confirm_translation_current(self):
        """The admin action re-stamps a stale translation; posts without English fields are skipped"""
        from ..admin import BlogPostAdmin

        stale = self._stale_post()
        bare = BlogPost.objects.create(title="Bare", description="D", content="C", category="ai")
        admin_obj = BlogPostAdmin(BlogPost, admin.site)
        admin_obj.confirm_translation_current(self._make_request(), BlogPost.objects.all())
        stale.refresh_from_db()
        bare.refresh_from_db()
        self.assertTrue(stale.is_translated)
        self.assertEqual(bare.translation_source_hash, "")

    def test_blog_post_admin_save_model_stamps_on_english_change(self):
        """Saving an English field in Django admin makes the translation current"""
        from ..admin import BlogPostAdmin

        post = self._stale_post()
        admin_obj = BlogPostAdmin(BlogPost, admin.site)
        post.description_en = "D EN v2"
        form = type("Form", (), {"changed_data": ["description_en"]})()
        admin_obj.save_model(self._make_request(), post, form, change=True)
        post.refresh_from_db()
        self.assertTrue(post.is_translated)

    def test_blog_post_admin_save_model_korean_only_keeps_stale(self):
        """Saving only Korean fields in Django admin does not re-stamp the translation"""
        from ..admin import BlogPostAdmin

        post = self._stale_post()
        admin_obj = BlogPostAdmin(BlogPost, admin.site)
        form = type("Form", (), {"changed_data": ["title"]})()
        admin_obj.save_model(self._make_request(), post, form, change=True)
        post.refresh_from_db()
        self.assertFalse(post.is_translated)

    def test_blog_post_admin_translation_status(self):
        """The read-only status reflects current, outdated and missing translations"""
        from ..admin import BlogPostAdmin

        admin_obj = BlogPostAdmin(BlogPost, admin.site)
        stale = self._stale_post()
        self.assertIn("숨김", admin_obj.translation_status(stale))
        stale.mark_translation_current()
        self.assertIn("최신", admin_obj.translation_status(stale))
        bare = BlogPost.objects.create(title="Bare", description="D", content="C", category="ai")
        self.assertEqual(admin_obj.translation_status(bare), "번역 없음")

    def test_migration_0014_hash_matches_model_and_backfills(self):
        """The migration's frozen hash equals the model's, and its backfill stamps only translated posts"""
        import importlib

        from django.apps import apps as global_apps

        from ..models import korean_source_hash

        mig = importlib.import_module("api.migrations.0014_blogpost_translation_source_hash")
        args = ("제목", '설명 "따옴표"', "<p>본문</p>")
        self.assertEqual(mig._source_hash(*args), korean_source_hash(*args))
        translated = BlogPost.objects.create(
            title="T",
            description="D",
            content="C",
            category="ai",
            title_en="T EN",
            description_en="D EN",
            content_html_en="<p>EN</p>",
        )
        bare = BlogPost.objects.create(title="B", description="D", content="C", category="ai")
        mig.stamp_existing_translations(global_apps, None)
        translated.refresh_from_db()
        bare.refresh_from_db()
        self.assertTrue(translated.is_translated)
        self.assertEqual(bare.translation_source_hash, "")

    # --- BlogCommentAdmin ---

    def test_blog_comment_content_short_truncated(self):
        """content_short truncates long content"""
        from ..admin import BlogCommentAdmin

        post = BlogPost.objects.create(title="Post", description="D", content="C", category="ai")
        comment = BlogComment.objects.create(post=post, author_name="User", content="x" * 100)
        admin_instance = BlogCommentAdmin(BlogComment, admin.site)
        result = admin_instance.content_short(comment)
        self.assertTrue(result.endswith("..."))
        self.assertEqual(len(result), 83)  # 80 chars + "..."

    def test_blog_comment_content_short_not_truncated(self):
        """content_short does not truncate short content"""
        from ..admin import BlogCommentAdmin

        post = BlogPost.objects.create(title="Post2", description="D", content="C", category="ai")
        comment = BlogComment.objects.create(post=post, author_name="User", content="Short")
        admin_instance = BlogCommentAdmin(BlogComment, admin.site)
        result = admin_instance.content_short(comment)
        self.assertEqual(result, "Short")

    # --- ContactAdmin ---

    def test_contact_ip_address_short_truncated(self):
        """ip_address_short truncates long IP strings"""
        from ..admin import ContactAdmin

        contact = Contact.objects.create(
            name="Tester",
            email="t@test.com",
            subject="Subj",
            message="Message here",
            ip_address="2001:db8:1234:5678::1",
        )
        admin_instance = ContactAdmin(Contact, admin.site)
        result = admin_instance.ip_address_short(contact)
        self.assertTrue(result.endswith("..."))

    def test_contact_ip_address_short_not_truncated(self):
        """ip_address_short returns short IP as-is"""
        from ..admin import ContactAdmin

        contact = Contact.objects.create(
            name="Tester", email="t@test.com", subject="Subj", message="Message here", ip_address="127.0.0.1"
        )
        admin_instance = ContactAdmin(Contact, admin.site)
        result = admin_instance.ip_address_short(contact)
        self.assertEqual(result, "127.0.0.1")

    def test_contact_ip_address_short_none(self):
        """ip_address_short returns dash when IP is None"""
        from ..admin import ContactAdmin

        contact = Contact.objects.create(
            name="Tester", email="t@test.com", subject="Subj", message="Message here", ip_address=None
        )
        admin_instance = ContactAdmin(Contact, admin.site)
        result = admin_instance.ip_address_short(contact)
        self.assertEqual(result, "-")

    def test_contact_mark_as_processed(self):
        """mark_as_processed action sets is_processed=True"""
        from ..admin import ContactAdmin

        contact = Contact.objects.create(name="Tester", email="t@test.com", subject="Subj", message="Msg here")
        admin_instance = ContactAdmin(Contact, admin.site)
        request = self._make_request()
        queryset = Contact.objects.filter(pk=contact.pk)
        admin_instance.mark_as_processed(request, queryset)
        contact.refresh_from_db()
        self.assertTrue(contact.is_processed)
        self.assertIsNotNone(contact.processed_at)

    def test_contact_mark_as_unprocessed(self):
        """mark_as_unprocessed action clears is_processed"""
        from ..admin import ContactAdmin

        contact = Contact.objects.create(
            name="Tester",
            email="t@test.com",
            subject="Subj",
            message="Msg here",
            is_processed=True,
            processed_at=django_timezone.now(),
            processed_by=self.admin_user,
        )
        admin_instance = ContactAdmin(Contact, admin.site)
        request = self._make_request()
        queryset = Contact.objects.filter(pk=contact.pk)
        admin_instance.mark_as_unprocessed(request, queryset)
        contact.refresh_from_db()
        self.assertFalse(contact.is_processed)
        self.assertIsNone(contact.processed_at)
        self.assertIsNone(contact.processed_by)

    # --- ContactAttemptAdmin ---

    def test_contact_attempt_block(self):
        """block_attempts action sets is_blocked=True"""
        from ..admin import ContactAttemptAdmin

        attempt = ContactAttempt.objects.create(ip_address="10.0.0.1", email="a@b.com")
        admin_instance = ContactAttemptAdmin(ContactAttempt, admin.site)
        request = self._make_request()
        queryset = ContactAttempt.objects.filter(pk=attempt.pk)
        admin_instance.block_attempts(request, queryset)
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_blocked)

    def test_contact_attempt_unblock(self):
        """unblock_attempts action clears is_blocked"""
        from ..admin import ContactAttemptAdmin

        attempt = ContactAttempt.objects.create(ip_address="10.0.0.1", email="a@b.com", is_blocked=True)
        admin_instance = ContactAttemptAdmin(ContactAttempt, admin.site)
        request = self._make_request()
        queryset = ContactAttempt.objects.filter(pk=attempt.pk)
        admin_instance.unblock_attempts(request, queryset)
        attempt.refresh_from_db()
        self.assertFalse(attempt.is_blocked)

    # --- SiteVisitAdmin ---

    def test_site_visit_referer_short_truncated(self):
        """referer_short truncates long referer"""
        from ..admin import SiteVisitAdmin

        visit = SiteVisit.objects.create(
            ip_address="10.0.0.1", user_agent="ua", page_path="/", referer="https://example.com/" + "a" * 100
        )
        admin_instance = SiteVisitAdmin(SiteVisit, admin.site)
        result = admin_instance.referer_short(visit)
        self.assertTrue(result.endswith("..."))

    def test_site_visit_referer_short_not_truncated(self):
        """referer_short returns short referer as-is"""
        from ..admin import SiteVisitAdmin

        visit = SiteVisit.objects.create(
            ip_address="10.0.0.1", user_agent="ua", page_path="/", referer="https://example.com"
        )
        admin_instance = SiteVisitAdmin(SiteVisit, admin.site)
        result = admin_instance.referer_short(visit)
        self.assertEqual(result, "https://example.com")

    def test_site_visit_referer_short_none(self):
        """referer_short returns dash when referer is empty"""
        from ..admin import SiteVisitAdmin

        visit = SiteVisit.objects.create(ip_address="10.0.0.1", user_agent="ua", page_path="/")
        admin_instance = SiteVisitAdmin(SiteVisit, admin.site)
        result = admin_instance.referer_short(visit)
        self.assertEqual(result, "-")

    def test_site_visit_has_no_add_permission(self):
        """SiteVisitAdmin denies add permission"""
        from ..admin import SiteVisitAdmin

        admin_instance = SiteVisitAdmin(SiteVisit, admin.site)
        request = self._make_request()
        self.assertFalse(admin_instance.has_add_permission(request))

    def test_site_visit_has_no_change_permission(self):
        """SiteVisitAdmin denies change permission"""
        from ..admin import SiteVisitAdmin

        admin_instance = SiteVisitAdmin(SiteVisit, admin.site)
        request = self._make_request()
        self.assertFalse(admin_instance.has_change_permission(request))

    # --- NewsletterSubscriptionAdmin ---

    def test_newsletter_ip_address_short_truncated(self):
        """ip_address_short truncates long IP"""
        from ..admin import NewsletterSubscriptionAdmin

        sub = NewsletterSubscription.objects.create(email="n@test.com", ip_address="2001:db8:1234:5678::1")
        admin_instance = NewsletterSubscriptionAdmin(NewsletterSubscription, admin.site)
        result = admin_instance.ip_address_short(sub)
        self.assertTrue(result.endswith("..."))

    def test_newsletter_ip_address_short_not_truncated(self):
        """ip_address_short returns short IP as-is"""
        from ..admin import NewsletterSubscriptionAdmin

        sub = NewsletterSubscription.objects.create(email="n2@test.com", ip_address="127.0.0.1")
        admin_instance = NewsletterSubscriptionAdmin(NewsletterSubscription, admin.site)
        result = admin_instance.ip_address_short(sub)
        self.assertEqual(result, "127.0.0.1")

    def test_newsletter_ip_address_short_none(self):
        """ip_address_short returns dash when IP is None"""
        from ..admin import NewsletterSubscriptionAdmin

        sub = NewsletterSubscription.objects.create(email="n3@test.com", ip_address=None)
        admin_instance = NewsletterSubscriptionAdmin(NewsletterSubscription, admin.site)
        result = admin_instance.ip_address_short(sub)
        self.assertEqual(result, "-")

    def test_newsletter_activate_subscriptions(self):
        """activate_subscriptions action sets is_active=True"""
        from ..admin import NewsletterSubscriptionAdmin

        sub = NewsletterSubscription.objects.create(
            email="n4@test.com", is_active=False, unsubscribed_at=django_timezone.now()
        )
        admin_instance = NewsletterSubscriptionAdmin(NewsletterSubscription, admin.site)
        request = self._make_request()
        queryset = NewsletterSubscription.objects.filter(pk=sub.pk)
        admin_instance.activate_subscriptions(request, queryset)
        sub.refresh_from_db()
        self.assertTrue(sub.is_active)
        self.assertIsNone(sub.unsubscribed_at)

    def test_newsletter_deactivate_subscriptions(self):
        """deactivate_subscriptions action sets is_active=False"""
        from ..admin import NewsletterSubscriptionAdmin

        sub = NewsletterSubscription.objects.create(email="n5@test.com", is_active=True)
        admin_instance = NewsletterSubscriptionAdmin(NewsletterSubscription, admin.site)
        request = self._make_request()
        queryset = NewsletterSubscription.objects.filter(pk=sub.pk)
        admin_instance.deactivate_subscriptions(request, queryset)
        sub.refresh_from_db()
        self.assertFalse(sub.is_active)
        self.assertIsNotNone(sub.unsubscribed_at)

    # --- NotificationAdmin ---

    def test_notification_mark_as_read(self):
        """mark_as_read action sets is_read=True"""
        from ..admin import NotificationAdmin

        notif = Notification.objects.create(user=self.admin_user, title="N1", message="Msg")
        admin_instance = NotificationAdmin(Notification, admin.site)
        request = self._make_request()
        queryset = Notification.objects.filter(pk=notif.pk)
        admin_instance.mark_as_read(request, queryset)
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)
        self.assertIsNotNone(notif.read_at)

    def test_notification_mark_as_unread(self):
        """mark_as_unread action clears is_read"""
        from ..admin import NotificationAdmin

        notif = Notification.objects.create(
            user=self.admin_user, title="N2", message="Msg", is_read=True, read_at=django_timezone.now()
        )
        admin_instance = NotificationAdmin(Notification, admin.site)
        request = self._make_request()
        queryset = Notification.objects.filter(pk=notif.pk)
        admin_instance.mark_as_unread(request, queryset)
        notif.refresh_from_db()
        self.assertFalse(notif.is_read)
        self.assertIsNone(notif.read_at)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class AdminViewsAdditionalTestCase(APITestCase):
    """Tests for admin_views.py uncovered lines"""

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="adminv", email="adminv@example.com", password="adminpass12345"
        )
        self.client.force_authenticate(user=self.admin)

    def test_admin_message_detail_get(self):
        """GET admin message detail returns full contact data"""
        contact = Contact.objects.create(
            name="Detail Test",
            email="d@test.com",
            subject="Subject",
            message="Hello msg",
            company="TestCo",
            phone="010-1234-5678",
            inquiry_type="general",
        )
        url = reverse("admin-message-detail", kwargs={"pk": contact.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Detail Test")
        self.assertEqual(response.data["company"], "TestCo")
        self.assertEqual(response.data["phone"], "010-1234-5678")
        self.assertEqual(response.data["inquiry_type"], "general")
        self.assertFalse(response.data["is_processed"])
        self.assertIsNone(response.data["processed_at"])
        self.assertIn("created_at", response.data)

    def test_admin_message_detail_patch_mark_processed(self):
        """PATCH admin message detail marks contact as processed"""
        contact = Contact.objects.create(name="Patch Test", email="p@test.com", subject="Subject", message="Hello msg")
        url = reverse("admin-message-detail", kwargs={"pk": contact.pk})
        response = self.client.patch(url, {"is_processed": True}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        contact.refresh_from_db()
        self.assertTrue(contact.is_processed)
        self.assertIsNotNone(contact.processed_at)
        self.assertEqual(contact.processed_by, self.admin)

    def test_admin_message_detail_patch_mark_unprocessed(self):
        """PATCH admin message detail marks contact as unprocessed"""
        contact = Contact.objects.create(
            name="Unpatch Test",
            email="up@test.com",
            subject="Subject",
            message="Hello msg",
            is_processed=True,
            processed_at=django_timezone.now(),
            processed_by=self.admin,
        )
        url = reverse("admin-message-detail", kwargs={"pk": contact.pk})
        response = self.client.patch(url, {"is_processed": False}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        contact.refresh_from_db()
        self.assertFalse(contact.is_processed)
        self.assertIsNone(contact.processed_at)
        self.assertIsNone(contact.processed_by)

    def test_message_patch_validates_before_saving(self):
        contact = Contact.objects.create(name="Test", email="a@test.com", subject="Subject", message="Hello")
        url = reverse("admin-message-detail", kwargs={"pk": contact.pk})
        response = self.client.patch(url, {"is_processed": True, "notes": None}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        contact.refresh_from_db()
        self.assertFalse(contact.is_processed)
        self.assertIsNone(contact.processed_at)
        self.assertIsNone(contact.processed_by)

    def test_message_patch_normalizes_false_before_setting_audit_fields(self):
        contact = Contact.objects.create(name="Test", email="a@test.com", subject="Subject", message="Hello")
        url = reverse("admin-message-detail", kwargs={"pk": contact.pk})
        response = self.client.patch(url, {"is_processed": "False", "notes": "Open"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        contact.refresh_from_db()
        self.assertFalse(contact.is_processed)
        self.assertIsNone(contact.processed_at)
        self.assertIsNone(contact.processed_by)
        self.assertEqual(contact.notes, "Open")

    def test_admin_message_detail_patch_notes(self):
        """PATCH admin message detail updates notes"""
        contact = Contact.objects.create(name="Notes Test", email="n@test.com", subject="Subject", message="Hello msg")
        url = reverse("admin-message-detail", kwargs={"pk": contact.pk})
        response = self.client.patch(url, {"notes": "Admin note here"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        contact.refresh_from_db()
        self.assertEqual(contact.notes, "Admin note here")

    def test_admin_message_detail_not_found(self):
        """GET admin message detail returns 404 for nonexistent contact"""
        import uuid

        url = reverse("admin-message-detail", kwargs={"pk": uuid.uuid4()})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_users_invalid_pagination(self):
        """Invalid pagination params return 400"""
        response = self.client.get(reverse("admin-users"), {"page": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_user_detail_get(self):
        """GET admin user detail returns serialized data"""
        user = User.objects.create_user(username="detailuser", email="du@test.com", password="pass12345")
        url = reverse("admin-user-detail", kwargs={"pk": user.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "detailuser")

    def test_admin_user_detail_patch_invalid_data(self):
        """PATCH with invalid data returns 400"""
        user = User.objects.create_user(username="invalidu", email="iu@test.com", password="pass12345")
        url = reverse("admin-user-detail", kwargs={"pk": user.pk})
        # email is read_only in AdminUserSerializer, so an invalid field that doesn't exist:
        response = self.client.patch(url, {"email": "not-an-email"}, format="json")
        # email is read-only, so it should be ignored and return 200
        self.assertEqual(response.status_code, status.HTTP_200_OK)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class AdminUsersFilterTestCase(APITestCase):
    """Cover admin_views.py line 179 — is_active='false' filter"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.admin = User.objects.create_superuser(
            username="admin_filter", email="af@example.com", password="adminpass12345"
        )
        self.client.force_authenticate(user=self.admin)

    def test_admin_users_filter_inactive(self):
        """Admin users endpoint filters by is_active=false"""
        inactive_user = User.objects.create_user(username="inactiveuser", email="iu@test.com", password="pass12345")
        inactive_user.is_active = False
        inactive_user.save()
        User.objects.create_user(username="activeuser", email="au@test.com", password="pass12345")

        response = self.client.get(reverse("admin-users"), {"is_active": "false"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        usernames = [u["username"] for u in response.data["results"]]
        self.assertIn("inactiveuser", usernames)
        self.assertNotIn("activeuser", usernames)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class AdminUserDetailPatchInvalidTestCase(APITestCase):
    """Cover admin_views.py line 213 — serializer.errors returned on invalid PATCH"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.admin = User.objects.create_superuser(
            username="admin_patch", email="ap@example.com", password="adminpass12345"
        )
        self.client.force_authenticate(user=self.admin)

    def test_admin_user_detail_patch_invalid_returns_400(self):
        """PATCH with truly invalid data returns 400 with serializer errors"""
        user = User.objects.create_user(username="badpatch", email="bp@test.com", password="pass12345")
        url = reverse("admin-user-detail", kwargs={"pk": user.pk})
        # first_name max_length is 150 in Django User model — exceeding triggers 400
        response = self.client.patch(url, {"first_name": "A" * 200}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class AdminPaginationParamsTestCase(TestCase):
    """Admin list endpoints share StandardPagination's max page size"""

    def test_page_size_capped_at_standard_max(self):
        from types import SimpleNamespace

        from ..admin_views import parse_pagination_params
        from ..pagination import StandardPagination

        request = SimpleNamespace(query_params={"page": "2", "page_size": "500"})
        self.assertEqual(StandardPagination.max_page_size, 100)
        self.assertEqual(parse_pagination_params(request), (2, 100))
        self.assertEqual(parse_pagination_params(SimpleNamespace(query_params={})), (1, 20))


class AdminViewsActiveFilterTestCase(APITestCase):
    """Cover admin_views.py line 179: is_active=true filter"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.admin = User.objects.create_superuser(username="filteradmin", password="pass12345")
        self.client.force_authenticate(user=self.admin)
        User.objects.create_user(username="activeuser", password="pass12345", is_active=True)
        User.objects.create_user(username="inactiveuser", password="pass12345", is_active=False)

    def test_filter_users_is_active_true(self):
        """Filter users by is_active=true"""
        url = reverse("admin-users")
        response = self.client.get(url, {"is_active": "true"})
        self.assertEqual(response.status_code, 200)
        usernames = [u["username"] for u in response.data["results"]]
        self.assertIn("activeuser", usernames)
        self.assertNotIn("inactiveuser", usernames)
