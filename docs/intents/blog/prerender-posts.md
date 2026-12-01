---
status: dropped
module: blog
created: 2026-10-17
updated: 2026-12-01
---

# A crawler that does not run JavaScript sees each post's own title, description and canonical

## Intent

- **Problem recorded in October 2026**: from 2026-09-24, `/insights/:slug` falls back to `app.html`, the pristine shell (`.claude/rules/frontend-build.md` `SSG prerender + nginx routing`). A crawler that does not run JavaScript therefore gets no title, description or canonical for a blog post. That is consistent, but empty; before 2026-09-24 it got the homepage's, which was worse. Google renders JavaScript, and the rendered DOM was correct when measured on 2026-09-24.
- **Outcome wanted**: either the raw HTML of each post URL carries its own head tags, or it is shown that Google indexes posts correctly without them and this is closed as `dropped`.
- **Affected systems** (if prerendering): `frontend/scripts/prerender.ts`, `frontend/scripts/generate-sitemap.ts`, the SPA-fallback regex in `frontend/nginx.conf` and its mirror in `frontend/scripts/e2e-server.ts`, `npm run check:routes`, the "expected 10" staged-document guard in `scripts/deploy/auto-deploy.sh`, `e2e/seo.spec.ts`.
- **Constraints**: posts are created in Django admin, not by a deploy, so a build-time snapshot is stale from the next publish or edit until the next deploy. A deleted post would keep serving its old raw HTML until then. Prerender already fails the build on any API error (`.claude/rules/frontend-build.md`, "Prerender reads the live API").
- **Options**:
  - (a) Prerender posts at build time. Cheaper since 2026-10-12, when the prerender script (then `prerender.js`) began relaying cross-origin API calls through `route.fetch()`; what remains is enumerating slugs at build time and a redeploy per publish.
  - (b) An nginx-side or backend-side endpoint that emits head tags for `/insights/:slug` and lets the SPA take over.
  - (c) Leave it, if Search Console shows the posts indexed with the right canonical.
- **Open questions**:
  - Are the "Discovered – currently not indexed" (2) and "Crawled – currently not indexed" (1) URLs in Search Console on 2026-10-12 the post URLs? Answered by inspecting each URL in Search Console.
    - **2026-10-26 (report data as of 10-19)**: "Discovered" held 4 URLs, the TurboQuant and H100 posts in ko and en, all never crawled; "Crawled" held only `https://api.emelmujiro.com/api`, which should stay out of the index. All 4 post URLs answered `200` with the `app.html` shell, and a Googlebot-UA Chromium render showed each one's own title, self canonical, ko/en/x-default hreflang and `index, follow`. URL Inspection read "Google에는 아직 알려지지 않은 URL", and the owner requested indexing for all 4. The sitemap read `성공` with 16 of 16 URLs, and its view counted 12 indexed and those 4 not. Re-inspect one post around 2026-11-02: indexed points to option (c); still unknown keeps (a) open.
    - **2026-11-10**: URL Inspection on the H100 post read `URL이 Google에 등록되어 있음`; the Overview counted 15 indexed and 2 not, and the "Discovered" bucket held 0 pages (validation passed 11-07). The 2 not indexed are `/en/` (a 301 to `/en`, intended) and `/en/privacy` (raw bytes clean). This points to option (c); closing as `dropped` is deferred by the owner.
  - Is the open-source-LLM post indexed? On 2026-10-12 it was absent from every not-indexed row, and Googlebot fetched it 4 times on 2026-10-10 and 2026-10-11. Answered by inspecting the URL.
  - On 2026-10-12, the TurboQuant post (ko+en) appeared only as "Discovered", never crawled. Prerendering cannot help a URL Google has not fetched; for that, the lever is the `/insights` document that links to both posts (since #552).

## Spec

<!-- Filled when status becomes approved: the option chosen, and the checks that prove it. -->

## Plan

<!-- Filled before the first edit. -->

## Outcome

Dropped on 2026-11-16 (owner delegated the decision), option (c). Search Console answered both open questions: on 2026-11-10 URL Inspection read `URL이 Google에 등록되어 있음` for the H100 post, the Overview counted 15 indexed and 2 not, and the two not indexed are `/en/` (an intended 301 to `/en`) and `/en/privacy` (raw bytes clean), not posts. The "Discovered – currently not indexed" bucket held 0 pages after validation passed on 2026-11-07. So Google indexes posts from the rendered DOM, and prerendering them would add a redeploy per publish and a stale-snapshot window (Constraints) for no measured gain.

Re-raise if a post URL appears in a not-indexed bucket with its rendered head correct, or if a crawler that does not run JavaScript becomes a target.

On 2026-11-22, the route consistency check still classified `/insights/:slug` and its English equivalent as client-rendered routes. The sitemap test still gives English URLs only to posts with a current translation. [Current build rules](../../../.claude/rules/frontend-build.md#frontend-build-rules) · [Google Search Central on JavaScript rendering](https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics)

On 2026-12-01, commit `365938ce` implemented option (b) for link previews. nginx requests the current public article metadata from Django when serving the shell. The November decision to drop build-time post snapshots still applies. [Article head view](../../../backend/api/views.py) · [Build and routing rules](../../../.claude/rules/frontend-build.md#frontend-build-rules)
