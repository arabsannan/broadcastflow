# BroadcastFlow

> Personalised WhatsApp messages from a spreadsheet, for churches, small businesses, student groups and community organisations.

Upload a list of contacts, write one message with placeholders like `{{name}}`, check exactly what each person will get, and send. BroadcastFlow sends each message through your own WhatsApp account and shows you who got what.

**Live demo:** [broadcastflow-demo.onrender.com](https://broadcastflow-demo.onrender.com). It's a safe demo that never sends a message. It runs on a free plan, so the first visit can take about a minute to wake up.

![The dashboard](screenshots/dashboard.png)

## Why I built it

I noticed that many organizations rely on WhatsApp to communicate with their communities, but sending personalized messages at scale is tedious. Existing tools either require manually copying and pasting messages or are built for enterprise marketing teams with pricing and complexity that don't fit smaller groups.

I wanted to explore whether a simple, focused tool could make personalized communication feel effortless while remaining transparent and easy to use.

## How it works

1. **Upload contacts.** Use a `.csv` or `.xlsx` file with `Name` and `Number` columns. Every other column (for example `Event`) becomes a placeholder you can use. Numbers are checked and converted to international format, and duplicates and invalid rows are listed with the reason, so you can see who won't get a message.
2. **Write one message.** For example: `Hi {{name}}, a quick reminder about {{event}} this week.` Placeholders that don't match a column are flagged.
3. **Preview it.** See the real message for each of the first five contacts, with warnings for missing values or messages that are too long.
4. **Send it and follow along.** Give the campaign a name if you like (otherwise it's named by date and time), confirm, then watch each message go out on the campaign's own page. Failed sends show the reason and can be retried, a stopped campaign can be resumed without resending anyone, and results export to CSV.

![Creating a campaign: upload, template, preview and send](screenshots/new-campaign.png)

![A campaign's results, with failures and the retry action](screenshots/campaign-detail.png)

Light and dark themes are both supported:

![The dashboard in dark mode](screenshots/dashboard-dark.png)

## Try it

### The online demo

Open the [live demo](https://broadcastflow-demo.onrender.com), choose **New campaign**, then **Try with sample contacts**. The demo uses a simulated sender, so nothing ever reaches WhatsApp. Everyone shares the same demo, so:

- phone numbers are masked in results;
- files are limited to 50 contacts;
- everything is deleted after an hour.

Please don't upload real contacts.

### On your own computer

You need **Python 3.13**, **Node 24** and, to send real messages, **Google Chrome** and a phone with WhatsApp.

**1. Start the backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

To try it without sending anything first, set `SENDER=dry_run` in `backend/.env`. Then start the server:

```bash
uvicorn app.main:app --reload      # http://localhost:8000
```

**2. Start the frontend**, in a second terminal

```bash
cd frontend
npm install
npm run dev                        # open http://localhost:5173
```

**3. Send for real.** Set `SENDER=selenium` in `backend/.env` and restart the backend. On the dashboard, choose **Connect**: Chrome opens WhatsApp Web, and you scan the QR code with your phone once. The login is kept in a dedicated Chrome profile, separate from your normal browser. Test by sending to your own number first.

All settings are described in [`backend/.env.example`](backend/.env.example).

## Architecture

```mermaid
flowchart LR
    UI["React app<br/>(Vite, TanStack Query)"] -->|"/api"| API["FastAPI routes"]
    API --> S["Services<br/>import · template · campaign"]
    S --> DB[("SQLite<br/>imports, campaigns,<br/>recipients")]
    S --> R["Campaign runner<br/>(background task)"]
    R --> Sender{{"MessageSender"}}
    Sender --> Sel["Selenium sender<br/>Chrome → WhatsApp Web"]
    Sender --> Dry["Dry-run sender<br/>(simulated)"]
```

- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLite (standard library), pandas and openpyxl for spreadsheets, `phonenumbers`, Selenium 4.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, React Router.
- **Layers:** routes are thin, business rules live in services, data access lives in repositories, and the frontend's API types are generated from the backend's schemas.

```
backend/    FastAPI app: api/ (routes), services/, db/ (SQLite + migrations), senders/, tests/
frontend/   React app: pages/, components/, hooks/ (TanStack Query), lib/, services/api.ts
Dockerfile  The demo image: builds the frontend, then serves it from the API
render.yaml The demo's hosting configuration
```

## Key decisions

- **WhatsApp Web, not the Business API.** The official Business API needs a verified business and approved message templates, and charges for messages, which doesn't fit a church group or a student society. BroadcastFlow drives the WhatsApp Web session you already have, so it costs nothing extra. The trade-offs are listed under [Limitations](#limitations).
- **Deep links instead of clicking through the interface.** Each chat opens with WhatsApp's own `web.whatsapp.com/send?phone=…&text=…` link instead of searching for contacts in the page, so far less of the automation depends on WhatsApp's page layout.
- **What you preview is what is sent.** When a campaign starts, every recipient's finished message is stored. Later edits can't change what goes out.
- **Every campaign reaches a final state.** Campaign status changes only through one table of allowed transitions. After a crash or restart, interrupted campaigns are marked as such, and anyone whose send was in progress is marked "unknown" and is **never resent automatically**, so nobody gets a message twice.
- **One sender, one campaign at a time.** There is one WhatsApp session per app, so only one campaign can send at a time, with a pause between messages.
- **SQLite and a local-first design.** It's a single-user tool that runs on your own computer, so a file database is enough: there's no server to run, and history survives restarts.
- **A pluggable sender.** Sending sits behind a small `MessageSender` interface. The real Selenium sender and a simulated dry-run sender share it, which is what makes the test suite and the public demo possible.
- **A demo that can't send.** The demo forces the dry-run sender and refuses to start if configured otherwise. It masks numbers, limits uploads per visitor and deletes data after an hour.

## Security and privacy

- **The local app only answers requests from your own computer.** It refuses other machines, checks the `Host` header (against DNS rebinding) and requires a custom header on every change (against cross-site requests). There is no login, so it must not be exposed to a network.
- **Logs mask phone numbers and never contain message text.**
- **Every input has a limit:** file size, row count, template length and message length.
- **CSV exports neutralise spreadsheet formulas.**
- **Strict security headers,** including a Content-Security-Policy.

## Testing

- **Backend:** 520 pytest tests at 99% coverage (CI requires 85%). They cover validation, imports, the campaign state machine, crash recovery, resume and retry, the senders (Selenium against a fake browser), the database migrations, every API endpoint's success and failure, the local-access protections and demo mode.
- **Frontend:** 126 Vitest and Testing Library tests for hooks, pages and components, including accessibility checks (one heading per page, labelled controls, progress roles).
- **CI (GitHub Actions)** runs ruff, mypy (strict), a check that the generated API types are current, both test suites and the frontend build. It then builds the Docker image and smoke-tests it.

```bash
cd backend && pytest tests/ --cov       # backend
cd frontend && npm test                 # frontend
```

## Limitations

- **WhatsApp's terms.** Automating WhatsApp Web isn't officially supported and could get an account restricted. BroadcastFlow sends one message at a time with a pause between them, and isn't meant for bulk marketing.
- **Consent.** Only message people who expect to hear from you. The app asks you to confirm this before every send.
- **Fragility.** If WhatsApp changes its page, the selectors in one file (`backend/app/senders/selenium_whatsapp.py`) may need updating.
- **Unconfirmed sends.** Whether a message left is read from WhatsApp's tick mark, which is best-effort. Messages it couldn't confirm are counted separately.
- **One user, one computer.** There's no authentication, scheduling or support for multiple WhatsApp accounts.

## What's next

- Paste contacts straight from a spreadsheet, as well as uploading files.
- Clickable placeholders and a character counter in the message editor.
- End-to-end browser tests.
- Scheduling messages for later.

## Lessons learned

The original version of this project drove WhatsApp Web by clicking through its search UI, which broke easily since it depended on exact DOM structure. Switching to WhatsApp's own deep-link scheme removed an entire class of fragile selectors, and made it obvious which parts of the automation are inherently fragile (the message box selector) versus avoidable (everything upstream of it). But more importantly, I learned that good automation isn't about clicking buttons faster—it's about reducing the number of assumptions your software makes about systems you don't control.
