# Emelmujiro

<div align="center">

[![CI/CD Pipeline](https://github.com/researcherhojin/emelmujiro/actions/workflows/main-ci-cd.yml/badge.svg)](https://github.com/researcherhojin/emelmujiro/actions/workflows/main-ci-cd.yml)
[![codecov](https://codecov.io/gh/researcherhojin/emelmujiro/graph/badge.svg)](https://codecov.io/gh/researcherhojin/emelmujiro)
[![License](https://img.shields.io/badge/license-AGPL%20v3-blue.svg)](LICENSE)

**[Live Site](https://emelmujiro.com)** | **[Contributing](CONTRIBUTING.md)** | **[Changelog](CHANGELOG.md)** | **[Issues](https://github.com/researcherhojin/emelmujiro/issues)**

</div>

AI education, consulting & development — React 19 + Django 6 monorepo, self-hosted via Docker behind a Cloudflare Tunnel.

<p align="center">
  <img src=".github/assets/home-light.png" width="49%" alt="Homepage — Light mode" />
  <img src=".github/assets/home-dark.png" width="49%" alt="Homepage — Dark mode" />
</p>

## Tech Stack

**Frontend**<br/>
![React](https://img.shields.io/badge/React-19.3.1-61DAFB?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-6.0.3-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8.4.0-646CFF?logo=vite&logoColor=white)
![React Router](https://img.shields.io/badge/React_Router-8.5.3-CA4245?logo=reactrouter&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4.3.5-06B6D4?logo=tailwindcss&logoColor=white)
![Tailwind Typography](https://img.shields.io/badge/Typography-0.5.20-06B6D4?logo=tailwindcss&logoColor=white)
![i18next](https://img.shields.io/badge/i18next-27.2.9-26A69A?logo=i18next&logoColor=white)
![react-i18next](https://img.shields.io/badge/React_i18next-18.0.3-26A69A?logo=i18next&logoColor=white)
![Axios](https://img.shields.io/badge/Axios-1.21.1-5A29E4?logo=axios&logoColor=white)
![TipTap](https://img.shields.io/badge/TipTap-3.35.1-1a1a2e)
![DOMPurify](https://img.shields.io/badge/DOMPurify-3.4.18-4B32C3)

**Backend**<br/>
![Django](https://img.shields.io/badge/Django-6.1.3-092E20?logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF-3.18.3-A30000)
![SimpleJWT](https://img.shields.io/badge/SimpleJWT-5.5.1-000000?logo=jsonwebtokens&logoColor=white)
![Gunicorn](https://img.shields.io/badge/Gunicorn-27.0.1-499848?logo=gunicorn&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite&logoColor=white)

**Testing**<br/>
![Vitest](https://img.shields.io/badge/Vitest-5.1.2-6E9F18?logo=vitest&logoColor=white)
![Testing Library](https://img.shields.io/badge/Testing_Library-16.3.3-E33332?logo=testinglibrary&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-1.65.1-2EAD33?logo=playwright&logoColor=white)
![Lighthouse](https://img.shields.io/badge/Lighthouse_CI-Desktop-F44B21?logo=lighthouse&logoColor=white)

**Infra**<br/>
![Node](https://img.shields.io/badge/Node-24-5FA04E?logo=nodedotjs&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Nginx](https://img.shields.io/badge/Nginx-Alpine-009639?logo=nginx&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-CI/CD-2088FF?logo=githubactions&logoColor=white)
![Cloudflare](https://img.shields.io/badge/Cloudflare-Tunnel-F38020?logo=cloudflare&logoColor=white)
![Umami](https://img.shields.io/badge/Umami-Self--hosted-000000?logo=umami&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15.20-4169E1?logo=postgresql&logoColor=white)
![Dependabot](https://img.shields.io/badge/Dependabot-Enabled-025E8C?logo=dependabot&logoColor=white)
![Trivy](https://img.shields.io/badge/Trivy-Security_Scan-1904DA?logo=aqua&logoColor=white)

## Getting Started

Use Node.js 24 to match CI and Python 3.12 with uv. [package.json](package.json) declares 24 as the minimum supported Node major, and [backend/.python-version](backend/.python-version) pins Python for this repository. [Node.js release schedule](https://nodejs.org/en/about/previous-releases) · [uv Python versions](https://docs.astral.sh/uv/concepts/python-versions/)

```bash
git clone https://github.com/researcherhojin/emelmujiro.git
cd emelmujiro
```

On macOS, `make setup-dev-machine` installs dependencies, creates local environment files and applies migrations. Then run `make verify-setup` and `npm run dev`.

For a manual setup, create `backend/.env` from `backend/.env.example`, set a local `SECRET_KEY` and `DEBUG=True`, and leave `DATABASE_URL` empty to use SQLite. Then run the commands below. [Django deployment checklist](https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/#secret-key)

```bash
make install                                              # npm install + uv sync --extra dev
(cd backend && uv run python manage.py migrate)           # First-time DB setup
npm run dev                                               # Frontend :5173 + Backend :8000
```

The local and Docker backends both use port 8000, so run one at a time.

Install Playwright's Chromium before building the frontend and rerun the install when the locked Playwright version changes. The build opens Chromium to prerender pages and reads the public blog API to generate the sitemap. Install the other Playwright browsers to run their E2E profiles. [Playwright browser installation](https://playwright.dev/docs/browsers)

```bash
(cd frontend && npx playwright install chromium)
npm run build
```

For a Compose stack, create the root `.env` from `.env.example` and replace the two Umami credential placeholders with URL-safe values. Supply Django settings separately in the gitignored `backend/.env.production`. The macOS bootstrap prepares local development settings. [Docker Compose interpolation](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/) · [Backend deployment rules](.claude/rules/backend.md#deployment)

### Useful Commands

Run from the repo root unless noted otherwise.

```bash
make test                  # Vitest and Django tests
make test-ci               # Vitest and Django tests with coverage
make lint                  # ESLint, Black check, and Flake8
make lint-fix              # ESLint fixes and Black formatting
make update-test-counts    # Regenerate README test counts locally (CI auto-syncs on main)
make health                # Check Compose health, resources, endpoints and recent errors
npm run security:dependencies  # Audit npm dependencies and scan all four lock files

# From frontend/: npm run validate (lint + type-check + coverage) and npm run test:e2e (Playwright).
# Single-test, serve:build, bundle-analysis, route-check and visual-diff commands are listed once, in CLAUDE.md → Commands.
```

For Mobile Chrome, Mobile Safari, and optional Brave emulation, see the [mobile browser checks](CONTRIBUTING.md#mobile-browser-checks).

The dependency audit includes development dependencies. Run `npm run security:setup` to install the pinned Trivy binary and `npm run security:images` on the Docker host to scan its running images. Detailed reports stay in `backend/logs/security/`. [Security runbook](docs/intents/infra/security-monitoring.md#manual-operation) · [npm audit documentation](https://docs.npmjs.com/cli/v11/commands/npm-audit/) · [Trivy vulnerability scanning](https://trivy.dev/docs/latest/guide/scanner/vulnerability/)

### Deployment checks

1. **Check container health.** From the repository root on the Docker host, confirm all four services report `healthy`.

   ```bash
   make ps
   ```

2. **Review recent logs.** The command samples up to 200 retained lines per service container from the last 24 hours. Look for startup errors and HTTP `5xx` responses. For Django's separate rotating file logs, see the CI operations rules. [Docker Compose logs](https://docs.docker.com/reference/cli/docker/compose/logs/) · [Operational logs](.claude/rules/ci.md#ci-and-repo-automation-rules)

   ```bash
   docker compose logs --since 24h --tail 200 backend frontend umami umami-db
   ```

   Run `make health` to check the current backend and Umami containers for matching error lines over the last hour. A log read failure makes the command exit unsuccessfully, including in cron mode.

   For Django file logs, `make logs-security` prints the current security log and `make logs-debug` prints the last 100 lines of the current debug log. An empty file produces no log entries. If the container or file is unavailable, the command reports the error and exits unsuccessfully. [Docker Compose exec](https://docs.docker.com/reference/cli/docker/compose/exec/)

3. **Verify the deployed commit.** Confirm both URLs report `status: healthy` and the same `commit` SHA tested by the run that triggered the deployment. The site URL exercises nginx's API proxy. The API subdomain exercises the tunnel's direct backend route. [Main CI/CD](https://github.com/researcherhojin/emelmujiro/actions/workflows/main-ci-cd.yml)

   ```bash
   curl -fsS https://emelmujiro.com/api/health/
   curl -fsS https://api.emelmujiro.com/api/health/
   ```

4. **After deploying article preview changes, check a published article.** Open a post from `/insights` and inspect its page source. The title, `og:title` and canonical URL should agree with the rendered page. For a current English translation, repeat on the English URL. If the translation is missing or stale, the English page should point to the Korean canonical. [Article routing and preview checks](.claude/rules/frontend-build.md#frontend-build-rules)

5. **After an analytics database upgrade, verify PostgreSQL separately.** Check the running server version and follow the release's instructions for any affected indexes. [Umami database verification](docker/umami/README.md#database-verification)

6. **After an analytics image change, verify the running image.** The backend can report the new commit while the host is still rebuilding Umami. Wait for deployment to finish and Umami to report healthy, then scan the running images and validate the report. [Umami build and verification](docker/umami/README.md#build-and-verify)

## Architecture

![Emelmujiro architecture showing browser traffic, Cloudflare Tunnel, Docker services, data stores, and deployment](.github/assets/architecture.svg)

- **Repository layout.** React code and tests live in `frontend/src/`, static assets in `frontend/public/`, and browser tests in `frontend/e2e/`. Django settings live in `backend/config/`, with the API and its tests in `backend/api/`. Deployment and maintenance scripts live in `scripts/`, and container recipes in `docker/`.
- **Website and API.** Cloudflare Tunnel routes the website to nginx and the API hostname directly to Gunicorn and Django. nginx serves the frontend build and also proxies same-origin `/api` requests.
- **Application data and analytics.** Django stores application data in SQLite. nginx forwards the tracker endpoint to Umami, which stores analytics in PostgreSQL 15.
- **Deployment.** GitHub Actions tests the commit and calls the deploy webhook. The host builds the frontend and backend. Django applies migrations at startup, and the public health endpoint reports the deployed commit.

[Cloudflare Tunnel documentation](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/) · [Deployment rules](.claude/rules/backend.md#deployment) · [Umami image recipe](docker/umami/README.md)

## Key features

- **Bilingual routes.** Korean pages use the default URLs. English pages use `/en`.
- **Teaching history.** Browse 47 entries from 2022–2026 and filter by four organization types.
- **Insights.** Rich-text posts support images, likes, and threaded comments. English pages show current translations and fall back to Korean. [Blog API rules](.claude/rules/backend.md#architecture)
- **Authentication.** HttpOnly JWT cookies, CSRF protection, and token revocation after password changes. [Authentication tests](CONTRIBUTING.md#testing)
- **Testimonials.** Two scrolling rows feature enterprise and 고용노동부 K-디지털 reviews.
- **Monitoring and error recovery.** Self-hosted Umami analytics and scheduled Docker health checks. React shows a localized retry screen after rendering errors. [Operations runbook](docs/intents/infra/security-monitoring.md#manual-operation)
- **SEO and performance.** The build prerenders 10 static routes. Published articles supply sharing metadata from the current public record on each HTML request. The multilingual sitemap updates at build time. CI checks bundle size and runs Lighthouse. [Build and SEO rules](.claude/rules/frontend-build.md)
- **Security.** The app sanitizes blog HTML and validates uploads. Scheduled checks audit dependencies and running images. The backup producer checks SQLite, media and an isolated analytics restore. The offsite pull checks the decrypted inventory, file hashes and SQLite integrity before recording a receipt. [Backend security](.claude/rules/backend.md#security) · [Security operations](docs/intents/infra/security-operations.md)
- **Privacy policy.** Korean and English pages cover collection, retention, and user rights at `/privacy` and `/en/privacy`.
- **Tests.** Vitest (1285 tests), Django unittest (458 tests), Node sitemap regression tests (12 tests), and Playwright E2E (5 default profiles). PR CI runs Chromium. The Firefox compatibility workflow runs on demand on Ubuntu. [Local browser checks](CONTRIBUTING.md#mobile-browser-checks)
- **CI/CD.** GitHub Actions checks pull requests, deploys verified `main` commits, and monitors deployment drift. [CI and deployment rules](.claude/rules/ci.md)

## Documentation

- [Contributing](CONTRIBUTING.md), [shared agent guidelines](AGENTS.md), and [Claude Code operational rules](CLAUDE.md) (imports `AGENTS.md`)
- [Frontend](.claude/rules/frontend.md), [build and routing](.claude/rules/frontend-build.md), and [backend](.claude/rules/backend.md)
- [CI and deployment](.claude/rules/ci.md), [security operation history](docs/intents/infra/security-operations.md#alarm-history), and [Umami image recipe](docker/umami/README.md)
- [Module intents and their statuses](docs/intents/README.md#modules)
- [Security reporting contact](https://emelmujiro.com/.well-known/security.txt)

## License

[GNU Affero General Public License v3.0](LICENSE)
