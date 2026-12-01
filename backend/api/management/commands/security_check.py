import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import DatabaseError
from django.utils import timezone

from api.constants import block_count_key, rate_limit_key, temp_block_key

logger = logging.getLogger("security")


class Command(BaseCommand):
    help = "Security status check and management command"

    def add_arguments(self, parser):
        parser.add_argument(
            "--action",
            type=str,
            choices=["check", "unblock", "stats"],
            default="check",
            help="Action to perform",
        )
        parser.add_argument("--ip", type=str, help="IP address (required for unblock action)")

    def handle(self, *args, **options):
        action = options["action"]

        if action == "check":
            self.security_check()
        elif action == "unblock":
            self.unblock_ip(options.get("ip"))
        elif action == "stats":
            self.show_stats()

    def security_check(self):
        """Check security status"""
        self.stdout.write(self.style.SUCCESS("=== 보안 상태 확인 ==="))

        # 1. Check Django settings
        issues = []

        if settings.DEBUG:
            issues.append("⚠️  DEBUG 모드가 활성화되어 있습니다.")

        if not settings.SECRET_KEY or len(settings.SECRET_KEY) < 50:
            issues.append("⚠️  SECRET_KEY가 너무 짧거나 설정되지 않았습니다.")

        if not settings.ALLOWED_HOSTS or "localhost" in str(settings.ALLOWED_HOSTS):
            issues.append("⚠️  ALLOWED_HOSTS가 프로덕션용으로 설정되지 않았습니다.")

        if hasattr(settings, "CORS_ALLOW_ALL_ORIGINS") and settings.CORS_ALLOW_ALL_ORIGINS:
            issues.append("⚠️  CORS_ALLOW_ALL_ORIGINS이 True로 설정되어 있습니다.")

        # 2. Check security headers
        security_headers = [
            "SECURE_CONTENT_TYPE_NOSNIFF",
            "X_FRAME_OPTIONS",
        ]

        for header in security_headers:
            if not getattr(settings, header, None):
                issues.append(f"⚠️  {header} 설정이 누락되었습니다.")

        # 3. Check environment variables
        env_vars = ["EMAIL_HOST_USER", "RECAPTCHA_PUBLIC_KEY"]
        for var in env_vars:
            if not getattr(settings, var, None):
                issues.append(f"⚠️  {var} 환경변수가 설정되지 않았습니다.")

        # Output results
        if issues:
            self.stdout.write(self.style.WARNING(f"발견된 보안 이슈: {len(issues)}개"))
            for issue in issues:
                self.stdout.write(f"  {issue}")
        else:
            self.stdout.write(self.style.SUCCESS("✅ 주요 보안 설정이 올바르게 구성되었습니다."))

    def unblock_ip(self, ip_address):
        """Unblock an IP address"""
        if not ip_address:
            self.stdout.write(self.style.ERROR("IP 주소를 제공해주세요. --ip 옵션을 사용하세요."))
            return

        self.stdout.write(self.style.SUCCESS(f"=== IP 차단 해제: {ip_address} ==="))

        # Remove temporary block
        temp_key = temp_block_key(ip_address)
        if cache.get(temp_key):
            cache.delete(temp_key)
            self.stdout.write("✅ 임시 차단이 해제되었습니다.")
        else:
            self.stdout.write("ℹ️  임시 차단 상태가 아닙니다.")

        # Reset rate limiting
        cache.delete(rate_limit_key(ip_address))
        cache.delete(rate_limit_key(ip_address, article_head=True))

        # Reset block count
        cache.delete(block_count_key(ip_address))

        self.stdout.write(f"✅ {ip_address}의 모든 제한이 해제되었습니다.")
        logger.info(f"IP unblocked by admin: {ip_address}")

    def show_stats(self):
        """Display security statistics"""
        self.stdout.write(self.style.SUCCESS("=== 보안 통계 ==="))

        from api.models import ContactAttempt, SiteVisit

        now = timezone.now()
        today = now.date()
        try:
            today_contacts = ContactAttempt.objects.filter(last_attempt__date=today).count()
            today_visits = SiteVisit.objects.filter(visit_time__date=today).count()
            week_contacts = ContactAttempt.objects.filter(last_attempt__gte=now - timedelta(days=7)).count()
        except DatabaseError as exc:
            self.stdout.write(self.style.ERROR(f"통계 조회 중 오류 발생: {exc!s}"))
            return

        # FileBasedCache hashes keys, so blocked IPs cannot be counted here.
        self.stdout.write(f"📊 오늘 문의 시도: {today_contacts}건")
        self.stdout.write(f"📊 오늘 사이트 방문: {today_visits}건")
        self.stdout.write(f"📊 주간 문의 시도: {week_contacts}건")
