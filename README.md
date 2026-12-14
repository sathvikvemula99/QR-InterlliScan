# QRConnect
Local demonstration implementation. Python 3.10+ and Node 18+ required.

1. In this directory: `python -m venv .venv` then on Windows `.venv\Scripts\activate` (macOS/Linux: `source .venv/bin/activate`).
2. `pip install -r requirements.txt`
3. `cd frontend`, `npm install`, `npm run build`, `cd ..`.
4. `python -m uvicorn main:app --host 0.0.0.0 --port 8000`
5. Open http://localhost:8000. Admin: admin / demo-admin-123. Register other users with employee ID or roll number. For phone scanning open the website using your computer's LAN IP instead of localhost before generating QR codes; both devices must be on the same network and firewall must allow port 8000.

Optional AI: set OPENAI_API_KEY in the terminal before launching (PowerShell `$env:OPENAI_API_KEY="your-key"`). Manual quiz creation works without it. Set ADMIN_PASSWORD before first launch and JWT_SECRET for persistent sessions. SQLite is created automatically. API docs: /docs.

Demo: edit company profile and scan its QR; publish a quiz as admin, scan an answer QR as registered learner, verify duplicate answer rejection and live results; select a future hall slot, book it, attempt overlapping booking and cancel. QR tools support text encoding and uploaded/camera-captured image decoding. Phone native camera scans printed QR links.

Limitations: self-registration does not verify employee identity; no physical door lock, dedicated scanner hardware, MySQL migration, class-specific roster or production deployment. Admin dashboard covers quiz and company; hall booking management is per user. AI requires external credentials. Use HTTPS, managed identities, stronger deployment controls and tests before production. Sample company details and halls must be replaced with actual data.
