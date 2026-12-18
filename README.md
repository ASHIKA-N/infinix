# Trayline

Trayline lets students order before walking to the university canteen. Staff approve requests, manage kitchen work and confirm collection. Students can wait elsewhere until the ready notification arrives.

## Run the existing Windows checkout

From the repository root in PowerShell, with dependencies installed, run

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
~~~

Open [Trayline](http://localhost:5173) and [API documentation](http://127.0.0.1:8000/docs). The launcher uses existing servers if both respond. Otherwise it expects an available API port, migrates the development database, seeds it if empty, and starts missing processes. Keep any pre-existing frontend terminal open. Stop launcher processes with `taskkill.exe /PID <printed-PID> /T` after checking the PID. In foreground terminals use Ctrl+C. Avoid launching a second copy on the same ports.

| Development login | Password |
| --- | --- |
| student@example.com | prototype-password |
| admin@example.com | prototype-password |

Use a second browser profile or an InPrivate window for the other role. Tabs in one profile share the login cookie. Local passwords and seeding are disabled in production. Demo users belong only in a development database.

## First installation

Use Python 3.12, Node 22 or 24, npm and PowerShell. For a new checkout with uv installed, run

~~~powershell
python -m uv venv backend/.venv --python 3.12
python -m uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements.txt
npm.cmd --prefix frontend ci
~~~

Alternatively create the environment with Python 3.12 using `python -m venv backend/.venv` and install with `backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt`. Run Python commands from backend so that configuration and the SQLite path resolve correctly. Defaults work without .env files. Copy backend/.env.example to backend/.env and frontend/.env.example to frontend/.env for overrides. Keep real files private.

For foreground development start the API in terminal one

~~~powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

Start the UI in a second terminal from the repository root

~~~powershell
cd frontend
npm.cmd run dev -- --strictPort
~~~

Use the exact origin http://localhost:5173. Vite forwards /api and /ws. The health endpoint is http://127.0.0.1:8000/health. Seed runs skip a database that already contains users. With no configured session secret a server restart requires signing in again.

## System and repository

React 18, Vite, JavaScript, Lucide and a bundled Manrope font power the responsive interface. FastAPI, SQLAlchemy 2, Alembic and Pydantic implement one application with SQLite locally and PostgreSQL support for hosting.

~~~mermaid
flowchart LR
 Student[Student browser] --> UI[React]
 Staff[Staff browser] --> UI
 UI -->|REST and WebSocket| API[FastAPI]
 API --> Services
 Services --> DB[(SQL database)]
 Services --> GIS[Google identity verification]
 Services --> Review[Staff bank verification]
~~~

| Location | Responsibility |
| --- | --- |
| frontend/src/App.jsx, context, hooks | Hash navigation, role shell, session, cart, notification state and live sync |
| frontend/src/pages | Login, student checkout and tracking, admin dashboard, menu, reports and settings |
| frontend/src/components | Original dish illustrations, shared dialogs, order lines and timelines |
| backend/app/api, schemas | HTTP contracts and authorization dependencies |
| backend/app/models, db, repositories | Declarative mappings, request transactions and queries |
| backend/app/services, gateways | Auth, order rules, queue, payments, token issuance and reporting |
| backend/app/realtime.py | Authenticated connection manager and transaction events |
| backend/alembic/versions | Versioned schema and data migrations |
| backend/tests, tests/browser.py | Pytest and two-context Edge acceptance tests |

## Environment

| Variable | Use |
| --- | --- |
| APP_ENV | development, test or production |
| APP_NAME, VITE_APP_NAME | API and UI branding. Default Trayline |
| DATABASE_URL | sqlite:///./canteen.db locally or postgresql+psycopg://user:password@host/db?sslmode=require |
| FRONTEND_ORIGIN | Exact comma-separated allowed browser origins including scheme and port. Use HTTPS in production |
| APP_TIMEZONE | Asia/Kolkata by default. Used for hours, reporting and token dates |
| SESSION_SECRET | Private high-entropy key for session digests. Required in production. Generate with the command below |
| SESSION_HOURS | Fixed lifetime from 1 to 72 hours, default 12 |
| GOOGLE_CLIENT_ID, VITE_GOOGLE_CLIENT_ID | Matching public Web client ID or blank in development |
| ALLOWED_STUDENT_EMAIL_DOMAINS | Comma-separated domains without @. Blank allows any domain. Local accounts are unverified demo identities |
| PAYMENT_MODE | manual. The legacy simulator is restricted to automated tests |
| LOG_LEVEL | INFO by default |
| VITE_API_URL | Empty for same-origin. Otherwise use the API origin without /api. Use HTTPS in production |
| CANTEEN_API | Optional target for the Vite development proxy. Defaults to http://127.0.0.1:8000 |

~~~powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
~~~

Place the result in the backend secret store. VITE-prefixed configuration is public. Never place passwords, session secrets or Google client secrets there.

## Authentication and Google setup

~~~mermaid
flowchart TD
 A[Sign in] --> G[Google Identity Services]
 A --> L[Local development]
 G --> V[Verify Google ID token on server]
 V --> S{Known subject?}
 S -->|Yes| U[Existing user]
 S -->|No| E{Email exists?}
 E -->|Yes| P[Prove local password ownership]
 P --> U
 E -->|No| N[Create student]
 L --> H[Verify Argon2 or upgrade old salted hash]
 H --> U
 U --> C[Issue session]
 N --> C
 C --> R[Render assigned role]
~~~

1. Open [Google Cloud Console](https://console.cloud.google.com/) and select or create a project. In Google Auth Platform choose Get started if needed. Set the app name, support email and developer contact under Branding.
2. In Audience choose Internal for an eligible Workspace-only application or External for other accounts. Add test users when required by the testing audience. Use identity information only. No Gmail, Drive or other Google API access is needed.
3. Under Clients choose Create client, then Web application. Add http://localhost:5173 and the exact deployed frontend origin under Authorized JavaScript origins. Include any other actual development origin. Exclude paths. This popup credential callback uses no server redirect URI.
4. Copy the Web client ID into GOOGLE_CLIENT_ID in backend/.env and VITE_GOOGLE_CLIENT_ID in frontend/.env. Restart the API and Vite. Rebuild the frontend for hosted changes.
5. Use a fresh test account on the registration page. Verify that it opens a student session. Log out and sign in again. Confirm the same profile and history. For an existing local email, authenticate with its password when prompted to link the Google identity. A different Google subject cannot replace an existing link. Production administrators cannot be linked via a demo password.
6. The API verifies the signature using Google public keys, issuer, audience, expiry and verified email, then matches the Google subject. The local username alias admin is only a convenience for development sign-in.

See Google's [Web client setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) and [server verification guide](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token).

The browser sends X-Trayline set to 1 on JSON requests. Cookie writes require this custom header and validate the origin when present. Browser sessions use random opaque values in HttpOnly SameSite=Lax cookies with Secure in production. The database stores keyed digests. Logout deletes the session. Non-browser API callers without the browser header receive an opaque bearer value in the login response. Auth endpoints have a process-local rate limit. Database roles and ownership are checked on each request.

### Provision a production administrator

Use a fresh database. The intended operator first signs in through Google as a student. From a trusted database console verify their identity and read the stored email and google_sub. From a restricted backend shell run the following with both verified values. The command invalidates prior sessions.

~~~sh
python -m app.provision_admin --email "verified-email" --subject "verified-google-subject"
~~~

## Ordering and collection

Students filter the menu, add up to 20 distinct items with up to 20 units each, then choose a payment method. The cart stores item IDs, quantities, display names and quoted prices per account. A fresh price check precedes checkout. The server calculates decimal totals and checks quantities, availability and submitted price quotes. Reordering prepares a new cart with current prices and skips unavailable items.

~~~mermaid
flowchart TD
 A[Submit cart] --> B[Pending review]
 B -->|Reject with reason| R[Notify student]
 B -->|Approve and reserve stock| M{Payment method}
 M -->|UPI QR| P[Wait for staff to verify bank credit]
 P --> Q[Issue token and queue]
 M -->|Counter| Q
 Q --> K[Prepare and mark ready]
 K --> V[Verify service date and token]
 V --> C[Confirm payment if due]
 C --> D[Redeem and collect]
~~~

~~~mermaid
stateDiagram-v2
 [*] --> PENDING_APPROVAL
 PENDING_APPROVAL --> REJECTED
 PENDING_APPROVAL --> CANCELLED
 PENDING_APPROVAL --> APPROVED
 APPROVED --> CANCELLED
 APPROVED --> PREPARING
 PREPARING --> READY
 READY --> COLLECTED
~~~

- In Incoming, approve explicitly or reject with a reason. Approval locks and rechecks items. Blank stock disables tracking. Approval deducts tracked quantities. Cancellation releases reservations. Zero stock disables ordering. Archive discontinued menu items. Image fields accept HTTPS URLs for assets you have permission to display.
- Students may cancel pending or unpaid approved orders before submitting a bank reference. Manual UPI orders with a pending or confirmed reference cannot be cancelled. Refunds and disputes require staff assistance.
- Configure UPI_PAYEE_ADDRESS and UPI_PAYEE_NAME in backend/.env using the approved recipient details. After approval, the backend generates a PNG QR with the stored order total in INR. The UPI app controls editability. The student scans it, verifies the recipient and amount and submits the 12-digit bank reference. Never submit a PIN or OTP. To test without a transfer use the isolated browser test with dummy references.
- In Incoming > Verify UPI payments, compare the amount, payer, date and reference against the actual credit in the receiving bank account. Only confirm after matching it. A submitted reference or screenshot is insufficient. Credit not found lets the student submit a corrected reference. Previously submitted references cannot be reused. Reconcile disputed references manually before any further transfer. Old simulated UPI receipts are excluded from verified totals. Never expose the development admin accounts to real customers.
- The kitchen queue sorts eligible orders by UTC queue entry and order ID. Pending, unpaid UPI, ready and terminal orders are excluded. Staff can work in parallel. Estimates assign each order to the least-loaded configured station, using the sum of current item minutes times quantities. With at least five measured preparations the median of up to 50 recent durations supplies a lower bound. Elapsed preparation is subtracted with a minimum of one minute until ready. Estimates are approximate.
- Pickup uses a daily sequential counter with a unique date-qualified database key and a display code such as C001 or C1000. Codes restart each service day and cancelled numbers stay used. Search by reference or token. Enter the token and original service date to verify it. Confirm counter payment if necessary and then explicitly confirm collection. One transaction redeems the token and records the actor and status. A prior-day active token can be collected by selecting its original date.
- Settings configure service hours, station count, payment choices and a pause switch. Equal opening and closing times mean all day. Overnight ranges work. Closure blocks new orders while existing orders continue.

## Live delivery

~~~mermaid
sequenceDiagram
 participant UI as Browser
 participant API as FastAPI
 participant DB as Database
 participant WS as Connection manager
 UI->>API: Authenticated action
 API->>DB: Order, history, notices and stock
 DB-->>API: Commit
 API->>WS: Publish after commit
 WS-->>UI: Scoped invalidation event
 UI->>API: Reload authorized state
 API-->>UI: Current snapshot
~~~

The /ws connection authenticates the cookie and checks the exact origin. Students receive their own order events. Admins receive operational events. Shared queue and menu invalidations carry no student order identifiers. Clients coalesce refreshes, resync on reconnect and focus, refresh periodically and poll during failures. The server uses ping/pong and bounded queues. The inbox displays the newest 50 records. Optional browser alerts require explicit permission and an open background tab. There is no closed-browser push delivery.

## Database and upgrades

~~~mermaid
erDiagram
 users ||--o{ sessions : owns
 users ||--o{ orders : submits
 orders ||--|{ order_items : contains
 menu_items ||--o{ order_items : supplies
 orders ||--o{ payments : attempts
 orders ||--o| digital_tokens : receives
 orders ||--o{ order_status_history : records
 orders ||--o{ notifications : triggers
 users ||--o{ notifications : receives
 daily_token_counters ||..o{ digital_tokens : numbers
~~~

canteen_settings is a singleton. Timestamps use UTC. Historical line names, prices and quantities are stored separately. Take a consistent backup before upgrades, stop writers, then run `python -m alembic upgrade head` and `python -m alembic check` in backend using the project environment. Migration 20261218_0002 converts PLACED to PENDING_APPROVAL, imports a history entry for each existing order, preserves existing tokens and introduces the operational tables. Earlier individual transitions cannot be reconstructed. Migration 20261218_0004 records the payment reviewer and review time. Migration 20261218_0003 adds nonnegative stock and a unique successful payment per order. Resolve any pre-existing duplicate successful receipts before migration. Recover older software by restoring the backup. The workflow migration deliberately refuses a lossy downgrade.

## API guide

See /docs for request and response schemas. All paths below are relative to /api.

| Area | Routes |
| --- | --- |
| Session | POST auth/register, auth/login, auth/google, auth/logout and GET auth/me |
| Public | GET canteen, menu, menu/{id} |
| Student | POST orders, GET orders and orders/{id}, POST orders/{id}/cancel, GET or POST orders/{id}/payment, GET orders/{id}/token |
| Notifications | GET notifications, PATCH notifications/{id}/read, POST notifications/read-all |
| Staff | GET admin/summary, admin/orders, admin/orders/{id}, PATCH admin/orders/{id}/status with status and optional reason |
| UPI | GET orders/{id}/qr, POST orders/{id}/payment with utr, POST admin/orders/{id}/payment/review with payment_id and received |
| Pickup | GET admin/tokens/{code}, POST admin/orders/{id}/counter, POST tokens/{code}/redeem. Token routes accept day in YYYY-MM-DD format |
| Operations | GET and PATCH admin/settings, GET admin/reports with start and end, GET and POST admin/menu, PATCH or PUT admin/menu/{id}, PATCH admin/menu/{id}/availability, DELETE admin/menu/{id} for unreferenced records |

Order responses embed queue and timeline data. Send view=active or view=history. History accepts offset, day, status and search and returns up to 50 rows. Checkout accepts method UPI or COUNTER, a per-user retry key, and items with menu_item_id, quantity and expected_price. Reports use the configured timezone and inclusive ranges of at most 366 days. Outcomes, popular collected units and peak hours use submission date. Durations use available timestamp pairs from submission to approval, preparation start to ready, and submission to collection. Receipt totals use the successful payment date by method. CSV contains aggregate data.

## Verification

From the repository root

~~~powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check
cd ..\frontend
npm.cmd run build
npm.cmd audit
cd ..
python -m pip install playwright
python tests/browser.py
~~~

The browser test expects installed Microsoft Edge, an installed backend environment and frontend dependencies, and free ports 15173 and 18117. It uses separate browser contexts and temporary SQLite data. Pytest mocks Google's external verification. Real Google setup requires a configured client.

## Hosting and limits

1. Use a PostgreSQL database with TLS. Set APP_ENV=production, DATABASE_URL, GOOGLE_CLIENT_ID, SESSION_SECRET, FRONTEND_ORIGIN and APP_TIMEZONE in a WebSocket-capable service. Use one worker. The optional backend Dockerfile assumes a production database. Build from backend with `docker build -t trayline-api .` or install requirements with pip.
2. Run `python -m alembic upgrade head` in the release environment before starting traffic. Skip demo seeding. Use `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`. Check GET /health and a database-backed GET /api/canteen. Terminate TLS at the host. Trust forwarded headers only from known proxies.
3. Build frontend with `npm ci` and `npm run build`. Serve dist on a static host such as Vercel. Prefer one HTTPS origin forwarding /api and WebSocket upgrades for /ws. Alternatively use same-site custom domains for frontend and backend, set VITE_API_URL to the HTTPS API origin, and allow the exact frontend origin. Unrelated hosting domains can block SameSite cookies. The client derives wss from HTTPS.
4. Set the matching public Google client ID before building. Verify hosted origins, provision the operator and create the live menu. Set UPI_PAYEE_ADDRESS and UPI_PAYEE_NAME on the backend.

WebSocket fan-out and rate limits are process-local. Before scaling, add shared event distribution and shared rate limiting. No Redis, automatic bank verification, automatic refunds, camera scanner, image storage or background push service is included. An online PostgreSQL rollout, live Google OAuth and hosting were outside local verification.

## Project origin

Trayline builds on [Canteen-systemworking](https://github.com/monaasrisubramani/Canteen-systemworking).
