# Rezeptsammlung

Online recipe collection for PC and phone, with AI-assisted import from photos and PDFs.
*Online-Rezeptsammlung für PC und Handy mit KI-gestütztem Import aus Fotos und PDFs (Oberfläche: Deutsch/Englisch).*

## Features

- **Recipes**: create from scratch or import, with ingredients (grouped into sections), steps, times, tags, notes and an optional photo. You get search, tag filters, a servings scaler, print view, and a cooking mode that keeps the screen on.
- **AI import** from photos (JPG/PNG/HEIC/WebP) and PDFs:
  - reads printed **and handwritten** recipes and applies corrections (struck-through text, margin notes)
  - removes clutter such as author names, stories, ads and images
  - **bulk import**: one PDF (or many photos) may contain several recipes, and recipes spanning pages are merged
  - review screen: uncertain readings are highlighted and possible duplicates flagged. You can merge or discard drafts, retry failed pages, and save the selected recipes with common tags.
- **Sharing**: private, with specific people (view/edit), all logged-in users, or a secret link. Links work without an account, are revocable and can expire.
- **Accounts**: invite-only. The admin creates invite links and password reset links. No email server is needed.
- **Responsive & installable** (PWA manifest), German and English UI.

## Architecture

| Part | Tech |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, react-i18next |
| AI | any **OpenAI-compatible** chat API with vision: OpenRouter (default), Ollama, OpenAI, … |
| Deployment | one Docker image (API + built SPA) + Postgres, behind Traefik |

The AI import runs in a background worker inside the app process. Uploads are converted to JPEG pages and the model is called page by page. Each page's previous page is passed as context, so recipes spanning pages can be stitched together.

## Deployment (Docker + Traefik)

Requirements: Docker with Compose, and a running Traefik attached to an external Docker network with an HTTPS entrypoint and certificate resolver.

```bash
mkdir rezeptsammlung && cd rezeptsammlung
curl -O https://raw.githubusercontent.com/daniel900/rezeptsammlung/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/daniel900/rezeptsammlung/main/.env.example
# edit .env: APP_DOMAIN, TRAEFIK_*, POSTGRES_PASSWORD, ADMIN_EMAIL/ADMIN_PASSWORD, AI_API_KEY
docker compose pull
docker compose up -d
```

Then open `https://<APP_DOMAIN>` and log in with the admin account. **Afterwards, remove `ADMIN_PASSWORD` from `.env`.** The admin is only created when the database has no users. Invite other people under **Admin → Invite someone** and send them the link.

Notes:

- The app container publishes no ports; only Traefik reaches it. The database is on an internal network without internet access.
- If the GHCR package is private, run `docker login ghcr.io` first, or make the package public in the GitHub package settings.
- Large PDF uploads: Traefik does not limit request bodies by default. If you use a `buffering` middleware, set `maxRequestBodyBytes` ≥ `IMPORT_MAX_UPLOAD_MB`.
- Only one app replica/worker process should run, because the import worker runs in-process.

**Update:** `docker compose pull && docker compose up -d`. Migrations run automatically on start. For reproducible deployments, pin `APP_IMAGE` to a version tag (`:1.2.0`) or a commit tag (`:sha-abc1234`).

**Backup:** the database is the important part. Recipe photos live in the `app-data` volume.

```bash
docker compose exec -T db pg_dump -U rezepte rezepte | gzip > backup-$(date +%F).sql.gz
docker run --rm -v rezeptsammlung_app-data:/data -v "$PWD":/backup alpine tar czf /backup/photos-$(date +%F).tgz -C /data photos
```

**Admin CLI** (inside the container):

```bash
docker compose exec app python -m app.cli create-admin --email you@example.com   # create or promote an admin
docker compose exec app python -m app.cli reset-link --email user@example.com    # print a password reset link
```

## AI provider

Configured with `AI_BASE_URL`, `AI_API_KEY` and `AI_MODEL`. Any OpenAI-compatible `/chat/completions` endpoint with image input works.

| Option | Setting | Notes |
|---|---|---|
| **OpenRouter** (default) | `AI_BASE_URL=https://openrouter.ai/api/v1`, key from openrouter.ai | One key, many models. Cheap vision models such as `google/gemini-2.5-flash` or `qwen/qwen2.5-vl-72b-instruct` usually cost a fraction of a cent per page. Pick a model with **image input**; for handwriting, stronger models work noticeably better. |
| **DeepSeek** | – | DeepSeek's own API models are text-only and **cannot read photos**. Use a vision model via OpenRouter instead. |
| **Local, CPU only** | `docker compose --profile local-ai up -d`, then `docker compose exec ollama ollama pull qwen2.5vl:3b` and set `AI_BASE_URL=http://ollama:11434/v1`, `AI_MODEL=qwen2.5vl:3b`, `AI_TIMEOUT_SECONDS=600` | Free and private, but needs about 6–10 GB RAM, takes roughly 30 s to a few minutes per page, and is clearly weaker on handwriting. |

`AI_DAILY_PAGE_LIMIT` caps the pages per user and day to control costs.

## Security

- **Passwords**: Argon2id (64 MiB, t=3), automatic rehash on parameter change, minimum length plus a deny list of common passwords. Unknown users and wrong passwords get the same response and timing, so accounts cannot be guessed.
- **Sessions**: random 256-bit tokens, stored only as SHA-256 hashes. Cookies are `HttpOnly; Secure; SameSite=Lax`, with idle and absolute expiry. A new session is created on login, all sessions are revoked on password change, and users can "log out everywhere".
- **Brute force**: per-account and per-IP login lockout, per-IP API rate limit, and a daily AI page quota. The real client IP comes from Traefik via `--proxy-headers`.
- **CSRF**: double-submit token header, `Origin` check, and only JSON or multipart request bodies are accepted.
- **XSS**: all content, including AI output, is stored and rendered as plain text, and React escapes it. Raw HTML rendering is banned by a lint rule. A strict CSP (`script-src 'self'`, no inline scripts, `frame-ancestors 'none'`) is set, plus `nosniff`, `X-Frame-Options`, `Referrer-Policy: no-referrer`, and HSTS on HTTPS.
- **Access control**: one central permission check for every recipe endpoint, random UUIDs as IDs, and "not found" returned instead of "forbidden" for records the user cannot see. Tests cover every combination of role and visibility.
- **Share, invite and reset links**: 256-bit tokens, stored hashed, single use or revocable, with expiry. Invite and reset tokens sit in the URL fragment, so they never reach server logs. Public pages are `noindex` and do not expose email addresses.
- **Uploads**: file type detected from magic bytes, size, page and pixel limits (decompression bombs), and all images re-encoded, which strips EXIF/GPS. Originals are deleted after the import.
- **AI**: the model has no tools and no data access. Its output must match a strict schema with length limits, the user reviews it before saving, and page text is treated as data (prompt-injection hardening). The endpoint comes from server configuration only, so there is no SSRF.
- **Container**: non-root user, read-only root filesystem, all capabilities dropped, `no-new-privileges`, database on an internal network.
- **Supply chain**: pinned dependencies, Dependabot, `pip-audit`, `npm audit`, an image vulnerability scan, CodeQL, and build provenance attestation.

## CI/CD

- `.github/workflows/ci.yml` runs on every push and PR:
  - backend: ruff, migration check, pytest against Postgres, pip-audit
  - frontend: ESLint, typecheck, Vitest, build, npm audit
  - Docker image build and a smoke test of the hardened container, plus a vulnerability scan
- `.github/workflows/release.yml` runs CI on pushes to `main` and on `v*.*.*` tags, then builds **linux/amd64 + linux/arm64** images and pushes them to `ghcr.io/daniel900/rezeptsammlung` with the tags `latest`, `sha-…` and semver.
- `.github/workflows/codeql.yml` runs CodeQL static analysis.

Release a version: `git tag v1.0.0 && git push origin v1.0.0`.

## Development

```bash
# Postgres (e.g. docker run -d -p 5432:5432 -e POSTGRES_USER=rezepte -e POSTGRES_PASSWORD=rezepte postgres:16-alpine)
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://rezepte:rezepte@localhost:5432/rezepte \
       DATA_DIR=./data COOKIE_SECURE=false ENVIRONMENT=development AI_PROVIDER=mock \
       EXTRA_ALLOWED_ORIGINS=http://localhost:5173 \
       ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=Admin-Passwort-2026
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload            # API on :8000

cd ../frontend && npm install && npm run dev       # UI on :5173 (proxies /api)
```

`AI_PROVIDER=mock` returns a fixed sample recipe, so the import flow can be developed without an API key.

Tests: `cd backend && pytest` (needs a `rezepte_test` database, or set `TEST_DATABASE_URL`), and `cd frontend && npm test`.

New migration after changing models: `alembic revision --autogenerate -m "..."`.
