# Time constants (seconds)
ONE_HOUR = 3600
ONE_DAY = 86400

# Cache keys
CACHE_BLOG_CATEGORIES = "blog_categories"
CACHE_ADMIN_STATS = "admin_stats"


# Per-IP cache keys shared by RequestSecurityMiddleware (writer) and the
# security_check command (unblock deletes them by name). The strings are
# load-bearing: changing one orphans every entry already in the cache.
def temp_block_key(ip_address: str) -> str:
    return f"temp_blocked_{ip_address}"


def rate_limit_key(ip_address: str, *, article_head: bool = False) -> str:
    prefix = "article_head_limit" if article_head else "rate_limit"
    return f"{prefix}_{ip_address}"


def block_count_key(ip_address: str) -> str:
    return f"block_count_{ip_address}"


SPAM_THRESHOLD = 2

# 누적 실패 문의 시도가 이 값에 도달하면 스팸으로 차단 (bot은 검증을 반복 실패함)
MAX_FAILED_CONTACT_ATTEMPTS = 5

SPAM_KEYWORDS = [
    # English spam terms
    "betting",
    "bitcoin",
    "casino",
    "click here",
    "crypto",
    "earn money",
    "forex",
    "free money",
    "gambling",
    "lottery",
    "make money online",
    "payday loan",
    "viagra",
    "work from home",
    # Korean spam terms
    "광고",
    "대출",
    "도박",
    "마케팅",
    "불법",
    "성인",
    "수익",
    "카지노",
    "투자",
    "홍보",
]


def is_spam(text: str) -> bool:
    """Check if text contains too many spam keywords."""
    text_lower = text.lower()
    return sum(1 for kw in SPAM_KEYWORDS if kw in text_lower) >= SPAM_THRESHOLD
