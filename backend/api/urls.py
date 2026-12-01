from django.conf import settings
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenVerifyView,
)

from .admin_views import (
    admin_analytics_pages,
    admin_analytics_visits,
    admin_content,
    admin_message_detail,
    admin_messages,
    admin_stats,
    admin_user_detail,
    admin_users,
)
from .auth import (
    change_password,
    csrf_token,
    get_user,
    login,
    logout,
    token_refresh,
    update_user,
)
from .swagger import schema_view
from .views import (
    BlogCommentViewSet,
    BlogImageUploadView,
    BlogPostViewSet,
    CategoryListView,
    ContactView,
    NewsletterView,
    NotificationViewSet,
    health_check,
    article_head,
    send_test_email,
)

router = DefaultRouter()
router.register(r"blog-posts", BlogPostViewSet, basename="blog")
router.register(r"notifications", NotificationViewSet, basename="notification")

# Nested router for blog comments: /api/blog-posts/{post_pk}/comments/
comment_list = BlogCommentViewSet.as_view({"get": "list", "post": "create"})
comment_detail = BlogCommentViewSet.as_view({"get": "retrieve", "delete": "destroy"})
comment_like = BlogCommentViewSet.as_view({"post": "like"})

urlpatterns = [
    # Blog image upload (must be before router.urls to avoid conflict with blog-posts/{id}/)
    path("blog-posts/upload-image/", BlogImageUploadView.as_view(), name="blog-image-upload"),
    # Blog comments (nested under blog-posts)
    path("blog-posts/<int:post_pk>/comments/", comment_list, name="blog-comment-list"),
    path("blog-posts/<int:post_pk>/comments/<int:pk>/", comment_detail, name="blog-comment-detail"),
    path("blog-posts/<int:post_pk>/comments/<int:pk>/like/", comment_like, name="blog-comment-like"),
    # API endpoints
    path("", include(router.urls)),
    # Contact and Newsletter
    path("contact/", ContactView.as_view(), name="contact-create"),
    path("newsletter/", NewsletterView.as_view(), name="newsletter-subscribe"),
    # Categories
    path("categories/", CategoryListView.as_view(), name="category-list"),
    # Health check
    path("article-head/", article_head, name="article-head"),
    path("health/", health_check, name="health-check"),
    # Admin endpoints
    path("admin/stats/", admin_stats, name="admin-stats"),
    path("admin/content/", admin_content, name="admin-content"),
    path("admin/messages/", admin_messages, name="admin-messages"),
    path("admin/messages/<uuid:pk>/", admin_message_detail, name="admin-message-detail"),
    path("admin/users/", admin_users, name="admin-users"),
    path("admin/users/<int:pk>/", admin_user_detail, name="admin-user-detail"),
    path("admin/analytics/visits/", admin_analytics_visits, name="admin-analytics-visits"),
    path("admin/analytics/pages/", admin_analytics_pages, name="admin-analytics-pages"),
    # Authentication endpoints
    path("auth/csrf/", csrf_token, name="csrf-token"),
    path("auth/login/", login, name="login"),
    path("auth/logout/", logout, name="logout"),
    path("auth/user/", get_user, name="get_user"),
    path("auth/user/update/", update_user, name="update_user"),
    path("auth/change-password/", change_password, name="change_password"),
    # JWT token endpoints
    path("auth/token/refresh/", token_refresh, name="token_refresh"),
    path("auth/token/verify/", TokenVerifyView.as_view(), name="token_verify"),
]

if settings.DEBUG:
    urlpatterns += [
        # API Documentation (development only)
        path("docs/", schema_view.with_ui("swagger", cache_timeout=0), name="schema-swagger-ui"),
        path("redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="schema-redoc"),
        path("schema/", schema_view.without_ui(cache_timeout=0), name="schema-json"),
        path("send-test-email/", send_test_email, name="send-test-email"),
    ]
