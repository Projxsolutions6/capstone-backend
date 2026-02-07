┌─────────────────────────────────────────────────────────────┐
│                         INTERNET                            │
│              (Attackers, Bots, Users)                       │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                  🛡️ LAYER 1: CLOUDFLARE                     │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ • WAF (Web Application Firewall)                      │  │
│  │ • DDoS Protection                                     │  │
│  │ • Bot Detection                                       │  │
│  │ • Rate Limiting (global)                              │  │
│  │ • SSL/TLS Termination                                 │  │
│  │ • IP Reputation Filtering                             │  │
│  │ • Geo-blocking                                        │  │
│  │                                                       │  │
│  │ BLOCKS: 90% of automated attacks here                │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│              🔒 CLOUDFLARE TUNNEL (Encrypted)               │
│  • Backend NOT directly exposed to internet                │
│  • No public IP address exposed                            │
│  • Only Cloudflare can reach backend                       │
└─────────────────────────────────────────────────────────────┘
                            │
                    ┌───────┴───────┐
                    ▼               ▼
        ┌───────────────┐   ┌──────────────┐
        │ Public Mode   │   │ Anonymous    │
        │               │   │ Mode         │
        └───────────────┘   └──────────────┘
                │                   │
                │                   ▼
                │       ┌─────────────────────────────────┐
                │       │ 🛡️ LAYER 2: ANONYMITY GATEWAY  │
                │       │      (Render - Privacy Layer)   │
                │       │ ┌─────────────────────────────┐ │
                │       │ │ • Metadata Stripping        │ │
                │       │ │ • IP Address Removal        │ │
                │       │ │ • User-Agent Removal        │ │
                │       │ │ • Tracking Prevention       │ │
                │       │ │ • Session Anonymization     │ │
                │       │ │ • Privacy Envelope          │ │
                │       │ └─────────────────────────────┘ │
                │       └─────────────────────────────────┘
                │                   │
                │                   │ (mTLS Certificate)
                │                   ▼
                │       ┌─────────────────────────────────┐
                │       │   gateway.veilapp.site:8001     │
                │       │   (mTLS Required)               │
                │       └─────────────────────────────────┘
                │                   │
                └───────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│           🛡️ LAYER 3: BACKEND SECURITY (Oracle VM)          │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ Port 8000: Public API (api.veilapp.site)             │  │
│  │ ├─ SecureLoggingMiddleware (no PII/tokens logged)    │  │
│  │ ├─ WAF Middleware (SQL/XSS/NoSQL/Path Traversal)     │  │
│  │ ├─ RequestSizeLimiter (10MB limit)                   │  │
│  │ ├─ Rate Limiting (per-endpoint)                      │  │
│  │ ├─ JWT Authentication                                │  │
│  │ ├─ Token Blacklist                                   │  │
│  │ └─ WebSocket Rate Limiting (60 msg/min)              │  │
│  │                                                       │  │
│  │ Port 8001: Gateway API (gateway.veilapp.site)        │  │
│  │ ├─ mTLS Middleware (Certificate Required)            │  │
│  │ ├─ All Layer 3 protections above                     │  │
│  │ └─ ONLY accessible via Anonymity Gateway             │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                 🗄️ LAYER 4: DATABASE                        │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ MongoDB Atlas                                         │  │
│  │ ├─ IP Whitelist (only Oracle VM IP)                  │  │
│  │ ├─ Authentication Required                            │  │
│  │ ├─ TLS Encryption                                     │  │
│  │ └─ Network Isolation                                  │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘