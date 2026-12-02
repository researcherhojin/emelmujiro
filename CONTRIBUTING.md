# Contributing to Emelmujiro

Thanks for your interest. This is a small monorepo — keep changes surgical.

## Setup

Follow [Getting Started](README.md#getting-started) for prerequisites, environment files and the first migration. Run contributor checks from the repository root unless a section specifies another directory.

## Workflow checklist

1. **Branch**: `feature/<name>` or `fix/<description>`, targeting `main`.
2. **Commit messages.** Write an English ASCII subject in the form `type(scope): description`. Put the original spelling of a non-ASCII proper noun in the body. The local `commit-msg` hook and PR CI both run the [commit-message checker](scripts/repo/check-commit-msg.sh), which lists the accepted types.
3. **Keep CI enabled for contributor commits.** Avoid bracketed skip markers in the subject or body and the `skip-checks: true` trailer. Escape brackets to discuss a marker (`\[skip ci\]`). The commit-message checker rejects both forms and allows the generated README sync commit's bracketed marker. [GitHub Actions skip instructions](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)
4. **One issue per PR, ≤ 3 commits**, no mid-PR scope expansion. Defer follow-ups to a new issue.
5. **Before pushing**, run `make test` and `make lint` from the repo root. The pre-commit hook runs ESLint from the frontend workspace and Black and Flake8 from `backend/`. When changing the lint-staged configuration, run `npm run check:scripts` to exercise paths with spaces in a temporary repository. [lint-staged documentation](https://github.com/lint-staged/lint-staged)
6. **PR**: against `main`, with a short summary, a test plan and a `CHANGELOG.md` entry under `## Merged since [1.0.0]` (CI warns if it is missing and exempts Dependabot PRs and changes confined to `docs/intents/`). PR CI runs lint, type-check, tests, Playwright E2E (Chromium), Trivy, bundle size, Lighthouse, `cspell` and Docker builds of the images a PR changes; Codecov uploads run on the `main` pipeline after merge.

## Code rules (the short version)

- **i18n always**: `useTranslation()` in components, `i18n.t()` in data files. No hardcoded user-facing strings.
- **English comments only** in source.
- **No `window.alert/prompt`** — use a toast or inline UI.
- **Logger**: `import logger from '../utils/logger'` (default export); `env.IS_DEVELOPMENT` for environment checks.
- **Spelling**: `npm run spell`. Run `npx cspell trace <word>` first — the `npm`, `softwareTerms` and `software-tools` dictionaries are on, so package names usually need nothing. A real word they miss goes in `cspell.json`'s `words`; a deliberate non-word goes in a file-scoped `cspell:ignore` comment, so the dictionary never accepts typo-shaped tokens.

## Testing

See the [README commands](README.md#useful-commands). Use `DATABASE_URL=""` for the default Django suite so it runs against SQLite. PostgreSQL-specific verification uses an isolated test database.

- **Coverage.** Frontend and backend each target 100% coverage with a one-percentage-point tolerance. Changed lines target 90% with a three-point tolerance. [Codecov configuration](codecov.yml)
- **Backend test output is noisy on purpose** — negative-path tests log errors. Trust `Ran N tests` + `OK` and exit code 0.
- **Sitemap generation**: run `node --test frontend/scripts/test-generate-sitemap.ts` from the root. API errors or incomplete pagination must abort generation without replacing the existing sitemap.
- **Security configuration changes**: run `npm run security:dependencies` (and `npm run security:images` on a Docker host running the images) and record the scanner results.
- **Dependabot alerts.** After merging a dependency fix, compare the affected manifest on `main` with the advisory’s patched version. If the alert stays open, use **Refresh Dependabot alerts** in the repository’s Dependabot menu to scan the manifests again. GitHub records the fix time when it closes the alert. [GitHub dependency graph troubleshooting](https://docs.github.com/en/enterprise-cloud%40latest/code-security/reference/supply-chain-security/troubleshoot-dependabot/dependency-graph-errors)
- **GitHub App tokens.** Pass installation tokens through as opaque strings. When changing GitHub credential handling, test with a synthetic token of roughly 520 characters containing dots, hyphens and underscores. Keep credentials out of command arguments and logs. [GitHub installation token format](https://github.blog/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/)
- **Cookie authentication**: browser writes bootstrap a token from `GET /api/auth/csrf/` and send `X-CSRFToken`. Login and refresh also require CSRF; password changes revoke earlier tokens. Regression tests live in `backend/api/test_security.py` and `frontend/src/services/__tests__/api.csrf.test.ts`.
- **Image uploads**: `backend/api/validators.py` decodes uploaded JPEG, PNG and GIF files and caps frame dimensions, total pixels and animation frames. Add real encoded fixtures for changes; upload API regression tests are in `backend/api/test_upload_security.py`.
- **Container images.** Build the changed recipe from the repository root, then pass the same image tag to its verifier. The `Docker Images` job uses these commands in [PR checks](.github/workflows/pr-checks.yml).

  | Recipe     | Build                                                            | Verify                                                                    |
  | ---------- | ---------------------------------------------------------------- | ------------------------------------------------------------------------- |
  | PostgreSQL | `docker build -t emelmujiro/postgres:ci-check ./docker/postgres` | `sh docker/postgres/verify.sh emelmujiro/postgres:ci-check`               |
  | Umami      | `docker build -t emelmujiro/umami:ci-check ./docker/umami`       | `UMAMI_TEST_IMAGE=emelmujiro/umami:ci-check sh docker/umami/verify.sh`    |
  | nginx      | `docker build -t emelmujiro/nginx:ci-check ./docker/nginx`       | `sh docker/nginx/verify.sh emelmujiro/nginx:ci-check frontend/nginx.conf` |

  With that nginx image, run both Compose checks in disposable projects. The first exercises a same-commit retry using a synthetic article. The second checks stderr counting, mounted log files and an unreadable log driver on loopback ports.

  ```bash
  NGINX_TEST_IMAGE=emelmujiro/nginx:ci-check bash scripts/tests/test-nginx-compose-retry.sh
  NGINX_TEST_IMAGE=emelmujiro/nginx:ci-check bash scripts/tests/test-docker-health.sh
  ```

- **Browser artifacts**: `.playwright-cli/` and `output/playwright/` are local generated output, excluded from Git and spelling checks.

### Reproducing a Firefox startup failure

In `frontend/`, run `npx playwright install chromium firefox` and `npx playwright test --project=firefox --retries=0`. Chromium builds the prerendered routes. If Firefox exits before the first navigation, record the OS, Playwright version and browser stderr. The **Firefox compatibility** workflow runs the same locked browser on Ubuntu with a disposable Django database and retains the report on failure. Record its run URL and outcome before closing a compatibility issue. [Playwright browsers](https://playwright.dev/docs/browsers)

### Mobile browser checks

From `frontend/`, install the browser versions required by the lockfile. Run the contact suite for changes to service selection, language switching, or inquiry links.

```bash
npx playwright install chromium webkit
npm run test:e2e -- contact.spec.ts --project chromium --project "Mobile Chrome"
npm run test:e2e -- --project "Mobile Chrome" --project "Mobile Safari"
PLAYWRIGHT_BRAVE_EXECUTABLE="/path/to/Brave Browser" npm run test:e2e -- --project "Mobile Brave"
```

The Brave project uses the installed desktop executable with the Pixel 5 viewport and touch profile. Verify Brave Shields and device-specific behavior in the mobile app when those are in scope. [Playwright browser emulation](https://playwright.dev/docs/browsers) · [Brave browser engines and Shields](https://brave.com/about/)

## Local-only files

Keep private runbooks, host details, internal planning docs, and personal agent instructions in gitignored locations (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.claude/`, `docs/intents/`, `.private/`, or `*.local.md`). Store credentials and personal/business identity overrides in the environment or in gitignored local files (`frontend/.env.local`, `frontend/.env.production.local`, `backend/.env`, `backend/.env.production`). Use `git check-ignore -v -- <path>` to check the rule for an untracked file and `git ls-files -- <path>` to check whether Git already tracks it. Ignore rules apply to untracked files. If a credential reaches a commit, revoke or rotate it first. [Git ignore rules](https://git-scm.com/docs/gitignore) · [GitHub sensitive data guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)

Treat `frontend/.env.production` as public build configuration with empty placeholders for private overrides. Vite can bundle `VITE_*` values into browser assets. [Vite environment variables](https://vite.dev/guide/env-and-mode#env-variables)

## Questions

- [GitHub Issues](https://github.com/researcherhojin/emelmujiro/issues)
- [Security reporting contact](https://emelmujiro.com/.well-known/security.txt)
- contact@emelmujiro.com
