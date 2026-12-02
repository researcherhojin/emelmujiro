import re
from typing import ClassVar

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from rest_framework import serializers

from .constants import is_spam
from .models import BlogComment, BlogPost, Contact, NewsletterSubscription, Notification, NotificationPreference


def get_user_role(user):
    """Determine user role from Django auth flags."""
    if user.is_superuser:
        return "admin"
    if user.is_staff:
        return "staff"
    return "user"


class UserSerializer(serializers.ModelSerializer):
    """User serializer for authentication"""

    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields: ClassVar[list[str]] = ["id", "username", "email", "first_name", "last_name", "role"]
        read_only_fields: ClassVar[list[str]] = ["id"]

    def get_role(self, obj):
        return get_user_role(obj)


class StrictCharField(serializers.CharField):
    """Reject JSON numbers instead of coercing authentication input to text."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class LoginSerializer(serializers.Serializer):
    username = StrictCharField(max_length=254, trim_whitespace=False)
    password = StrictCharField(max_length=4096, trim_whitespace=False, write_only=True)


class PasswordChangeSerializer(serializers.Serializer):
    old_password = StrictCharField(max_length=4096, trim_whitespace=False, write_only=True)
    new_password = StrictCharField(max_length=4096, trim_whitespace=False, write_only=True)


class RefreshInputSerializer(serializers.Serializer):
    refresh = StrictCharField(max_length=4096, required=False, allow_blank=True, trim_whitespace=False)


class ProfileUpdateSerializer(serializers.ModelSerializer):
    first_name = StrictCharField(max_length=150, required=False, allow_blank=True)
    last_name = StrictCharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(max_length=254, required=False)

    class Meta:
        model = User
        fields: ClassVar[list[str]] = ["first_name", "last_name", "email"]

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("Email already in use")
        return value


class AdminUserSerializer(serializers.ModelSerializer):
    """User serializer for admin user management"""

    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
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
        ]
        read_only_fields: ClassVar[list[str]] = ["id", "username", "email", "date_joined", "last_login"]

    def get_role(self, obj):
        return get_user_role(obj)


class BlogPostSerializer(serializers.ModelSerializer):
    """Read serializer — snake_case fields only, matching frontend BlogPost type."""

    category_display = serializers.SerializerMethodField()
    formatted_date = serializers.SerializerMethodField()
    relative_date = serializers.SerializerMethodField()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if not data["is_translated"] and not (request and request.user.is_staff):
            data.update(title_en="", description_en="", content_html_en="", tags_en=[])
        return data

    class Meta:
        model = BlogPost
        fields: ClassVar[list[str]] = [
            "id",
            "title",
            "slug",
            "content",
            "description",
            "author",
            "category",
            "category_display",
            "tags",
            "image_url",
            "date",
            "formatted_date",
            "relative_date",
            "created_at",
            "updated_at",
            "is_published",
            "view_count",
            "likes",
            "is_featured",
            "content_html",
            "title_en",
            "description_en",
            "content_html_en",
            "tags_en",
            "is_translated",
            "translation_outdated",
        ]

    def get_category_display(self, obj):
        return obj.get_category_display()

    def get_formatted_date(self, obj):
        return obj.date.strftime("%Y년 %m월 %d일")

    def get_relative_date(self, obj):
        """Relative time display"""
        from django.utils import timezone

        now = timezone.now()
        diff = now - obj.date

        if diff.days > 365:
            years = diff.days // 365
            return f"{years}년 전"
        elif diff.days > 30:
            months = diff.days // 30
            return f"{months}개월 전"
        elif diff.days > 0:
            return f"{diff.days}일 전"
        elif diff.seconds > 3600:
            hours = diff.seconds // 3600
            return f"{hours}시간 전"
        elif diff.seconds > 60:
            minutes = diff.seconds // 60
            return f"{minutes}분 전"
        else:
            return "방금 전"


class BlogPostWriteSerializer(serializers.ModelSerializer):
    """Serializer for creating and updating blog posts (admin only).

    Writing any English field stamps translation_source_hash with the Korean
    text saved in the same request, so the English version counts as current.
    A request that touches only Korean fields leaves the stamp alone, which is
    what withdraws a translation the edit made stale.
    """

    EN_FIELDS: ClassVar[set[str]] = {"title_en", "description_en", "content_html_en", "tags_en"}

    def create(self, validated_data):
        instance = super().create(validated_data)
        self._stamp_translation(instance, validated_data)
        return instance

    def update(self, instance, validated_data):
        instance = super().update(instance, validated_data)
        self._stamp_translation(instance, validated_data)
        return instance

    def _stamp_translation(self, instance, validated_data):
        if self.EN_FIELDS & validated_data.keys():
            instance.mark_translation_current()
            instance.save(update_fields=["translation_source_hash"])

    class Meta:
        model = BlogPost
        fields: ClassVar[list[str]] = [
            "id",
            "title",
            "description",
            "content",
            "content_html",
            "category",
            "tags",
            "image_url",
            "is_published",
            "is_featured",
            "date",
            "title_en",
            "description_en",
            "content_html_en",
            "tags_en",
        ]
        read_only_fields: ClassVar[list[str]] = ["id"]
        extra_kwargs: ClassVar[dict[str, dict[str, object]]] = {
            "date": {"required": False},
            "description": {"required": True},
            "content": {"required": False, "default": ""},
            "content_html": {"required": False, "default": ""},
            "is_published": {"required": False, "default": True},
            "is_featured": {"required": False, "default": False},
        }

    def validate_category(self, value):
        valid_categories = [c[0] for c in BlogPost.CATEGORY_CHOICES]
        if value and value not in valid_categories:
            raise serializers.ValidationError(f"유효하지 않은 카테고리입니다. 허용: {', '.join(valid_categories)}")
        return value


class BlogCommentSerializer(serializers.ModelSerializer):
    """Serializer for blog comments with nested replies."""

    replies = serializers.SerializerMethodField()

    class Meta:
        model = BlogComment
        fields: ClassVar[list[str]] = [
            "id",
            "post",
            "parent",
            "author_name",
            "content",
            "likes",
            "created_at",
            "updated_at",
            "replies",
        ]
        read_only_fields: ClassVar[list[str]] = ["id", "likes", "created_at", "updated_at"]
        extra_kwargs: ClassVar[dict[str, dict[str, object]]] = {
            "post": {"required": True},
            "parent": {"required": False},
        }

    def get_replies(self, obj):
        # Only include replies for top-level comments (avoid infinite recursion)
        if obj.parent is not None:
            return []
        replies = [reply for reply in obj.replies.all() if reply.post_id == obj.post_id]
        return BlogCommentSerializer(replies, many=True).data

    def validate_author_name(self, value):
        if len(value.strip()) < 2:
            raise serializers.ValidationError("이름은 최소 2자 이상이어야 합니다.")
        return value.strip()

    def validate_content(self, value):
        if len(value.strip()) < 1:
            raise serializers.ValidationError("댓글 내용을 입력해주세요.")
        if len(value) > 1000:
            raise serializers.ValidationError("댓글은 1000자를 초과할 수 없습니다.")
        return value.strip()


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    """Notification preference serializer"""

    class Meta:
        model = NotificationPreference
        fields: ClassVar[list[str]] = [
            "system_enabled",
            "blog_enabled",
            "contact_enabled",
            "admin_enabled",
            "email_enabled",
        ]


class NotificationSerializer(serializers.ModelSerializer):
    """Notification serializer"""

    class Meta:
        model = Notification
        fields: ClassVar[list[str]] = [
            "id",
            "title",
            "message",
            "level",
            "notification_type",
            "url",
            "is_read",
            "read_at",
            "created_at",
        ]
        read_only_fields: ClassVar[list[str]] = [
            "id",
            "title",
            "message",
            "level",
            "notification_type",
            "url",
            "created_at",
        ]


class AdminContactUpdateSerializer(serializers.Serializer):
    is_processed = serializers.BooleanField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)


class ContactSerializer(serializers.ModelSerializer):
    recaptcha_token = serializers.CharField(write_only=True, required=False)

    def create(self, validated_data):
        validated_data.pop("recaptcha_token", None)
        return super().create(validated_data)

    class Meta:
        model = Contact
        fields: ClassVar[list[str]] = [
            "name",
            "email",
            "company",
            "phone",
            "inquiry_type",
            "subject",
            "message",
            "recaptcha_token",
        ]
        extra_kwargs: ClassVar[dict[str, dict[str, object]]] = {
            "ip_address": {"read_only": True},
            "user_agent": {"read_only": True},
        }

    def validate_name(self, value):
        """Validate name"""
        if len(value.strip()) < 2:
            raise serializers.ValidationError("이름은 최소 2자 이상이어야 합니다.")

        # Restrict special characters
        if not re.match(r"^[a-zA-Z가-힣\s]+$", value.strip()):
            raise serializers.ValidationError("이름에는 한글, 영문, 공백만 사용할 수 있습니다.")

        return value.strip()

    def validate_email(self, value):
        """Validate email address"""
        try:
            validate_email(value)
        except ValidationError:
            raise serializers.ValidationError("올바른 이메일 주소를 입력해주세요.")

        # Domain validation
        domain = value.split("@")[1].lower()
        blocked_domains = ["tempmail.org", "10minutemail.com", "guerrillamail.com"]
        if domain in blocked_domains:
            raise serializers.ValidationError("임시 이메일 주소는 사용할 수 없습니다.")

        return value.lower()

    def validate_phone(self, value):
        """Validate phone number"""
        if not value:
            return value

        # Remove whitespace
        clean_phone = re.sub(r"\s+", "", value)

        # Korean phone number pattern validation
        korean_phone_pattern = r"^(01[016789]|02|0[3-9][0-9]?)[-]?[0-9]{3,4}[-]?[0-9]{4}$"
        if not re.match(korean_phone_pattern, clean_phone):
            raise serializers.ValidationError("올바른 전화번호 형식이 아닙니다. (예: 010-1234-5678)")

        return clean_phone

    def validate_subject(self, value):
        """Validate subject"""
        if len(value.strip()) < 5:
            raise serializers.ValidationError("제목은 최소 5자 이상이어야 합니다.")

        if len(value) > 200:
            raise serializers.ValidationError("제목은 200자를 초과할 수 없습니다.")

        return value.strip()

    def validate_message(self, value):
        """Validate message content"""
        if len(value.strip()) < 10:
            raise serializers.ValidationError("문의 내용은 최소 10자 이상이어야 합니다.")

        if len(value) > 2000:
            raise serializers.ValidationError("문의 내용은 2000자를 초과할 수 없습니다.")

        # Spam keyword check (shared with BlogCommentViewSet)
        if is_spam(value):
            raise serializers.ValidationError("스팸으로 의심되는 내용이 포함되어 있습니다.")

        return value.strip()

    def validate_company(self, value):
        """Validate company name"""
        if value and len(value.strip()) > 100:
            raise serializers.ValidationError("회사명은 100자를 초과할 수 없습니다.")

        return value.strip() if value else value


class NewsletterSubscriptionSerializer(serializers.ModelSerializer):
    # Override email to remove auto-generated UniqueValidator.
    # The view handles duplicate/resubscription logic itself.
    email = serializers.EmailField()

    class Meta:
        model = NewsletterSubscription
        fields: ClassVar[list[str]] = ["email", "name"]

    def validate_email(self, value):
        """Validate email address"""
        try:
            validate_email(value)
        except ValidationError:
            raise serializers.ValidationError("올바른 이메일 주소를 입력해주세요.")

        return value.lower()

    def validate_name(self, value):
        """Validate name (optional field)"""
        if value and len(value.strip()) < 2:
            raise serializers.ValidationError("이름은 최소 2자 이상이어야 합니다.")

        if value and not re.match(r"^[a-zA-Z가-힣\s]+$", value.strip()):
            raise serializers.ValidationError("이름에는 한글, 영문, 공백만 사용할 수 있습니다.")

        return value.strip() if value else value
