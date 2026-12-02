# Umami security build

<!-- cspell:ignore bpchar redocly -->

This rebuild keeps Umami 3.4.0 application code and migrations at upstream commit
`ec0ff50388c264ed8ce46f00967e92f7e71476ae`. The Dockerfile verifies the source
archive checksum and pins the Node base and official geography-data image by
digest. Only `geo/` is copied from the official Umami image. Its application and
dependencies are rebuilt from source. Dependabot bumps that image's tag on its
own, so it can run ahead of the application (3.5.0 for `geo/` since #796); the
application version moves only through the steps under Updating the recipe.

## Build and verify

From the repository root:

```sh
docker build -t emelmujiro/umami:3.4.0-security-8 docker/umami
sh docker/umami/verify.sh
```

Verification creates its own Docker network and PostgreSQL container with a
memory-backed database. The app binds an automatically assigned loopback port.
It checks migrations, non-root startup, login, tracker delivery, event ingestion,
analytics and data retention after restarting the app. Cleanup removes only the
containers and network created by that invocation. It does not load `.env` or
mount production volumes. `UMAMI_TEST_IMAGE` and `UMAMI_TEST_DB_IMAGE` can select
other locally built candidates.

PR CI's `Docker Images` job builds a local `emelmujiro/umami:ci-check`
candidate and runs `verify.sh` when a non-Markdown file under `docker/umami/`
changes. On deployment, the host rebuilds both analytics images with
`--pull --no-cache` when either recipe has a non-Markdown change,
`docker-compose.yml` changes, or either image is missing locally. Otherwise
it starts the images already tagged on the host. Alpine package upgrades
resolve at build time, so the CI and deployed image IDs can differ.
[PR checks](../../.github/workflows/pr-checks.yml) · [Deployment script](../../scripts/deploy/auto-deploy.sh) · [Compose build options](https://docs.docker.com/reference/cli/docker/compose/build/)

After the deploy finishes and Umami is healthy, run these from the repository
root on the Docker host. The scanner checks each running container's image ID
and rejects the result if a container or image changes during the scan.
The report command checks that the latest summary is fresh and clean.

```sh
npm run security:images
npm run security:report
```

Keep the summary and Trivy reports in `backend/logs/security/` (gitignored).

## Dependency patch notes

The builder locks Terser to 5.51.3 to address source map disclosure during minification. The runtime lock contains no Terser dependency. [Terser advisory](https://github.com/advisories/GHSA-6jpm-p5cq-9q44) · [Patch PR](https://github.com/researcherhojin/emelmujiro/pull/859)

The builder uses Next 16.4.6, sharp 0.35.5 and shell-quote 1.11.0.
Build dependency fixes also cover MCP server and client 2.3.0, brace-expansion
1.1.21, 2.1.7 and 5.0.12, fast-uri 3.1.9, source-map-js 1.2.2,
postcss-selector-parser 7.1.6, undici 8.12.2, serialize-javascript 7.1.3,
zod 4.6.7, vite 8.1.6, vitest 4.1.12, tar 8.0.4 and minimatch 11.0.9
(GHSA-g3hv-75wg-m249, GHSA-3g3m-2fjr-6pw4, GHSA-cf2h-pxjq-68xw,
GHSA-hqmv-qgp3-jx75, GHSA-25mm-r35j-6hgm). `@redocly/openapi-core` 1.34.19 is
patched to import minimatch 11's named export. Both dependency
graphs retain upstream's deepmerge-ts 8.0.2 and mysql2 3.23.1 security overrides,
and both force effect 3.22.1 (GHSA-7589-6fvf-x4pw, #818): `@prisma/config`
7.10.0 and 7.10.1 pin effect 3.20.0 exactly.
The builder lock resolves cross-spawn 6.0.10 and 7.1.2. The runtime lock resolves
7.1.2. Keeping both majors in the builder preserves the API used by older tools.
Next.js 16.4.6 also ships its own compiled copy. That copy follows the Next.js
release independently of the pnpm overrides. The cross-spawn advisory applies
to Windows batch files, and the image runs on Linux. [Next.js 16.4.6 compiled sources](https://github.com/vercel/next.js/tree/v16.4.6/packages/next/src/compiled/cross-spawn)
The glob update covers its ignore-pattern advisory. [cross-spawn release](https://github.com/moxystudio/node-cross-spawn/releases/tag/v6.0.10) · [cross-spawn advisory](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) · [glob advisory](https://github.com/advisories/GHSA-qxr8-q827-836c)

The builder lock backports deepmerge PR #274's `__proto__` rejection for
deepmerge 4.3.1 because npm has no patched release; a build-time regression
check covers the vulnerable null-target and null-prototype cases. The runtime
lock contains no deepmerge package.
The builder lock includes picomatch 4.0.4 and 4.0.5. GitHub withdrew
GHSA-fc5q-39xc-vjpf, and a fresh Trivy scan of the builder lock cleared both
advisory IDs without an ignore entry on 2026-11-22. The copy compiled into Next
has no version for an image scan to match. [GitHub advisory](https://github.com/advisories/GHSA-fc5q-39xc-vjpf)
The upstream Dockerfile's separate runtime install omitted those overrides; this
recipe gives that install its own frozen lockfile. Runtime contains no global
npm, pnpm or Yarn installation, and no curl: the Compose healthcheck uses BusyBox
`wget`, and a grep of the running container's `/app/scripts` found no curl. Upstream startup uses Node and the local Prisma
CLI, so migrations still execute before the server starts as UID 1001.

## Database verification

The database recipe, Compose image tag, and the default test image in
`verify.sh` use PostgreSQL 15.20 (#839). The PostgreSQL image check verifies
initialization and persistence across a restart. The Umami image check verifies
migrations, login, and event persistence against a disposable database.

For a PostgreSQL minor update, check the upstream migration notes against the
existing database before rollout. Check the running version after deployment
and rebuild the indexes the release identifies as affected. For 15.20, one
`bpchar` index was rebuilt with `REINDEX INDEX CONCURRENTLY`. The replacement
index was valid and ready, and both analytics containers reported healthy.
[PostgreSQL 15.20 migration notes](https://www.postgresql.org/docs/release/15.20/) ·
[REINDEX documentation](https://www.postgresql.org/docs/15/sql-reindex.html)

## Updating the recipe

1. Download the new upstream commit archive, verify its origin, record its SHA256
   checksum, and update the Dockerfile's source URL and checksum together. Review
   upstream's Dockerfile, startup scripts, manifest and workspace settings.
2. Refresh `package.json` and `pnpm-workspace.yaml` from that source, retaining
   only required security patches. Keep the upstream application version intact
   and review migrations before changing the upstream commit.
3. In a disposable checkout of the full upstream source, overlay the builder's
   `package.json`, `pnpm-workspace.yaml`, current `pnpm-lock.yaml` and the
   patch files at the paths declared in `patchedDependencies`. Keep the upstream
   API-client and MCP workspaces. Run
   `npx --yes pnpm@12.3.4 install --lockfile-only --ignore-scripts`, review
   the lockfile diff and copy it back to `docker/umami/`.
4. For the runtime lock, copy the three files from `runner/` into a separate
   directory outside the builder workspace. Apply the runtime manifest and
   override changes there, run the same lockfile command and copy the reviewed
   files back to `runner/`. Keep Prisma aligned with the Dockerfile's engine
   assertion. The Docker build verifies the builder with
   `pnpm install --frozen-lockfile` and the runner with
   `pnpm install --frozen-lockfile --prod`. [pnpm install](https://pnpm.io/cli/install) · [pnpm patch files](https://pnpm.io/cli/patch#patcheddependencies)
5. Refresh the Node base digest and the official image used for `geo/`. The
   geography database stays at that image's snapshot until this pin is updated;
   do not replace it with an unchecked download from a moving branch.
6. Run the disposable verification and scan the local candidate by image ID
   with Trivy. After the host deploys the reviewed recipe, verify the running
   images as described in [Build and verify](#build-and-verify).
   Remove this custom recipe once an official release provides the fixes
   and passes the same checks.
