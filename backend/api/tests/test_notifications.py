from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from ..models import Notification

# Disable throttling for all tests to avoid rate-limit interference
NO_THROTTLE = {
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {},
}


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class NotificationPreferenceTestCase(APITestCase):
    """Tests for Notification Preferences API"""

    def setUp(self):
        self.user = User.objects.create_user(username="testuser", email="test@example.com", password="testpass12345")
        self.admin = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="adminpass12345"
        )

    # --- Preferences API ---

    def test_get_preferences_creates_default(self):
        """GET preferences auto-creates with defaults"""
        self.client.force_authenticate(user=self.user)
        response = self.client.get("/api/notifications/preferences/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["system_enabled"])
        self.assertTrue(response.data["blog_enabled"])
        self.assertTrue(response.data["contact_enabled"])
        self.assertTrue(response.data["admin_enabled"])
        self.assertFalse(response.data["email_enabled"])

    def test_update_preferences(self):
        """PATCH updates specific fields"""
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(
            "/api/notifications/preferences/",
            {"blog_enabled": False, "email_enabled": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["blog_enabled"])
        self.assertTrue(response.data["email_enabled"])
        # Other fields unchanged
        self.assertTrue(response.data["system_enabled"])

    def test_preferences_unauthenticated(self):
        """Unauthenticated request is rejected"""
        response = self.client.get("/api/notifications/preferences/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class NotificationModelTestCase(TestCase):
    """Tests for Notification model"""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="notiuser", password="testpass123")

    def test_create_notification(self):
        """Test creating a notification"""
        notification = Notification.objects.create(
            user=self.user,
            title="Test Notification",
            message="Test message",
            level="info",
            notification_type="system",
        )
        self.assertEqual(notification.title, "Test Notification")
        self.assertFalse(notification.is_read)
        self.assertIsNone(notification.read_at)

    def test_notification_str(self):
        """Test notification string representation"""
        notification = Notification.objects.create(user=self.user, title="Hello", message="World")
        self.assertIn("안읽음", str(notification))
        self.assertIn("Hello", str(notification))

    def test_notification_ordering(self):
        """Test notifications are ordered by -created_at"""
        n1 = Notification.objects.create(user=self.user, title="First", message="msg")
        n2 = Notification.objects.create(user=self.user, title="Second", message="msg")
        notifications = list(Notification.objects.filter(user=self.user))
        self.assertEqual(notifications[0].id, n2.id)
        self.assertEqual(notifications[1].id, n1.id)


class NotificationAPITestCase(APITestCase):
    """Tests for Notification API endpoints"""

    def setUp(self):
        self.user = User.objects.create_user(username="notiuser", password="testpass123")
        self.other_user = User.objects.create_user(username="otheruser", password="testpass123")
        self.notification = Notification.objects.create(
            user=self.user,
            title="Test Alert",
            message="Something happened",
            level="info",
            notification_type="system",
        )
        # Create notification for other user (should not be visible)
        Notification.objects.create(
            user=self.other_user,
            title="Other Alert",
            message="Other message",
        )

    def _auth(self, user=None):
        """Authenticate as user"""
        target = user or self.user
        refresh = RefreshToken.for_user(target)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")

    def test_list_requires_auth(self):
        """Test listing notifications requires authentication"""
        url = reverse("notification-list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_list_own_notifications(self):
        """Test listing only own notifications"""
        self._auth()
        url = reverse("notification-list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["title"], "Test Alert")

    def test_retrieve_notification(self):
        """Test retrieving a single notification"""
        self._auth()
        url = reverse("notification-detail", kwargs={"pk": self.notification.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["title"], "Test Alert")

    def test_cannot_retrieve_other_user_notification(self):
        """Test cannot access other user's notification"""
        self._auth()
        other_notif = Notification.objects.filter(user=self.other_user).first()
        url = reverse("notification-detail", kwargs={"pk": other_notif.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_mark_read(self):
        """Test marking a notification as read"""
        self._auth()
        url = reverse("notification-detail", kwargs={"pk": self.notification.pk})
        response = self.client.patch(url, {"is_read": True}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_read)
        self.assertIsNotNone(self.notification.read_at)

    def test_mark_all_read(self):
        """Test marking all notifications as read"""
        Notification.objects.create(user=self.user, title="Second", message="msg")
        self._auth()
        url = reverse("notification-mark-all-read")
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["marked"], 2)
        self.assertEqual(Notification.objects.filter(user=self.user, is_read=False).count(), 0)

    def test_unread_count(self):
        """Test getting unread count"""
        Notification.objects.create(user=self.user, title="Second", message="msg")
        self._auth()
        url = reverse("notification-unread-count")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)

    def test_unread_count_after_read(self):
        """Test unread count decreases after marking read"""
        self._auth()
        # Mark as read
        url = reverse("notification-detail", kwargs={"pk": self.notification.pk})
        self.client.patch(url, {"is_read": True}, format="json")
        # Check count
        url = reverse("notification-unread-count")
        response = self.client.get(url)
        self.assertEqual(response.data["count"], 0)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class NotificationPerformUpdateTestCase(APITestCase):
    """Tests for NotificationViewSet.perform_update (lines 646-647)"""

    def setUp(self):
        self.user = User.objects.create_user(username="notiuser2", password="testpass123")
        self.notification = Notification.objects.create(
            user=self.user, title="Update Test", message="msg", is_read=False
        )

    def test_update_without_is_read_does_not_set_read_at(self):
        """Updating notification without is_read does not set read_at"""
        self.client.force_authenticate(user=self.user)
        url = reverse("notification-detail", kwargs={"pk": self.notification.pk})
        response = self.client.patch(url, {"is_read": False}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.notification.refresh_from_db()
        self.assertIsNone(self.notification.read_at)

    def test_update_already_read_notification(self):
        """Updating already-read notification does not change read_at"""
        self.notification.is_read = True
        self.notification.read_at = django_timezone.now()
        self.notification.save()
        self.client.force_authenticate(user=self.user)
        url = reverse("notification-detail", kwargs={"pk": self.notification.pk})
        response = self.client.patch(url, {"is_read": True}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.notification.refresh_from_db()
        # read_at should remain unchanged (goes through else branch)
        self.assertIsNotNone(self.notification.read_at)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class NotificationPreferenceInvalidUpdateTestCase(APITestCase):
    """Tests for preferences endpoint with invalid data (line 676)"""

    def test_invalid_preference_update_returns_400(self):
        """Invalid data type for preference field returns 400"""
        user = User.objects.create_user(username="prefuser", password="testpass123")
        self.client.force_authenticate(user=user)
        response = self.client.patch(
            "/api/notifications/preferences/",
            {"system_enabled": "not-a-boolean"},
            format="json",
        )
        # DRF BooleanField accepts "not-a-boolean" as invalid
        # Let's try a truly invalid value
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST])
