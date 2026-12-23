"""🔑 The remember-me key: one login per device, kept in a cookie + localStorage, also accepted as ?k= on links."""
import hashlib
import hmac


def remember_key(pw: str) -> str:
    """Same key as before (so remembered devices stay logged in): derived from APP_PASSWORD."""
    return hashlib.sha256(f"dod-remember:{pw}".encode()).hexdigest()[:24]


def key_matches(given, tok: str) -> bool:
    """Constant-time check of a key from a link, cookie or localStorage (a plain == leaks how many characters match)."""
    if not isinstance(given, str) or not given or not tok:
        return False
    return hmac.compare_digest(given.encode(), tok.encode())
