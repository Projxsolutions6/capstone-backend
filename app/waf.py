# app/waf.py

import re
import logging
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import ClientDisconnect

logger = logging.getLogger(__name__)

class WAFMiddleware(BaseHTTPMiddleware):
    """
    Web Application Firewall middleware
    Protects against common web attacks
    """
    
    # Malicious patterns to detect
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
    
    async def dispatch(self, request: Request, call_next):
        # Skip WAF for health checks and root
        if request.url.path in ["/health", "/"]:
            return await call_next(request)
        
        # Check URL path
        if self._contains_malicious_pattern(request.url.path):
            logger.warning(f"WAF blocked malicious URL: {request.url.path}")
            raise HTTPException(403, "Malicious request detected")
        
        # Check query parameters
        query_string = str(request.url.query)
        if query_string and self._contains_malicious_pattern(query_string):
            logger.warning(f"WAF blocked malicious query: {query_string}")
            raise HTTPException(403, "Malicious request detected")
        
        # ═══════════════════════════════════════════════════════
        # FIXED: Proper body handling for POST/PUT/PATCH
        # ═══════════════════════════════════════════════════════
        if request.method in ["POST", "PUT", "PATCH"]:
            # Store original receive function
            receive_ = await request._receive()
            
            # Check if body exists
            if receive_["type"] == "http.request":
                body = receive_.get("body", b"")
                
                # Only check if body is not empty
                if body:
                    try:
                        body_str = body.decode('utf-8', errors='ignore')
                        
                        if self._contains_malicious_pattern(body_str):
                            logger.warning(f"WAF blocked malicious body")
                            raise HTTPException(403, "Malicious request detected")
                    except Exception as e:
                        logger.error(f"WAF body check error: {e}")
                
                # Create new receive that returns the same body
                async def receive():
                    return receive_
                
                # Replace request's receive with our version
                request._receive = receive
        
        response = await call_next(request)
        return response
    
    def _contains_malicious_pattern(self, text: str) -> bool:
        """Check if text contains malicious patterns"""
        if not text:
            return False
            
        for pattern, attack_type in self.MALICIOUS_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                logger.warning(f"WAF detected {attack_type}: {pattern}")
                return True
        return False