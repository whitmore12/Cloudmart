# CloudMart Technical Architecture

> **CloudMart** — A cloud-based campus marketplace for Hampton University students  
> **Deployed:** https://cloudmart-five.vercel.app/  
> **Stack:** Flask (Python) + Vanilla HTML/CSS/JS + PostgreSQL (AWS RDS) + AWS S3

---

## Table of Contents
1. [System Overview](#system-overview)
2. [Architecture Diagram](#architecture-diagram)
3. [Frontend (Client-Side)](#frontend-client-side)
4. [Backend (Flask Application)](#backend-flask-application)
5. [Database Schema](#database-schema)
6. [Infrastructure & Deployment](#infrastructure--deployment)
7. [Key Data Flows](#key-data-flows)
8. [Technology Stack Summary](#technology-stack-summary)
9. [Security Considerations](#security-considerations)
10. [Scaling Notes](#scaling-notes)

---

## System Overview

CloudMart is a **monolithic Flask application** serving a **vanilla JavaScript frontend**. It uses **AWS RDS PostgreSQL** for persistent storage, **AWS S3** for image uploads (via presigned URLs), and **SSH tunneling** for secure local database access. The purchase flow uses a **PIN-based confirmation system** instead of real-time payment processing, with funds held in a virtual "Pirate Dollars" wallet.

**Core Features:**
- User authentication (Hampton `@my.hamptonu.edu` emails only)
- Marketplace with search, filter, sort
- Create listings with image upload to S3
- Wishlist, shopping cart, wallet (Pirate Dollars)
- PIN-based purchase flow (buyer initiates → seller confirms)
- In-app messaging per listing
- Return requests with seller approval
- Admin dashboard with audit logs

---

## Architecture Diagram

```mermaid
graph TB
    %% Client Layer
    subgraph Client["🌐 Client Layer (Browser)"]
        F1[Signin.html<br/>Auth Page]
        F2[index.html<br/>Marketplace]
        F3[create.html<br/>Sell Item]
        F4[wishlist.html<br/>Saved Items]
        F5[cart.html<br/>Shopping Cart]
        F6[wallet.html<br/>Pirate Dollars]
        F7[profile.html<br/>User Profile]
        F8[admin.html<br/>Admin Dashboard]
        F9[messaging.js<br/>Chat Module]
    end

    %% Frontend Assets
    subgraph Assets["📁 Static Assets"]
        CSS[styles.css<br/>messaging.css]
        IMG[/Resources/*.svg, .png]
    end

    %% API Gateway / Load Balancer
    LB[(AWS ALB / Vercel Edge)]

    %% Application Layer
    subgraph App["🐍 Flask Application (application.py)"]
        direction TB
        
        subgraph Auth["🔐 Auth Module"]
            A1[POST /api/auth/register]
            A2[POST /api/auth/login]
            A3[POST /api/auth/forgot-password]
            A4[POST /api/auth/reset-password]
            A5[POST /api/auth/forgot-username]
            A6[POST /api/auth/create-admin]
            A7[GET /api/auth/admin-setup-status]
        end

        subgraph Listings["📦 Listings Module"]
            L1[GET /api/listings]
            L2[POST /api/listings]
            L3[GET /api/listings/:id]
            L4[PUT /api/listings/:id]
            L5[DELETE /api/listings/:id]
            L6[POST /initiate-purchase]
            L7[POST /confirm-purchase]
            L8[GET /get-pin]
            L9[POST /admin-bypass-pin]
            L10[POST /cleanup-expired-pins]
            L11[GET /by-seller/:username]
            L12[GET /bought/:buyer_email]
            L13[GET /pending]
            L14[GET /pending/:buyer_email]
        end

        subgraph Uploads["☁️ Uploads Module (S3)"]
            U1[POST /api/uploads/presign]
            U2[POST /api/uploads/profile-presign]
            U3[POST /api/uploads/profile]
            U4[POST /api/uploads/listing]
            U5[POST /api/uploads/message]
            U6[GET /api/profile-images/:key]
            U7[GET /api/listing-images/:key]
            U8[GET /api/message-images/:key]
        end

        subgraph Wishlist["❤️ Wishlist Module"]
            W1[GET /api/wishlist]
            W2[POST /api/wishlist]
            W3[DELETE /api/wishlist/:id]
        end

        subgraph Wallet["💰 Wallet Module"]
            WA1[GET /api/wallet/balance]
            WA2[GET /api/wallet/history]
            WA3[POST /api/wallet/adjust]
            WA4[POST /api/wallet/transfer]
        end

        subgraph Messages["💬 Messages Module"]
            M1[POST /api/messages]
            M2[GET /api/messages/chats]
            M3[GET /api/messages/chat]
            M4[PUT /api/messages/read]
        end

        subgraph Returns["🔄 Returns Module"]
            R1[POST /api/returns/request]
            R2[GET /api/returns/seller/:id]
            R3[GET /api/returns/buyer/:email]
            R4[PUT /api/returns/:id/review]
        end

        subgraph Admin["👑 Admin Module"]
            AD1[GET /api/admin/dashboard]
        end

        subgraph Health["🏥 Health"]
            H1[GET /api/health]
            H2[GET /]
            H3[GET /Resources/:file]
            H4[GET /:frontend_file]
        end
    end

    %% Infrastructure Layer
    subgraph Infra["☁️ Infrastructure"]
        subgraph Compute["Compute"]
            EB[AWS Elastic Beanstalk<br/>Gunicorn + Flask]
            LOCAL[Local Dev<br/>python application.py]
        end
        
        subgraph Database["🐘 PostgreSQL (AWS RDS)"]
            DB[(RDS PostgreSQL)]
            TUNNEL[SSH Tunnel<br/>sshtunnel]
        end
        
        subgraph Storage["🪣 Object Storage"]
            S3[AWS S3 Bucket]
        end
        
        subgraph Email["📧 Email Service"]
            SMTP[Gmail SMTP<br/>smtp.gmail.com:465]
        end
        
        subgraph CI["🚀 CI/CD"]
            GH[GitHub Actions<br/>Deploy to EB]
        end
    end

    %% Connections
    Client --> Assets
    Client --> LB
    LB --> App
    
    App --> DB
    App --> S3
    App --> SMTP
    App -.-> TUNNEL
    TUNNEL --> DB
    
    GH -.-> EB
    EB -.-> DB
    EB -.-> S3
    
    LOCAL -.-> TUNNEL
```

---

## Frontend (Client-Side)

### Pages

| File | Purpose |
|------|---------|
| `Signin.html` | Login/Register with Hampton email validation, admin bootstrap link |
| `index.html` | Marketplace with search, category/condition pills, sort, wishlist, cart, messaging |
| `create.html` | Create/edit listings with S3 direct upload (presigned URLs) |
| `wishlist.html` | Saved items management |
| `cart.html` | Cart → initiates purchase flow (PIN-based) |
| `wallet.html` | Pirate Dollars balance, transaction history, transfers |
| `profile.html` | User's listings (active/sold/pending), profile image upload |
| `admin.html` | Dashboard: users, listings, returns, action logs |
| `messaging.js` | In-app chat per listing between buyer & seller |

### Key Frontend Patterns

- **localStorage** for auth token (`user` object) and cart persistence
- **Fetch API** against relative `/api/*` endpoints
- **Responsive CSS Grid** (4→3→2→1 columns) with pill-style filter checkboxes
- **No build step** — vanilla ES modules, served statically by Flask
- **Shared styles:** `styles.css` + `messaging.css`

### Authentication Flow (Frontend)

```javascript
// On load (index.html):
const user = JSON.parse(localStorage.getItem("user") || "null");
if (!user) window.location.href = "Signin.html";
// UI shows user-specific buttons, loads wallet balance
```

---

## Backend (Flask Application — `application.py`)

**Architecture Style:** Monolithic Flask app with modular route groups (30+ endpoints).

### Module Breakdown

| Module | Endpoints | Key Features |
|--------|-----------|--------------|
| **Auth** | 7 routes | bcrypt password hashing, Hampton email enforcement, admin bootstrap with HMAC token, brute-force lockout (1m→5m→10m→15m) |
| **Listings** | 14 routes | CRUD + **PIN-based purchase flow** (buyer initiates → seller confirms with 4-digit PIN → funds transfer), soft-delete, status transitions (active→pending→sold), expired PIN cleanup |
| **Uploads** | 8 routes | **Presigned S3 URLs** for direct browser→S3 upload (listings, profiles, messages), server-side proxy for serving with cache headers |
| **Wishlist** | 3 routes | Unique constraint (user+listing), only active listings |
| **Wallet** | 4 routes | Pirate Dollars (decimal), balance, history, admin adjust, atomic transfers (SELECT FOR UPDATE) |
| **Messages** | 4 routes | Per-listing chat between seller & one other user, unread counts, image attachments |
| **Returns** | 4 routes | Buyer requests → seller approves/denies → listing relisted on approval |
| **Admin** | 1 route | Dashboard with aggregates, full data tables, action logs |
| **Health/Static** | 4 routes | ALB health check, SPA fallback, resource serving |

### Cross-Cutting Concerns

| Concern | Implementation |
|---------|----------------|
| **Database Connection** | `get_db_connection()` with SSH tunnel (local) or direct (EB); auto-init creates tables if missing |
| **Action Logging** | `log_action(who, action, target)` → `action_logs` table for audit trail |
| **Profanity Filter** | `better-profanity` on usernames, titles, messages (`word_filter.py`) |
| **CORS** | Enabled globally (`CORS(app)`) |
| **Input Validation** | Server-side allow-lists for category, condition, size, fit |
| **Concurrency Control** | `SELECT ... FOR UPDATE` on listings & wallets during purchase |

### Configuration (Environment Variables)

```bash
# SSH Tunnel (local only)
SSH_HOST, SSH_USER, SSH_KEY_PATH

# Database (EB provides RDS_*; local uses DB_*)
RDS_HOST/RDS_HOSTNAME, RDS_PORT, RDS_DB_NAME, RDS_USERNAME, RDS_PASSWORD
DB_HOST, DB_NAME, DB_USER, DB_PASSWORD

# AWS
AWS_REGION, BUCKET_NAME
AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY  # optional; IAM role preferred

# Email
SMTP_USER, SMTP_PASSWORD, APP_BASE_URL

# Admin bootstrap
ADMIN_BOOTSTRAP_TOKEN

# Feature flag
USE_SSH_TUNNEL=true|false
```

---

## Database Schema

### Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ LISTINGS : creates
    USERS ||--o{ WISHLIST : saves
    USERS ||--o{ TRANSACTIONS : from_user
    USERS ||--o{ TRANSACTIONS : to_user
    USERS ||--o{ MESSAGES : sends
    USERS ||--o{ MESSAGES : receives
    USERS ||--o{ RETURN_REQUESTS : seller
    USERS ||--o{ RETURN_REQUESTS : buyer
    LISTINGS ||--o{ WISHLIST : saved_in
    LISTINGS ||--o{ MESSAGES : discussed_in
    LISTINGS ||--o{ RETURN_REQUESTS : returned
    LISTINGS ||--o{ TRANSACTIONS : purchased_via

    USERS {
        int id PK
        varchar email UK
        varchar username UK
        text password_hash
        varchar role "user/admin"
        text profile_image
        numeric pirate_dollars
        timestamp created_at
    }

    LISTINGS {
        int id PK
        int user_id FK
        varchar title
        numeric price
        varchar category
        varchar condition
        text image
        varchar seller "denormalized username"
        varchar buyer_email
        varchar status "active/pending/sold/deleted"
        varchar size
        varchar fit
        varchar verification_pin
        timestamp pin_expires_at
        boolean pin_verified_by_seller
        timestamp pin_verified_at
    }

    WISHLIST {
        int id PK
        int user_id FK
        int listing_id FK
        timestamp created_at
        UK(user_id, listing_id)
    }

    TRANSACTIONS {
        int id PK
        int from_user_id FK
        int to_user_id FK
        numeric amount
        varchar type "purchase/sale/refund/purchase_pending/transfer"
        timestamp created_at
    }

    MESSAGES {
        int id PK
        int sender_id FK
        int receiver_id FK
        int listing_id FK
        text body
        text image_url
        timestamp created_at
        boolean is_read
        IDX(listing_id, sender_id, receiver_id, created_at)
    }

    RETURN_REQUESTS {
        int id PK
        int listing_id FK
        int seller_id FK
        int buyer_id FK
        varchar buyer_email
        text reason
        varchar status "pending/approved/denied"
        text seller_note
        timestamp created_at
        timestamp reviewed_at
    }

    PASSWORD_RESETS {
        int id PK
        int user_id FK
        text token_hash UK
        timestamp expires_at
        boolean used
        timestamp created_at
    }

    ACTION_LOGS {
        int id PK
        varchar who
        varchar action
        varchar target
        timestamp created_at
    }
```

### Key Design Decisions

1. **Denormalized `seller` username** on listings for fast reads (updated on profile change via trigger in `update_user_profile`)
2. **PIN-based purchase** avoids real-time payment integration; funds held in buyer's wallet until seller confirms
3. **Soft delete** via `status='deleted'` preserves history
4. **Wallet balance** stored directly on `users.pirate_dollars` (simpler than ledger-only)
5. **Indexes** on `users(email)`, `users(username)`, `messages(listing_id, sender_id, receiver_id, created_at)`

### Schema Initialization

Tables created automatically on startup via `init_db()` in `application.py` (idempotent `CREATE TABLE IF NOT EXISTS` + `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`). Seed data in `DataBase/02_seed.sql`.

---

## Infrastructure & Deployment

### Environments

| Environment | Compute | Database | Storage | Config |
|-------------|---------|----------|---------|--------|
| **Local Dev** | `python application.py` (port 5001) | RDS via SSH tunnel (`ec2Test.pem`) | S3 (presigned URLs) | `.env` + `USE_SSH_TUNNEL=true` |
| **Production** | AWS Elastic Beanstalk (Gunicorn, port 8000) | RDS (direct, IAM role) | S3 (IAM role) | EB env vars, `USE_SSH_TUNNEL=false` |
| **Preview** | Vercel (serverless Flask) | RDS (direct) | S3 | `vercel.json` (minimal) |

### Local Development with Docker (Optional)

```yaml
# docker-compose.yml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_USER: appuser
      POSTGRES_PASSWORD: apppass
      POSTGRES_DB: campus_marketplace
    ports: ["5432:5432"]
    volumes: [db_data:/var/lib/postgresql/data]
volumes:
  db_data:
```

### CI/CD Pipeline (GitHub Actions → Elastic Beanstalk)

1. Push to `main` → workflow triggers
2. OIDC assumes `AWS_DEPLOY_ROLE_ARN` (no long-lived keys stored)
3. `eb deploy` via `scripts/setup-github-oidc-role.sh` created role
4. EB builds zip, runs `Procfile: gunicorn --bind 0.0.0.0:8000 application:app`

**Required GitHub Actions Variable:**
- `AWS_DEPLOY_ROLE_ARN` — IAM role with `AWSElasticBeanstalkFullAccess` (scope down in production)

### Procfile
```
web: gunicorn --bind 0.0.0.0:8000 application:app
```

---

## Key Data Flows

### Purchase Flow (PIN-Based)

```mermaid
sequenceDiagram
    participant Buyer
    participant API
    participant DB
    participant Seller
    
    Buyer->>API: POST /listings/{id}/initiate-purchase
    API->>DB: SELECT FOR UPDATE listing, buyer balance
    API->>DB: Deduct buyer pirate_dollars
    API->>DB: INSERT transaction (purchase_pending)
    API->>DB: UPDATE listing status=pending, pin=XXXX, expires=+24h
    API-->>Buyer: Return PIN
    Buyer->>Seller: Share PIN (offline)
    Seller->>API: POST /listings/{id}/confirm-purchase {pin}
    API->>DB: SELECT FOR UPDATE listing
    API->>DB: Verify PIN, not expired
    API->>DB: Add pirate_dollars to seller
    API->>DB: INSERT transactions (purchase + sale)
    API->>DB: UPDATE listing status=sold, pin_verified=true
    API-->>Seller: Success
```

**Edge Cases Handled:**
- Expired PIN → automatic refund via `cleanup_expired_pins()` (cron or manual)
- Double-confirm prevented by `FOR UPDATE` lock + `pin_verified_by_seller` flag
- Admin bypass endpoint for stuck transactions

### Image Upload (Presigned URL)

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant S3
    
    Browser->>API: POST /api/uploads/presign {fileName, fileType}
    API->>S3: generate_presigned_url(put_object, 5min)
    API-->>Browser: {uploadUrl, imageUrl}
    Browser->>S3: PUT uploadUrl (direct, no server bandwidth)
    Browser->>API: POST /api/listings {image: imageUrl, ...}
```

**Upload Endpoints:**
- `/api/uploads/presign` — listing images (key: `listings/{uuid}`)
- `/api/uploads/profile-presign` — profile images (key: `profiles/{uuid}`)
- `/api/uploads/message` — chat images (multipart, key: `messages/{uuid}`)

---

## Technology Stack Summary

| Layer | Technology | Version |
|-------|------------|---------|
| **Backend Framework** | Flask | 3.0.0 |
| **WSGI Server** | Gunicorn | 26.2.0 |
| **Database Driver** | psycopg | 3.3.6 |
| **Database** | PostgreSQL | 16 (AWS RDS) |
| **Password Hashing** | bcrypt | 4.1.2 |
| **Object Storage** | AWS S3 (boto3) | 1.43.102 |
| **SSH Tunneling** | sshtunnel | 0.4.0 |
| **Profanity Filter** | better-profanity | 0.7.0 |
| **Email** | smtplib (Gmail SMTP) | stdlib |
| **Env Config** | python-dotenv | 1.0.1 |
| **Frontend** | Vanilla HTML/CSS/JS | ES6 Modules |
| **CSS Layout** | CSS Grid + Flexbox | — |
| **Deploy (Prod)** | AWS Elastic Beanstalk | — |
| **Deploy (Preview)** | Vercel | — |
| **CI/CD** | GitHub Actions + OIDC | — |
| **Local DB (Opt)** | Docker Compose + PostgreSQL | 16 |

---

## Security Considerations

| Area | Status | Notes |
|------|--------|-------|
| **Password Storage** | ✅ | bcrypt with default cost factor (12) |
| **SQL Injection** | ✅ | Parameterized queries throughout (`%s` placeholders) |
| **Authorization** | ✅ | Role checks (`user_role == "admin"`), ownership verification on all mutating endpoints |
| **PIN Security** | ✅ | 4-digit, 24hr expiry, single-use, `FOR UPDATE` lock prevents race conditions |
| **File Upload** | ✅ | Type/extension validation, size limits (8MB messages), presigned URLs (no server bandwidth) |
| **Brute Force** | ⚠️ | In-memory lockout with escalating delays (resets on deploy/restart) |
| **HTTPS Enforcement** | ⚠️ | Handled by ALB/Vercel, not in application code |
| **CORS Policy** | ⚠️ | `CORS(app)` allows all origins (restrict in production) |
| **Secrets Management** | ✅ | Environment variables, IAM roles for AWS, no keys in repo |

---

## Scaling Notes

| Component | Current | Recommended for Scale |
|-----------|---------|----------------------|
| **Flask Workers** | Single-process Gunicorn | EB auto-scaling group, multiple workers |
| **Database Connections** | Direct psycopg per request | PgBouncer connection pooler |
| **Read Replicas** | None | RDS read replicas for listing queries |
| **Image Delivery** | Direct S3 URLs | CloudFront CDN in front of S3 |
| **Sessions** | localStorage (client-side) | Server-side sessions + Redis for multi-instance |
| **Background Jobs** | Manual `cleanup_expired_pins` endpoint | EventBridge + Lambda (cron) |
| **Action Logs** | Single table | Partition by date, archive old logs |
| **Search** | Client-side filter | PostgreSQL full-text or OpenSearch |

---

## File Structure Reference

```
Cloudmart/
├── application.py           # Flask app (30+ routes, 2700+ lines)
├── auth.py                  # Standalone auth utilities (CLI)
├── s3_config.py             # boto3 S3 client setup
├── email_config.py          # Gmail SMTP helpers
├── word_filter.py           # better-profanity wrapper
├── account_requests.py      # Account deletion requests
├── requirements.txt         # Python dependencies
├── Procfile                 # Gunicorn entrypoint
├── docker-compose.yml       # Local PostgreSQL
├── vercel.json              # Vercel config (empty)
├── DataBase/
│   ├── postgres.py          # SSH-tunneled connection helper
│   ├── 01_schema.sql        # DDL (subset; most in application.py)
│   └── 02_seed.sql          # Seed data
├── backend/
│   └── Wallet.py            # Wallet business logic
├── Frontend/
│   ├── index.html           # Marketplace
│   ├── Signin.html          # Auth
│   ├── create.html          # Sell item
│   ├── wishlist.html        # Saved items
│   ├── cart.html            # Cart → purchase
│   ├── wallet.html          # Pirate Dollars
│   ├── profile.html         # User profile
│   ├── admin.html           # Admin dashboard
│   ├── messaging.js         # Chat module
│   ├── styles.css           # Main styles
│   └── messaging.css        # Chat styles
├── Resources/
│   ├── eCampLogo.svg
│   ├── eCampFavicon.svg
│   └── favicon.png
├── scripts/
│   └── setup-github-oidc-role.sh
├── tests/                   # pytest suite
└── venv/                    # Virtual environment (ignored)
```

---

*Document generated from codebase analysis. Last updated: 2026*