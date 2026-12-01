import time
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from .constants import rate_limit_key
from .models import BlogPost


class PublicArticleHeadTests(TestCase):
    def test_publication_and_translation_lifecycle(self):
        post = BlogPost.objects.create(title="교육 & 연구", slug="강의", description="개요", category="education")
        path = f"/insights/{quote(post.slug)}"

        def read(route):
            return self.client.get("/api/article-head/", HTTP_X_ARTICLE_PATH=route)

        ko = read(path + "?share=yes")
        self.assertContains(ko, "교육 &amp; 연구")
        self.assertContains(ko, f"https://emelmujiro.com{path}")
        self.assertIn("no-store", ko["Cache-Control"])
        post.title_en, post.description_en, post.content_html_en = "Teaching", "Overview", "Body"
        post.mark_translation_current()
        post.save()
        self.assertContains(read("/en" + path), "Teaching | Insights | Emelmujiro")
        self.assertContains(read("/en" + path), f"https://emelmujiro.com/en{path}")
        post.description = "수정한 개요"
        post.save()
        stale = read("/en" + path)
        self.assertNotContains(stale, "Teaching")
        self.assertContains(stale, f"https://emelmujiro.com{path}")
        post.refresh_from_db()
        self.assertEqual(post.view_count, 0)
        self.client.force_login(get_user_model().objects.create_user("editor", is_staff=True))
        post.is_published = False
        post.save()
        self.assertEqual(read(path).content, b"")
        post.delete()
        self.assertEqual(read(path).content, b"")

    def test_empty_for_other_routes(self):
        for path in ["/login", "/insights/new", "/insights/edit/7", "/"]:
            with self.subTest(path=path):
                response = self.client.get("/api/article-head/", HTTP_X_ARTICLE_PATH=path)
                self.assertEqual(response.content, b"")

    def test_fragment_quota_preserves_last_api_request(self):
        ip = "192.0.2.18"
        opts = {"REMOTE_ADDR": ip}
        for article_head in [False, True]:
            cache.set(rate_limit_key(ip, article_head=article_head), (time.time(), 99), 3600)
        self.assertEqual(self.client.get("/api/article-head/", **opts).status_code, 200)
        self.assertEqual(self.client.get("/api/article-head/", **opts).status_code, 429)
        self.assertEqual(self.client.get("/api/categories/", **opts).status_code, 200)
