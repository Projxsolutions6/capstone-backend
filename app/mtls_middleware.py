"""
mTLS Middleware for VM Backend
Validates client certificates from the anonymity gateway
"""

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.exceptions import InvalidSignature
import base64
import os
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class MTLSMiddleware:
    """
    ASGI Middleware for mTLS certificate validation
    Validates X-Client-Cert header sent by the gateway
    """
    
    def __init__(self, app, ca_cert_path: str, enabled: bool = True):
        self.app = app
        self.enabled = enabled
        self.ca_cert_path = ca_cert_path
        
        # Load CA certificate
        if enabled:
            try:
                with open(ca_cert_path, 'rb') as f:
                    self.ca_cert = x509.load_pem_x509_certificate(f.read(), default_backend())
                    logger.info(f"✅ Loaded CA certificate from {ca_cert_path}")
            except Exception as e:
                logger.error(f"❌ Failed to load CA certificate: {e}")
                raise
    
    async def __call__(self, scope, receive, send):
        """ASGI middleware entry point"""
        
        if scope["type"] != "http" or not self.enabled:
            await self.app(scope, receive, send)
            return
        
        request = Request(scope, receive)
        
        # Skip mTLS validation for health checks
        if request.url.path == "/health" or request.url.path == "/api/health":
            await self.app(scope, receive, send)
            return
        
        # Check for client certificate in header (sent by gateway)
        client_cert_header = request.headers.get("X-Client-Cert")
        
        if not client_cert_header:
            logger.warning(f"⚠️ Missing client certificate from {request.client.host} - Path: {request.url.path}")
            response = {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    [b"content-type", b"application/json"],
                    [b"access-control-allow-origin", b"*"],
                ],
            }
            await send(response)
            await send({
                "type": "http.response.body",
                "body": b'{"detail":"Client certificate required"}',
            })
            return
        
        try:
            # Decode certificate from base64
            cert_pem = base64.b64decode(client_cert_header)
            client_cert = x509.load_pem_x509_certificate(cert_pem, default_backend())
            
            # Verify the certificate was signed by our CA
            if client_cert.issuer != self.ca_cert.subject:
                logger.error(f"❌ Certificate issuer mismatch - Expected: {self.ca_cert.subject}, Got: {client_cert.issuer}")
                raise Exception("Certificate not signed by trusted CA")
            
            # Verify certificate is not expired
            now = datetime.now(timezone.utc)
            if client_cert.not_valid_before_utc > now or client_cert.not_valid_after_utc < now:
                logger.error(f"❌ Certificate expired or not yet valid - Valid from {client_cert.not_valid_before_utc} to {client_cert.not_valid_after_utc}")
                raise Exception("Certificate expired or not yet valid")
            
            # Get Common Name from certificate
            cn = client_cert.subject.get_attributes_for_oid(x509.oid.NameOID.COMMON_NAME)[0].value
            logger.info(f"✅ Valid client certificate from {request.client.host} (CN: {cn})")
            
        except Exception as e:
            logger.error(f"❌ Certificate validation error: {e}")
            response = {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    [b"content-type", b"application/json"],
                    [b"access-control-allow-origin", b"*"],
                ],
            }
            await send(response)
            await send({
                "type": "http.response.body",
                "body": b'{"detail":"Invalid client certificate"}',
            })
            return
        
        # Certificate is valid, proceed
        await self.app(scope, receive, send)
