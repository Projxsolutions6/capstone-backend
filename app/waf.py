# app/waf.py

import re
import logging
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


class WAFMiddleware:
    """
    Web Application Firewall middleware.
    Protects against common web attacks.
    Pure ASGI middleware — no BaseHTTPMiddleware.
    """

    MALICIOUS_PATTERNS = [
        # SQL Injection
        (r"(\bUNION\b.*\bSELECT\b)", "SQL Injection"),
        (r";\s*DROP\s+TABLE", "SQL DROP"),
        (r";\s*DELETE\s+FROM", "SQL DELETE"),
        (r"'\s*OR\s*'1'\s*=\s*'1", "SQL Injection"),
        (r"--\s*$", "SQL Comment"),

        # XSS (Cross-Site Scripting)
        (r"<script[^>]*>.*?</script>", "XSS Script"),
        (r"javascript:", "XSS JavaScript"),
        (r"on\w+\s*=", "XSS Event Handler"),

        # Path Traversal
        (r"\.\./", "Path Traversal"),
        (r"\.\.\%2F", "Path Traversal (encoded)"),
        (r"\.\.\%5C", "Path Traversal (backslash)"),

        # Command Injection
        (r";\s*cat\s+", "Command Injection"),
        (r";\s*ls\s+", "Command Injection"),
        (r"\|\s*bash", "Command Injection"),
        (r"\|\s*sh\s", "Command Injection"),

        # NoSQL Injection
        (r"\$where", "NoSQL Injection"),
        (r"\$ne", "NoSQL Injection"),
        (r"\$gt", "NoSQL Injection"),
        (r"\$regex", "NoSQL Injection"),
    ]

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        # Skip WAF for health checks and root
        if path in ["/health", "/"]:
            await self.app(scope, receive, send)
            return

        # Check URL path
        if self._contains_malicious_pattern(path):
            logger.warning(f"WAF blocked malicious URL: {path}")
            response = JSONResponse({"detail": "Malicious request detected"}, status_code=403)
            await response(scope, receive, send)
            return

        # Check query parameters
        query_string = scope.get("query_string", b"").decode("utf-8", errors="ignore")
        if query_string and self._contains_malicious_pattern(query_string):
            logger.warning(f"WAF blocked malicious query: {query_string}")
            response = JSONResponse({"detail": "Malicious request detected"}, status_code=403)
            await response(scope, receive, send)
            return

        method = scope.get("method", "")
        if method in ["POST", "PUT", "PATCH"]:
            # Read the full body, check it, then replay it downstream
            body_chunks = []
            more_body = True
            while more_body:
                message = await receive()
                body_chunks.append(message.get("body", b""))
                more_body = message.get("more_body", False)
            body = b"".join(body_chunks)

            if body:
                try:
                    body_str = body.decode("utf-8", errors="ignore")
                    if self._contains_malicious_pattern(body_str):
                        logger.warning("WAF blocked malicious body")
                        response = JSONResponse(
                            {"detail": "Malicious request detected"}, status_code=403
                        )
                        await response(scope, receive, send)
                        return
                except Exception as e:
                    logger.error(f"WAF body check error: {e}")

            # Replay the consumed body so downstream handlers can read it
            async def receive_with_body():
                return {"type": "http.request", "body": body, "more_body": False}

            await self.app(scope, receive_with_body, send)
        else:
            await self.app(scope, receive, send)

    def _contains_malicious_pattern(self, text: str) -> bool:
        if not text:
            return False
        for pattern, attack_type in self.MALICIOUS_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                logger.warning(f"WAF detected {attack_type}: {pattern}")
                return True
        return False
