from datetime import UTC, datetime

from django.contrib.auth.models import User
from django.db import IntegrityError, models
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from ..models import BlogComment, BlogLike, BlogPost

# Disable throttling for all tests to avoid rate-limit interference
NO_THROTTLE = {
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {},
}


class BlogPostAPITestCase(APITestCase):
    """Tests for BlogPost API endpoints"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.blog_post = BlogPost.objects.create(
            title="Test Blog Post",
            description="Test description",
            content="Test content",
            category="ai",
            date=datetime.now(UTC),
            image_url="https://example.com/image.jpg",
            is_featured=True,
            view_count=0,
        )

    def test_is_translated_requires_title_description_and_body(self):
        """is_translated is true only when all three English fields are non-blank"""
        url = reverse("blog-detail", kwargs={"slug": self.blog_post.slug})
        self.assertFalse(self.client.get(url).data["is_translated"])
        cases = [
            ({"title_en": "T", "description_en": "D", "content_html_en": ""}, False),
            ({"title_en": "T", "description_en": "  ", "content_html_en": "<p>B</p>"}, False),
            ({"title_en": "", "description_en": "D", "content_html_en": "<p>B</p>"}, False),
            ({"title_en": "T", "description_en": "D", "content_html_en": "<p>B</p>"}, True),
        ]
        for fields, expected in cases:
            post = BlogPost.objects.get(pk=self.blog_post.pk)
            for key, value in fields.items():
                setattr(post, key, value)
            post.mark_translation_current()
            post.save()
            data = self.client.get(url).data
            self.assertEqual(data["is_translated"], expected, fields)
            if not expected:
                self.assertEqual((data["title_en"], data["description_en"], data["content_html_en"]), ("", "", ""))
        self.assertEqual(data["title_en"], "T")
        self.assertEqual(data["content_html_en"], "<p>B</p>")
        self.assertEqual(data["tags_en"], [])

    def test_list_blog_posts(self):
        """Test listing all blog posts"""
        url = reverse("blog-list")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertGreaterEqual(len(response.data["results"]), 1)

    def test_retrieve_blog_post(self):
        """Test retrieving a single blog post by pk"""
        url = reverse("blog-detail", kwargs={"slug": self.blog_post.slug})
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(response.data["title"], "Test Blog Post")
        self.assertEqual(response.data["id"], self.blog_post.pk)

    def test_filter_blog_posts_by_category(self):
        """Test filtering blog posts by category"""
        url = reverse("blog-list")
        BlogPost.objects.create(title="Other category", category="ml")
        second = BlogPost.objects.create(title="Another AI post", category="ai")
        BlogPost.objects.create(title="Unpublished AI post", category="ai", is_published=False)
        ids = []
        for page in (1, 2):
            response = self.client.get(url, {"category": "ai", "page_size": 1, "page": page})
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data["count"], 2)
            self.assertEqual(len(response.data["results"]), 1)
            ids.append(response.data["results"][0]["id"])
        self.assertCountEqual(ids, [self.blog_post.pk, second.pk])

    def test_featured_blog_posts(self):
        """Test filtering featured blog posts"""
        url = reverse("blog-list")
        response: Response = self.client.get(url, {"featured": "true"})  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data["results"]), 1)

    def test_search_blog_posts(self):
        """Test searching blog posts by query"""
        url = reverse("blog-list")
        response: Response = self.client.get(url, {"search": "Test"})  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data["results"]), 1)

    def test_search_no_results(self):
        """Test search with no matching results"""
        url = reverse("blog-list")
        response: Response = self.client.get(url, {"search": "nonexistent"})  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data["results"]), 0)

    def test_filter_invalid_category(self):
        """Test filtering by invalid category returns all posts"""
        url = reverse("blog-list")
        response: Response = self.client.get(url, {"category": "invalid"})  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        # Invalid category is ignored, returns all published posts
        self.assertGreaterEqual(len(response.data["results"]), 1)

    def test_unpublished_posts_hidden(self):
        """Test that unpublished posts are not listed"""
        BlogPost.objects.create(
            title="Draft Post",
            description="Draft",
            content="Draft content",
            category="ai",
            is_published=False,
        )
        url = reverse("blog-list")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data["results"]), 1)  # Only published post

    def test_retrieve_increments_view_count(self):
        """Test that retrieving a post increments view count"""
        from django.core.cache import cache

        cache.clear()  # Ensure no cached view keys
        url = reverse("blog-detail", kwargs={"slug": self.blog_post.slug})
        self.client.get(url, REMOTE_ADDR="203.0.113.1")  # type: ignore
        self.blog_post.refresh_from_db()
        self.assertEqual(self.blog_post.view_count, 1)

    def test_retrieve_nonexistent_post(self):
        """Test retrieving a post that doesn't exist"""
        url = reverse("blog-detail", kwargs={"slug": "non-existent-slug"})
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class BlogPostEnglishSearchTestCase(APITestCase):
    """?search= matches the English fields only when lang=en is sent"""

    @classmethod
    def setUpTestData(cls):
        cls.post = BlogPost.objects.create(
            title="한국어 제목",
            description="한국어 설명",
            content="한국어 본문",
            content_html="<p>한국어 본문</p>",
            title_en="Gradient descent explained",
            description_en="An English description",
            content_html_en="<p>English body</p>",
            category="ai",
        )
        cls.post.mark_translation_current()
        cls.post.save()
        cls.url = reverse("blog-list")

    def slugs(self, params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [item["slug"] for item in response.data["results"]]

    def test_english_word_absent_from_korean_fields(self):
        """The fixture word appears only in the English title"""
        self.assertTrue(self.post.is_translated)
        for field in ("title", "description", "content", "content_html"):
            self.assertNotIn("gradient", getattr(self.post, field).lower())

    def test_english_query_with_lang_en_finds_post(self):
        self.assertEqual(self.slugs({"search": "gradient", "lang": "en"}), [self.post.slug])

    def test_english_query_without_lang_misses_post(self):
        self.assertEqual(self.slugs({"search": "gradient"}), [])

    def test_other_lang_value_keeps_korean_only_search(self):
        self.assertEqual(self.slugs({"search": "gradient", "lang": "ko"}), [])

    def test_korean_query_with_lang_en_still_finds_post(self):
        self.assertEqual(self.slugs({"search": "한국어", "lang": "en"}), [self.post.slug])

    def test_english_description_and_body_match_with_lang_en(self):
        self.assertEqual(self.slugs({"search": "english description", "lang": "en"}), [self.post.slug])
        self.assertEqual(self.slugs({"search": "english body", "lang": "en"}), [self.post.slug])

    def test_english_search_uses_one_snapshot_during_an_edit(self):
        from unittest.mock import patch

        from ..pagination import StandardPagination

        paginate = StandardPagination.paginate_queryset

        def edit_before_pagination(paginator, posts, request, view=None):
            BlogPost.objects.filter(pk=self.post.pk).update(description="한국어 설명 수정")
            return paginate(paginator, posts, request, view)

        params = {"search": "gradient", "lang": "en", "page_size": 1}
        with patch.object(StandardPagination, "paginate_queryset", autospec=True, side_effect=edit_before_pagination):
            response = self.client.get(self.url, params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertTrue(response.data["results"][0]["is_translated"])
        self.assertEqual(response.data["results"][0]["title_en"], self.post.title_en)
        after_edit = self.client.get(self.url, params)
        self.assertEqual(after_edit.data["count"], 0)
        self.assertEqual(after_edit.data["results"], [])

    def test_stale_translation_is_hidden_from_public_reads_and_search(self):
        from django.core.cache import cache

        cache.clear()
        self.assertEqual(self.client.get(self.url).data["results"][0]["title_en"], self.post.title_en)
        BlogPost.objects.filter(pk=self.post.pk).update(description="한국어 설명 수정", tags_en=["example"])

        detail_url = reverse("blog-detail", kwargs={"slug": self.post.slug})
        for data in (self.client.get(self.url).data["results"][0], self.client.get(detail_url).data):
            self.assertFalse(data["is_translated"])
            self.assertTrue(data["translation_outdated"])
            self.assertEqual((data["title_en"], data["description_en"], data["content_html_en"]), ("", "", ""))
            self.assertEqual(data["tags_en"], [])
        self.assertEqual(self.slugs({"search": "gradient", "lang": "en"}), [])
        self.assertEqual(self.slugs({"search": "한국어", "lang": "en"}), [self.post.slug])
        response = self.client.get(detail_url, {"search": "gradient", "lang": "en"})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        staff = User.objects.create_user(username="translation-editor", is_staff=True)
        self.client.force_authenticate(user=staff)
        self.assertEqual(self.client.get(detail_url).data["title_en"], self.post.title_en)
        self.assertEqual(self.slugs({"search": "gradient", "lang": "en"}), [self.post.slug])

    def test_login_does_not_grant_access_to_stale_translation(self):
        reader = User.objects.create_user(username="translation-reader")
        access_token = RefreshToken.for_user(reader).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")

        detail_url = reverse("blog-detail", kwargs={"slug": self.post.slug})
        self.assertEqual(self.client.get(detail_url).data["title_en"], self.post.title_en)

        BlogPost.objects.filter(pk=self.post.pk).update(description="한국어 설명 수정")
        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["title_en"], "")
        self.assertEqual(self.slugs({"search": "gradient", "lang": "en"}), [])


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class BlogPostWriteAPITestCase(APITestCase):
    """Tests for BlogPost write API endpoints (create, update, delete)"""

    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create_superuser(
            username="admin", password="adminpass123", email="admin@test.com", first_name="Admin", last_name="User"
        )
        cls.regular_user = User.objects.create_user(
            username="regular", password="regularpass123", email="regular@test.com"
        )
        cls.blog_post = BlogPost.objects.create(
            title="Existing Post",
            description="Existing description",
            content="Existing content",
            category="ai",
        )
        cls.create_url = reverse("blog-list")
        cls.detail_url = reverse("blog-detail", kwargs={"slug": cls.blog_post.slug})

    def _auth_as(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

    def test_create_blog_post_as_admin(self):
        """Admin can create a blog post"""
        self._auth_as(self.admin_user)
        data = {
            "title": "New Post",
            "description": "New desc",
            "content": "New content body",
            "content_html": "<p>New content body</p>",
            "category": "ai",
            "tags": ["python", "ai"],
        }
        response = self.client.post(self.create_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(BlogPost.objects.count(), 2)
        created = BlogPost.objects.get(title="New Post")
        self.assertEqual(created.author, "Admin User")
        self.assertEqual(created.content_html, "<p>New content body</p>")
        self.assertTrue(len(created.slug) > 0)

    def test_patch_english_fields_marks_post_translated(self):
        """Admin PATCH of the three English fields flips is_translated; Korean fields are untouched"""
        self._auth_as(self.admin_user)
        data = {
            "title_en": "Existing Post (EN)",
            "description_en": "English description",
            "content_html_en": "<p>English body</p>",
            "tags_en": ["python"],
        }
        response = self.client.patch(self.detail_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        post = BlogPost.objects.get(pk=self.blog_post.pk)
        self.assertTrue(post.is_translated)
        self.assertEqual(post.title, "Existing Post")
        self.assertEqual(post.tags_en, ["python"])

    def _translate_existing_post(self):
        self._auth_as(self.admin_user)
        en = {"title_en": "T", "description_en": "D", "content_html_en": "<p>B</p>"}
        self.client.patch(self.detail_url, en, format="json")
        self.assertTrue(BlogPost.objects.get(pk=self.blog_post.pk).is_translated)

    def test_patch_korean_fields_withdraws_stale_translation(self):
        """A Korean-only edit keeps the English fields but stops serving them"""
        self._translate_existing_post()
        response = self.client.patch(self.detail_url, {"description": "Edited"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        post = BlogPost.objects.get(pk=self.blog_post.pk)
        self.assertEqual(post.description, "Edited")
        self.assertEqual(post.title_en, "T")
        self.assertFalse(post.is_translated)
        self.assertTrue(post.translation_outdated)
        data = self.client.get(self.detail_url).data
        self.assertEqual((data["is_translated"], data["translation_outdated"]), (False, True))

    def test_patch_korean_body_withdraws_stale_translation(self):
        """The rendered Korean body is part of the fingerprint, not just title and description"""
        self._translate_existing_post()
        self.client.patch(self.detail_url, {"content_html": "<p>New body</p>"}, format="json")
        self.assertFalse(BlogPost.objects.get(pk=self.blog_post.pk).is_translated)

    def test_patch_non_text_fields_keeps_translation(self):
        """Publishing state, tags and image are not translated text and do not withdraw it"""
        self._translate_existing_post()
        self.client.patch(
            self.detail_url,
            {"is_featured": True, "tags": ["x"], "image_url": "https://example.com/i.png"},
            format="json",
        )
        self.assertTrue(BlogPost.objects.get(pk=self.blog_post.pk).is_translated)

    def test_patch_korean_and_english_together_stays_translated(self):
        """Updating both languages in one request stamps the new Korean text"""
        self._translate_existing_post()
        data = {"description": "Edited", "description_en": "Edited EN"}
        self.client.patch(self.detail_url, data, format="json")
        self.assertTrue(BlogPost.objects.get(pk=self.blog_post.pk).is_translated)

    def test_patch_english_after_korean_edit_restores_translation(self):
        """Re-saving the English fields after a Korean edit makes the translation current again"""
        self._translate_existing_post()
        self.client.patch(self.detail_url, {"title": "New title"}, format="json")
        self.assertFalse(BlogPost.objects.get(pk=self.blog_post.pk).is_translated)
        self.client.patch(self.detail_url, {"title_en": "New title EN"}, format="json")
        self.assertTrue(BlogPost.objects.get(pk=self.blog_post.pk).is_translated)

    def test_create_with_english_fields_is_translated(self):
        """A post created with all three English fields is translated from the start"""
        self._auth_as(self.admin_user)
        data = {
            "title": "Bilingual",
            "description": "desc",
            "content": "body",
            "content_html": "<p>body</p>",
            "category": "ai",
            "title_en": "Bilingual EN",
            "description_en": "desc EN",
            "content_html_en": "<p>body EN</p>",
        }
        response = self.client.post(self.create_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(BlogPost.objects.get(title="Bilingual").is_translated)

    def test_create_blog_post_as_regular_user_forbidden(self):
        """Non-admin user cannot create a blog post"""
        self._auth_as(self.regular_user)
        data = {"title": "Forbidden Post", "description": "Desc", "content": "Content", "category": "ai"}
        response = self.client.post(self.create_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_blog_post_unauthenticated(self):
        """Unauthenticated user cannot create a blog post"""
        data = {"title": "Anon Post", "description": "Desc", "content": "Content", "category": "ai"}
        response = self.client.post(self.create_url, data, format="json")
        self.assertIn(response.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

    def test_update_blog_post_as_admin(self):
        """Admin can update a blog post"""
        self._auth_as(self.admin_user)
        data = {"title": "Updated Title", "content_html": "<p>Updated</p>"}
        response = self.client.patch(self.detail_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.blog_post.refresh_from_db()
        self.assertEqual(self.blog_post.title, "Updated Title")
        self.assertEqual(self.blog_post.content_html, "<p>Updated</p>")

    def test_update_blog_post_as_regular_user_forbidden(self):
        """Non-admin user cannot update a blog post"""
        self._auth_as(self.regular_user)
        data = {"title": "Hacked Title"}
        response = self.client.patch(self.detail_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_blog_post_as_admin(self):
        """Admin can delete a blog post"""
        self._auth_as(self.admin_user)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(BlogPost.objects.count(), 0)

    def test_delete_blog_post_as_regular_user_forbidden(self):
        """Non-admin user cannot delete a blog post"""
        self._auth_as(self.regular_user)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_toggle_publish(self):
        """Admin can toggle publish status"""
        self._auth_as(self.admin_user)
        self.assertTrue(self.blog_post.is_published)
        url = reverse("blog-toggle-publish", kwargs={"slug": self.blog_post.slug})
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.blog_post.refresh_from_db()
        self.assertFalse(self.blog_post.is_published)
        # Toggle back
        response = self.client.post(url)
        self.blog_post.refresh_from_db()
        self.assertTrue(self.blog_post.is_published)

    def test_admin_sees_draft_posts(self):
        """Admin can see unpublished (draft) posts in list"""
        BlogPost.objects.create(
            title="Draft Post", description="Draft", content="Draft", category="ai", is_published=False
        )
        self._auth_as(self.admin_user)
        url = reverse("blog-list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [p["title"] for p in response.data["results"]]
        self.assertIn("Draft Post", titles)

    def test_anon_cannot_see_draft_posts(self):
        """Anonymous users cannot see draft posts"""
        BlogPost.objects.create(
            title="Draft Post", description="Draft", content="Draft", category="ai", is_published=False
        )
        url = reverse("blog-list")
        response = self.client.get(url)
        titles = [p["title"] for p in response.data["results"]]
        self.assertNotIn("Draft Post", titles)

    def test_create_with_invalid_category(self):
        """Creating with invalid category returns validation error"""
        self._auth_as(self.admin_user)
        data = {"title": "Bad Cat", "description": "Desc", "content": "C", "category": "invalid_cat"}
        response = self.client.post(self.create_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class BlogLikeAPITestCase(APITestCase):
    """Tests for blog post like API"""

    @classmethod
    def setUpTestData(cls):
        cls.post = BlogPost.objects.create(title="Likeable Post", description="Desc", content="Content", category="ai")
        cls.like_url = reverse("blog-like", kwargs={"slug": cls.post.slug})

    def test_like_post(self):
        """First like creates a BlogLike and increments count"""
        response = self.client.post(self.like_url, REMOTE_ADDR="10.0.0.1")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["liked"])
        self.assertEqual(response.data["likes"], 1)
        self.assertEqual(BlogLike.objects.count(), 1)

    def test_unlike_post(self):
        """Second like from same IP removes like"""
        self.client.post(self.like_url, REMOTE_ADDR="10.0.0.1")
        response = self.client.post(self.like_url, REMOTE_ADDR="10.0.0.1")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["liked"])
        self.assertEqual(response.data["likes"], 0)
        self.assertEqual(BlogLike.objects.count(), 0)

    def test_different_ips_can_like(self):
        """Different IPs can each like the same post"""
        self.client.post(self.like_url, REMOTE_ADDR="10.0.0.1")
        self.client.post(self.like_url, REMOTE_ADDR="10.0.0.2")
        self.post.refresh_from_db()
        self.assertEqual(self.post.likes, 2)
        self.assertEqual(BlogLike.objects.count(), 2)


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class BlogCommentAPITestCase(APITestCase):
    """Tests for blog comment API"""

    @classmethod
    def setUpTestData(cls):
        cls.post = BlogPost.objects.create(
            title="Commentable Post", description="Desc", content="Content", category="ai"
        )
        cls.comments_url = reverse("blog-comment-list", kwargs={"post_pk": cls.post.pk})

    def test_create_comment(self):
        """Anyone can create a comment"""
        data = {"author_name": "Test User", "content": "Great post!", "post": self.post.pk}
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(BlogComment.objects.count(), 1)
        self.assertEqual(response.data["author_name"], "Test User")

    def test_list_comments(self):
        """List only top-level comments for a post"""
        parent = BlogComment.objects.create(post=self.post, author_name="User1", content="Parent")
        BlogComment.objects.create(post=self.post, author_name="User2", content="Reply", parent=parent)
        response = self.client.get(self.comments_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)  # Only parent
        self.assertEqual(len(response.data[0]["replies"]), 1)  # Reply nested

    def test_create_reply(self):
        """Can create a reply to an existing comment"""
        parent = BlogComment.objects.create(post=self.post, author_name="User1", content="Parent")
        data = {"author_name": "User2", "content": "Reply!", "post": self.post.pk, "parent": parent.pk}
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(BlogComment.objects.count(), 2)

    def test_delete_comment_requires_admin(self):
        """Anonymous users cannot delete comments"""
        comment = BlogComment.objects.create(post=self.post, author_name="User1", content="Delete me")
        detail_url = reverse("blog-comment-detail", kwargs={"post_pk": self.post.pk, "pk": comment.pk})
        response = self.client.delete(detail_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(BlogComment.objects.count(), 1)

    def test_admin_can_delete_comment(self):
        """Admin can delete a comment"""
        admin = User.objects.create_superuser(username="commentadmin", email="ca@test.com", password="testpass12345")
        self.client.force_authenticate(user=admin)
        comment = BlogComment.objects.create(post=self.post, author_name="User1", content="Delete me")
        detail_url = reverse("blog-comment-detail", kwargs={"post_pk": self.post.pk, "pk": comment.pk})
        response = self.client.delete(detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(BlogComment.objects.count(), 0)

    def test_comment_spam_keywords_rejected(self):
        """Comment with 2+ spam keywords is rejected"""
        data = {
            "author_name": "Spammer",
            "content": "Check this casino and bitcoin opportunity!",
            "post": self.post.pk,
        }
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_comment_single_spam_keyword_allowed(self):
        """Comment with only 1 spam keyword is allowed"""
        data = {
            "author_name": "Normal User",
            "content": "I invested in bitcoin last year",
            "post": self.post.pk,
        }
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_comment_validation_short_name(self):
        """Name must be at least 2 characters"""
        data = {"author_name": "A", "content": "Test", "post": self.post.pk}
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_comment_validation_long_content(self):
        """Content must not exceed 1000 characters"""
        data = {"author_name": "User", "content": "x" * 1001, "post": self.post.pk}
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_toggle_like_on_listed_reply(self):
        parent = BlogComment.objects.create(post=self.post, author_name="Reader", content="First")
        reply = BlogComment.objects.create(post=self.post, parent=parent, author_name="Reader", content="Second")
        url = reverse("blog-comment-like", kwargs={"post_pk": self.post.pk, "pk": reply.pk})
        for liked in (True, False):
            response = self.client.post(url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data, {"liked": liked, "likes": int(liked)})
            row = self.client.get(self.comments_url).data[0]
            self.assertEqual(row["likes"], 0)
            self.assertEqual(row["replies"][0]["likes"], int(liked))

    def test_reject_reply_below_displayed_depth(self):
        parent = BlogComment.objects.create(post=self.post, author_name="Reader", content="First")
        reply = BlogComment.objects.create(post=self.post, parent=parent, author_name="Reader", content="Second")
        data = {"author_name": "Reader", "content": "Third", "post": self.post.pk, "parent": reply.pk}
        response = self.client.post(self.comments_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("parent", response.data)
        self.assertEqual(BlogComment.objects.count(), 2)

    def test_like_comment(self):
        """Can toggle like on a comment"""
        comment = BlogComment.objects.create(post=self.post, author_name="User1", content="Like me")
        like_url = reverse("blog-comment-like", kwargs={"post_pk": self.post.pk, "pk": comment.pk})
        response = self.client.post(like_url, REMOTE_ADDR="10.0.0.1")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["liked"])
        self.assertEqual(response.data["likes"], 1)

    def test_unlike_comment(self):
        """Second like from same IP unlikes"""
        comment = BlogComment.objects.create(post=self.post, author_name="User1", content="Like me")
        like_url = reverse("blog-comment-like", kwargs={"post_pk": self.post.pk, "pk": comment.pk})
        self.client.post(like_url, REMOTE_ADDR="10.0.0.1")
        response = self.client.post(like_url, REMOTE_ADDR="10.0.0.1")
        self.assertFalse(response.data["liked"])
        self.assertEqual(response.data["likes"], 0)

    def test_comments_for_different_posts_isolated(self):
        """Comments from different posts don't mix"""
        other_post = BlogPost.objects.create(title="Other", description="D", content="C", category="ai")
        BlogComment.objects.create(post=self.post, author_name="U1", content="C1")
        BlogComment.objects.create(post=other_post, author_name="U2", content="C2")
        response = self.client.get(self.comments_url)
        self.assertEqual(len(response.data), 1)


class CategoryListAPITestCase(APITestCase):
    """Tests for Category List API endpoint"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_category_list(self):
        """Test listing categories with post counts"""
        BlogPost.objects.create(
            title="AI Post",
            description="D",
            content="C",
            category="ai",
        )
        BlogPost.objects.create(
            title="ML Post",
            description="D",
            content="C",
            category="ml",
        )
        url = reverse("category-list")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data), 2)
        # Each category should have id, name, slug, count
        for cat in response.data:
            self.assertIn("id", cat)
            self.assertIn("name", cat)
            self.assertIn("slug", cat)
            self.assertIn("count", cat)

    def test_category_list_empty(self):
        """Test category list with no posts"""
        url = reverse("category-list")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data), 0)

    def test_category_excludes_unpublished(self):
        """Test that categories from unpublished posts are excluded"""
        BlogPost.objects.create(
            title="Hidden Post",
            description="D",
            content="C",
            category="cv",
            is_published=False,
        )
        url = reverse("category-list")
        response: Response = self.client.get(url)  # type: ignore
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        assert response.data is not None
        self.assertEqual(len(response.data), 0)


class CategoryCacheTestCase(APITestCase):
    """Tests for CategoryListView caching behaviour"""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_blog_list_applies_page_size_and_reflects_new_posts(self):
        for i in range(3):
            BlogPost.objects.create(title=f"P{i}", description="D", content="C", category="ai")
        url = reverse("blog-list")

        narrow = self.client.get(url, {"page_size": 1})
        self.assertEqual(len(narrow.data["results"]), 1)
        bare = self.client.get(url)
        self.assertEqual(len(bare.data["results"]), 3)

        BlogPost.objects.create(title="P3", description="D", content="C", category="ai")
        self.assertEqual(len(self.client.get(url).data["results"]), 4)
        self.assertEqual(self.client.get(url, {"page_size": 10}).data["count"], 4)

    def test_category_list_is_cached(self):
        """Second request returns cached data without extra DB query"""
        BlogPost.objects.create(title="P1", description="D", content="C", category="ai")
        url = reverse("category-list")
        response1 = self.client.get(url)
        self.assertEqual(response1.status_code, status.HTTP_200_OK)

        # Delete the post so DB would return different result
        BlogPost.objects.all().delete()
        response2 = self.client.get(url)
        # Should still return cached data with 1 category
        self.assertEqual(len(response2.data), 1)

    def test_cache_invalidated_on_blog_post_create(self):
        """Creating a blog post invalidates the category cache"""
        from django.core.cache import cache

        cache.set("blog_categories", [{"slug": "stale"}], timeout=3600)
        admin = User.objects.create_superuser(username="admin", password="adminpass12345")
        self.client.force_authenticate(user=admin)
        self.client.post(
            reverse("blog-list"),
            {"title": "New", "description": "D", "content": "C", "category": "ml"},
            format="json",
        )
        self.assertIsNone(cache.get("blog_categories"))

    def test_cache_invalidated_on_blog_post_update(self):
        """Updating a blog post invalidates the category cache"""
        from django.core.cache import cache

        post = BlogPost.objects.create(title="P", description="D", content="C", category="ai")
        cache.set("blog_categories", [{"slug": "stale"}], timeout=3600)
        admin = User.objects.create_superuser(username="admin", password="adminpass12345")
        self.client.force_authenticate(user=admin)
        self.client.patch(
            reverse("blog-detail", kwargs={"slug": post.slug}),
            {"category": "ml"},
            format="json",
        )
        self.assertIsNone(cache.get("blog_categories"))

    def test_cache_invalidated_on_blog_post_delete(self):
        """Deleting a blog post invalidates the category cache"""
        from django.core.cache import cache

        post = BlogPost.objects.create(title="P", description="D", content="C", category="ai")
        cache.set("blog_categories", [{"slug": "stale"}], timeout=3600)
        admin = User.objects.create_superuser(username="admin", password="adminpass12345")
        self.client.force_authenticate(user=admin)
        self.client.delete(reverse("blog-detail", kwargs={"slug": post.slug}))
        self.assertIsNone(cache.get("blog_categories"))

    def test_cache_invalidated_on_toggle_publish(self):
        """Toggling publish status invalidates the category cache"""
        from django.core.cache import cache

        post = BlogPost.objects.create(title="P", description="D", content="C", category="ai")
        cache.set("blog_categories", [{"slug": "stale"}], timeout=3600)
        admin = User.objects.create_superuser(username="admin", password="adminpass12345")
        self.client.force_authenticate(user=admin)
        self.client.post(reverse("blog-toggle-publish", kwargs={"slug": post.slug}))
        self.assertIsNone(cache.get("blog_categories"))


@override_settings(REST_FRAMEWORK={**NO_THROTTLE})
class BlogImageUploadTestCase(APITestCase):
    """Tests for BlogImageUploadView (lines 306-334)"""

    def setUp(self):
        self.admin = User.objects.create_superuser(username="admin", email="admin@test.com", password="adminpass12345")
        self.url = reverse("blog-image-upload")

    def test_upload_without_file_returns_400(self):
        """POST without image file returns 400"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_upload_invalid_extension_returns_400(self):
        """POST with invalid file extension returns 400"""
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_authenticate(user=self.admin)
        f = SimpleUploadedFile("malware.exe", b"data", content_type="application/octet-stream")
        response = self.client.post(self.url, {"image": f}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_upload_valid_image_returns_201(self):
        """POST with valid image returns 201 with URL"""
        import tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_authenticate(user=self.admin)
        from io import BytesIO

        from PIL import Image

        image_data = BytesIO()
        Image.new("RGB", (2, 2), "red").save(image_data, format="PNG")
        f = SimpleUploadedFile("photo.png", image_data.getvalue(), content_type="image/png")
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            response = self.client.post(self.url, {"image": f}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("url", response.data)
        self.assertIn("/media/blog/images/", response.data["url"])

    def test_upload_requires_admin(self):
        """Non-admin cannot upload images"""
        regular = User.objects.create_user(username="regular", password="pass12345")
        self.client.force_authenticate(user=regular)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class BlogPostSlugIntegrityErrorRetryTestCase(TestCase):
    """Cover models.py lines 69-77 — IntegrityError retry in BlogPost.save()"""

    def test_slug_retry_on_integrity_error(self):
        """BlogPost.save() retries slug generation on IntegrityError"""
        # Create a post so slug 'test-retry' is taken
        BlogPost.objects.create(title="test-retry", description="D", content="C", category="ai")

        # Create another post with same title — should auto-increment slug
        post2 = BlogPost.objects.create(title="test-retry", description="D2", content="C2", category="ai")
        self.assertNotEqual(post2.slug, "test-retry")
        self.assertTrue(post2.slug.startswith("test-retry"))

    def test_slug_retry_on_concurrent_integrity_error(self):
        """BlogPost.save() regenerates slug when IntegrityError is raised by DB"""
        from unittest.mock import patch

        from django.db import IntegrityError
        from django.db import models as django_models

        call_count = {"n": 0}
        original_model_save = django_models.Model.save

        def mock_model_save(self_inner, *args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise IntegrityError("UNIQUE constraint failed")
            return original_model_save(self_inner, *args, **kwargs)

        post = BlogPost(title="concurrent-test", description="D", content="C", category="ai")
        with patch.object(django_models.Model, "save", mock_model_save):
            post.save()

        self.assertIsNotNone(post.pk)
        self.assertIn("concurrent-test", post.slug)


class BlogPostSlugRetryEdgeCaseTestCase(TestCase):
    """Cover models.py lines 71, 76: IntegrityError retry with counter loop"""

    def test_slug_collision_generates_counter_suffix(self):
        """When slug collides, a -1, -2, etc. suffix is added"""
        post1 = BlogPost.objects.create(title="Same Title", description="D", content="C", category="ai")
        post2 = BlogPost.objects.create(title="Same Title", description="D", content="C", category="ai")
        self.assertNotEqual(post1.slug, post2.slug)
        self.assertTrue(post2.slug.endswith("-1") or post2.slug.endswith("-2") or len(post2.slug) > len(post1.slug))

    def test_three_same_slugs_increment_counter(self):
        """Three posts with same title get unique slugs"""
        posts = [BlogPost.objects.create(title="Repeat", description="D", content="C", category="ai") for _ in range(3)]
        slugs = [p.slug for p in posts]
        self.assertEqual(len(set(slugs)), 3)


class BlogPostSlugMaxRetriesTestCase(TestCase):
    """Cover models.py lines 71, 76: IntegrityError max retries and counter loop"""

    def test_integrity_error_retry_skips_existing_slugs(self):
        """IntegrityError retry loop increments counter past existing slugs (line 76).

        Simulates: super().save() raises IntegrityError on first attempt,
        and slug-1 already exists, so counter increments to 2 before succeeding.
        """
        from unittest.mock import patch

        # Pre-create post with slug "retry-slug-1" so the retry loop must skip it
        BlogPost.objects.create(title="Placeholder", slug="retry-slug-1", description="D", content="C", category="ai")

        post = BlogPost(title="Retry Slug", description="D", content="C", category="ai")

        original_save = models.Model.save
        call_count = {"n": 0}

        def save_with_first_failure(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise IntegrityError("slug conflict")
            return original_save(post, *args, **kwargs)

        with patch.object(BlogPost.__mro__[1], "save", side_effect=save_with_first_failure):
            post.save()

        # The retry loop should skip "retry-slug-1" (exists) and use "retry-slug-2"
        self.assertEqual(post.slug, "retry-slug-2")

    def test_max_retries_raises_integrity_error(self):
        """After max retries, IntegrityError is re-raised (line 71)"""
        from unittest.mock import patch

        post = BlogPost(title="Retry Test", description="D", content="C", category="ai")
        with (
            patch.object(BlogPost.__mro__[1], "save", side_effect=IntegrityError("slug conflict")),
            self.assertRaises(IntegrityError),
        ):
            post.save()
