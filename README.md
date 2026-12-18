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
 P --> Q[Issue token]
 M -->|Fully discounted| Q
 M -->|Counter| Q
 Q -->|ASAP or scheduled release| J[Enter kitchen queue]
 J --> K[Prepare and mark ready]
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

## Phase 2 operating guide

For an existing installation, stop writers, back up the database and private files, reinstall backend/requirements.txt in the project virtual environment and apply Alembic head before restarting. The run and verification commands above and below use the repository root. Keep the existing Google and payment configuration private. No extra frontend secrets are needed.

### Applications and private storage

Students open Rewards > Earn rewards and submit the activity category, date, title, description and supporting evidence. Requests opens the staff review queue. Compare the applicant, evidence, duplicate-file warnings and previous submissions. Matching hashes may indicate shared certificates. Approval requires an amount and optionally a different validity. Rejection and requests for corrections require notes. The student can withdraw an open request or replace evidence after a correction request. Decisions, prior file versions and credited coupons remain on record. A repeated approval cannot create a second coupon.

Files use random storage keys under DOCUMENT_STORAGE_PATH, by default backend/private/achievements. Keep this directory outside public hosting and Git. Only the owner and staff can download the original. Staff can preview a re-encoded image. PDFs are attachment-only for safe review in a trusted viewer. One file is sufficient. Single-page and longer PDFs and common photos are validated by content. Other supporting files are private binary downloads without inline preview. Executable and script filtering is not malware scanning. Treat all downloads as untrusted. Defaults allow three files of up to 5 MB each. Set MAX_ATTACHMENTS and MAX_DOCUMENT_SIZE_MB on the backend. Failed transactions remove new files. Keep the private volume and database backed up together. There is no automatic deletion of evidence, including withdrawn applications. Set an institutional retention period and arrange restricted, audited deletion before production. Use durable storage writable by the service account at /srv/private in Docker. Configure request limits at the proxy and malware scanning for production uploads.

### Accounting and reviews

Wallet shows spendable and reserved balances, original awards, expiry, reasons and transactions. Credits lets staff filter by student, issue date, source and status and revoke an unreserved usable balance with a reason. Settings controls future award amounts, categories, validity, reminders, combining and partial redemption. Existing awards keep their original dates. Achievement rewards default to 90 days. A coupon expires exactly at its UTC issue time plus the validity in 24-hour days. Dates display in the configured canteen zone. The wallet and checkout exclude expired funds even before the next scheduler pass.

Apply Trayline Rewards is optional. Enter a custom rupee amount or apply the displayed maximum. Review the source estimate, subtotal, discount, remaining credit and payable total. The backend recalculates prices and locks eligible coupons, earliest expiration first with ID as tie-breaker. With whole-coupon mode enabled, choose a compatible amount. Each order allocation changes the decimal balance and writes its ledger entry in the same transaction.

- CREDIT creates value. RESERVE prevents competing use. A pending or unpaid checkout with rewards or a booking has a 30-minute default hold. Timeout cancels it and requires a new checkout. Staff rejection or eligible cancellation releases holds.
- A submitted UTR protects the hold through staff review. A failed verification starts another hold. Approved counter orders protect their allocation until counter settlement or cancellation. Staff should reconcile open references and counter orders.
- REDEEM commits at payment confirmation or at approval for a fully funded order. Zero payable orders skip QR and bank collection, retain token verification and contribute no cash receipts. Otherwise the QR contains the net total and still requires manual bank verification.
- RELEASE frees a reservation. RESTORE compensates a committed discount on an eligible cancellation. EXPIRE and REVOKE remove unused credit. Restoration never extends validity. The scheduler sends persistent seven-day and one-day reminders for usable balances.
- After confirmed collection, choose Rate your order in tracking or history. Overall stars are required only when submitting. Food quality, service, wait, comments and individual purchased dishes are optional. Any valid rating earns the configured credit once, by default INR 0.30 for 30 days. My reviews links to editing. Each order line contributes at most one rating, independent of quantity. Menu averages and counts update on edits. Staff Feedback shows samples, distribution, comments and dish rankings.

### Scheduled pickup

ASAP remains the default. Schedule pickup selects a canteen-local slot subject to approval. Settings starts with today only, 15-minute slots, ten orders per slot, 25 minutes minimum notice, a 20-minute preparation buffer and scheduled counter payment disabled. Enter blocked local timestamps one per line using YYYY-MM-DDTHH:mm. Booking rechecks service hours, capacity and preparation lead under a database lock. The lead is the larger of the buffer and estimated item work plus five minutes per existing booking in that slot, divided by kitchen stations and rounded up. Both pickup and release must fit the same service window.

Staff approve in Incoming. A verified UPI payment, approved full discount or permitted counter order issues the daily token. Scheduled orders wait outside the kitchen queue. Scheduled shows time, risk and payment filters, early release and time proposals. Students can change an unreleased booking or accept a suggestion if capacity is still available. A proposal does not reserve a second slot. Issued tokens stay on their original service date. Disabling scheduling blocks new bookings and time changes while preserving existing releases. Rejection and cancellation free capacity.

FastAPI starts the scheduler on startup and scans persisted due work every 30 seconds. Configure ENABLE_BACKGROUND_SCHEDULER and SCHEDULER_INTERVAL_SECONDS. A disabled scheduler suspends automatic release, expiry postings, reminders and hold cleanup. Each job locks and revalidates its row before changing state. Restarts catch up missed releases before pickup and flag overdue pickups for staff review. A missed pickup requires staff follow-up and a valid new time. Preparation, readiness and collection always require staff actions. Run one worker for process-local WebSocket delivery. Events publish after commit. Clients refresh on reconnect.

### Schema, endpoints and reports

Migration 20261218_0005 adds achievement_submissions, achievement_documents, reward_coupons, reward_transactions, order_reward_redemptions, order_feedback, food_reviews and reward_settings. Orders gain financial, checkout signature, hold and scheduling fields. Original totals become subtotals, existing orders default to ASAP and existing queue times become release times. Notifications support optional order references and page links. Restore the pre-upgrade backup for rollback.

All paths below are relative to /api. The interactive OpenAPI documentation shows request bodies and filters.

| Area | Endpoints |
| --- | --- |
| Applications | GET and POST achievements, GET achievements/{id}, GET achievements/{id}/documents/{file}, POST achievements/{id}/withdraw or resubmit |
| Staff proof review | GET admin/achievements, GET admin/achievements/{id}/documents/{file}/preview, POST admin/achievements/{id}/review |
| Credit | GET rewards/wallet, rewards/estimate, admin/rewards and reward-settings, POST admin/rewards/{id}/revoke, PATCH admin/reward-settings |
| Feedback | POST or PATCH orders/{id}/feedback, GET feedback, admin/feedback and menu |
| Scheduling | POST pickup-slots, POST orders/{id}/reschedule, GET admin/scheduled-orders, POST admin/orders/{id}/release |
| Checkout | POST orders also accepts reward_amount, order_type and timezone-aware scheduled_pickup_at. Order, payment, QR, token, notification and summary responses reflect the stored settlement and release state. |

Reports and aggregate CSV use local inclusive dates. Order value, scheduling and feedback metrics follow orders submitted in range. Collected net excludes discounts. Actual payments follow receipt dates. Award and ledger activity use issue and transaction dates. Application metrics use submission dates. Negative readiness deltas indicate early readiness. Do not add issued rewards or discounts to cash revenue.

The browser test uses disposable SQLite, independent Edge sessions, generated test proof and dummy payment references. Backend tests advance scheduling and expiry clocks directly. No sample ratings or real transfers are needed.

## Trayline Assistant

Sign in as a student and open the message bubble. Try "Suggest a meal under Rs. 100", "Track my order", "What pickup slots are available?" or "Which coupons are expiring soon?". Menu cards recheck live prices and stock before adding to the cart. Ordering and payment stay in the existing checkout. The chat survives page navigation, clears on logout and is never saved to browser storage.

The authenticated student endpoint is POST /api/chatbot/message with a JSON body such as `{"message":"Show vegetarian food under Rs. 70"}`. Responses contain text, source (local or gemini), and optional foods, route and fallback fields. Each request is independent. Account lookups use the current session. The assistant cannot place orders, approve applications, alter prices or verify payments.

Install the updated backend requirements and apply Alembic head before startup. Revision 20261218_0006 adds only a UTC date and aggregate provider request counter. Configure these values in backend/.env. Do not put keys in Vite variables.

| Variable | Default or purpose |
| --- | --- |
| GEMINI_API_KEY | Optional private key from a free-tier project without billing. Leave empty for local search. |
| GEMINI_MODEL | gemini-3.5-flash-lite |
| CHATBOT_ENABLED | true. Setting false hides the launcher and disables requests. |
| CHATBOT_FALLBACK_ENABLED | true. On provider failure, apply local filters to complex requests. |
| CHATBOT_PER_MINUTE | 20 messages per student per process in a rolling minute |
| CHATBOT_DAILY_LIMIT | 30 provider attempts across users per UTC day. Zero disables external calls. |

Restart the backend after environment changes. The SDK uses a single attempt with a seven-second timeout. Only allowlisted food vocabulary from complex requests is sent for intent and sorting classification. No prior messages, student records, raw queries or menu descriptions are sent. The backend validates the structured choice, filters real menu data and calculates totals. Recommendations show up to five dishes or a two-dish combination when possible. Slot suggestions are preliminary until checkout checks the cart. Only dishes with an explicit matching dietary tag appear for vegetarian searches.

The counter limits requests, not provider billing. Use an unbilled key and verify free-tier model access in your project. The app does not configure billing or switch providers. Tests use mocks and temporary data. Run the checks below to exercise the API and browser widget.

## AI Smart Menu Import

Open **Menu > Import Menu with AI** as a canteen administrator. Manual menu editing stays available even if Gemini is unavailable.

1. Choose or drop up to three JPG, PNG or WebP photos, 5 MB each by default. Take photo requests the rear camera on supporting mobile browsers. Crop out private information, people and unrelated boards. Never upload student certificates or payment details.
2. Check the previews, remove or replace photos and click **Extract Menu Items**. Only this action sends the images to the backend. The server checks the actual format, declared MIME type, extension, pixel count, dimensions and decoded single-frame content. Limits are 20 megapixels and 9000 pixels on either side. Pillow corrects orientation, resizes to fit 2400 pixels and re-encodes without metadata. The combined normalized payload must fit 14 MB.
3. Review the suggested rows against the photos. Open a thumbnail to inspect the source. Gemini suggestions can be wrong, particularly for handwriting, portion sizes and unclear prices. The server validates the structured response and checks prices against observed text. Prices must be positive, at most INR 10,000 with up to two decimal places. Confirm flagged rows after corrections. Add missed dishes, resolve matches or deselect unwanted rows. Inferred categories and uncertain values need review. Portions become separate named dishes. Diet is informational only.
4. Exact comparison normalizes case, whitespace and punctuation. Similar names only suggest a possible match. Choose a distinct existing record or a new name. Matched dishes retain their identity and existing name. Set availability for every new dish. Use manual management for stock, diet, photos and preparation settings.
5. **Merge** leaves other dishes alone. **Replace today's availability selection** additionally lets you explicitly pause selected missing dishes. Availability changes persist until changed again. Neither mode deletes or archives dishes.
6. Click **Preview changes**, check the before and after values, then **Publish**. Returning to review or discarding an import does not change the live menu. Concurrent catalog changes require reloading the current menu and reviewing again. Reloading resets unsaved edits. Publishing rechecks the snapshot and the selected changes under database locks. All changes commit together. Repeated publication returns the original result.
7. Existing orders and payments keep their prices. Connected clients refresh after commit. Old cart quotes require renewed confirmation. New Trayline Assistant queries read the same live catalog. Past chat messages remain historical.

### Storage and configuration

After installing backend requirements, run the existing Alembic upgrade and check commands below. Revision 20261218_0007 creates menu_imports above 0006. The administrator-only API at /api/admin/menu/imports accepts multipart files and lists the current administrator's history. GET /{id} reopens details. POST /{id}/preview, /publish and /discard support review. Each administrator can only access their own imports.

Trayline keeps no source image archive. Browser previews last during the import workflow. Request uploads may be temporarily spooled by FastAPI. The database retains the image hash, validated extraction including observed text, warnings, administrator, model, timestamps and publication summary. Treat history as private and apply your retention policy. Unsaved review edits live only in the page. To retry a failure explicitly, reuse the open page's photos or select them again from disk. Reviewing an active identical import reuses the saved extraction. An interrupted attempt can be retried with the same images after two minutes.

Use the same backend GEMINI_API_KEY and GEMINI_MODEL as the assistant. The importer sends only normalized images and extraction instructions to Gemini. Images leave your server for processing and the provider's data terms apply. Use an unbilled project with free access to the configured model. The application does not enable billing. One request handles all unique boards with a 30-second timeout and no automatic retries. Import attempts share CHATBOT_DAILY_LIMIT with the assistant. Add these optional settings to backend/.env and restart the backend to override defaults.

~~~dotenv
MENU_AI_IMPORT_ENABLED=true
MENU_AI_MAX_IMAGE_SIZE_MB=5
MENU_AI_MAX_IMAGES=3
MENU_AI_PER_MINUTE=4
~~~

Run the backend suite or target tests/test_menu_import.py. The browser test uses two independent sessions, a temporary board image and a mocked Gemini client with a disposable database. It checks the actual image upload, review, publication, student refresh, chatbot lookup and history. These tests do not measure real handwriting recognition or physical camera behavior.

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

WebSocket fan-out and rate limits are process-local. Before scaling, add shared event distribution and shared rate limiting. No Redis, automatic bank verification, automatic refunds, camera scanner, public image storage or background push service is included. An online PostgreSQL rollout, live Google OAuth and hosting were outside local verification.

## Project origin

Trayline builds on [Canteen-systemworking](https://github.com/monaasrisubramani/Canteen-systemworking).
