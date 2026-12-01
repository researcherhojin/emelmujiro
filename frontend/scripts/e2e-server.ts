/**
 * Serves `build/` the way production nginx does, for the E2E suite.
 *
 * The suite used to run against `npm run dev`, which transforms modules on
 * demand and drops lazy-chunk requests under parallel load — the browser
 * reports `TypeError: Importing a module script failed`, React's lazy() rejects,
 * and the ErrorBoundary's fullscreen overlay swallows clicks. Serving static
 * files removes that failure class and tests the artifact users actually get,
 * including the SSG prerendered HTML.
 *
 * `vite preview` is NOT a substitute: it answers `/contact` with
 * `build/index.html` via SPA fallback instead of `build/contact/index.html`, so
 * every prerendered route silently serves the homepage snapshot.
 *
 * Mirrors `nginx.conf`. Keep the two in sync — each rule below cites its
 * counterpart.
 */
import { createServer, request, type IncomingMessage, type ServerResponse } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { join, extname, normalize } from 'node:path';

const BUILD_DIR = join(import.meta.dirname, '..', 'build');
// 4180, not 5173 — the Vite dev server owns 5173, and playwright.config.ts sets
// `reuseExistingServer` locally, so sharing the port made `playwright test`
// silently attach to a running `npm run dev` and skip building at all. The dev
// server implements none of the nginx behavior below, so error-states.spec.ts
// (404) and navigation.spec.ts (/blog + trailing-slash 301s) failed against it.
// Not 4173 either: lighthouserc.js runs `vite preview` there, and that fallback
// answers every route with the homepage snapshot.
const PORT = Number(process.env.E2E_PORT || 4180);
const API_TARGET = process.env.E2E_API_TARGET || 'http://127.0.0.1:8000';

const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.webmanifest': 'application/manifest+json; charset=utf-8',
  '.xml': 'application/xml; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.ico': 'image/x-icon',
  '.webp': 'image/webp',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.pdf': 'application/pdf',
};

/** nginx `location ~ ^/(en/)?(insights/.+|login)$` — routes prerender skips. */
const SPA_FALLBACK = /^\/(en\/)?(insights\/.+|login)$/;
/** nginx `location ~ ^/blog(.*)$` and `^/en/blog(.*)$`. */
const BLOG_REDIRECT = /^\/(en\/)?blog(.*)$/;
/** nginx `location = /share` and `= /en/share`. */
const SHARE_REDIRECT = /^\/(en\/)?share$/;
/** nginx `location ~ ^/(?!api/|umami/)(.+)/$` — trailing-slash 301. */
const TRAILING_SLASH = /^\/(?!api\/|umami\/)(.+)\/$/;
/**
 * nginx `location = /app.html { internal; }` — the pristine Vite shell that the
 * `build` script copies before prerender overwrites index.html with the
 * homepage snapshot. It is the SPA-fallback and 404 document, and is reachable
 * only through those paths: a direct request is a 404 like any unknown URL.
 */
const SHELL = '/app.html';

const resolveFile = async (urlPath: string): Promise<string | null> => {
  // Reject traversal before touching the filesystem.
  const safe = normalize(urlPath).replace(/^(\.\.[/\\])+/, '');
  const candidate = join(BUILD_DIR, safe);
  if (!candidate.startsWith(BUILD_DIR)) return null;
  try {
    return (await stat(candidate)).isFile() ? candidate : null;
  } catch {
    return null;
  }
};

const send = async (res: ServerResponse, status: number, file: string) => {
  const body = await readFile(file);
  res.writeHead(status, {
    'content-type': MIME[extname(file)] || 'application/octet-stream',
    'cache-control': 'no-cache, must-revalidate',
  });
  res.end(body);
};

const sendArticleShell = async (res: ServerResponse, rawPath: string, shell: string) => {
  let head = '';
  try {
    const response = await fetch(new URL('/api/article-head/', API_TARGET), {
      headers: { 'X-Article-Path': rawPath },
      signal: AbortSignal.timeout(2000),
      redirect: 'error',
    });
    if (response.ok) head = await response.text();
    else console.warn('Article metadata upstream returned', response.status);
  } catch (error) {
    console.warn('Article metadata unavailable', error instanceof Error ? error.name : 'unknown');
  }
  const html = await readFile(shell, 'utf8');
  res.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' });
  res.end(html.replace(/<!--# if expr="\$article_path" -->.*?<!--# endif -->/, () => head));
};

const proxyApi = (req: IncomingMessage, res: ServerResponse) => {
  const target = new URL(req.url ?? '/', API_TARGET);
  const upstream = new URL(API_TARGET);
  const proxied = {
    hostname: upstream.hostname,
    port: upstream.port,
    path: target.pathname + target.search,
    method: req.method,
    headers: { ...req.headers, host: upstream.host },
  };
  const proxyReq = request(proxied, (proxyRes) => {
    res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
    proxyRes.pipe(res);
  });
  // The backend is optional for E2E; the app renders its own error states.
  proxyReq.on('error', () => {
    res.writeHead(502, { 'content-type': 'application/json' });
    res.end('{"detail":"backend not running"}');
  });
  req.pipe(proxyReq);
};

createServer(async (req, res) => {
  const [rawPath, query] = (req.url ?? '/').split('?');
  const urlPath = decodeURIComponent(rawPath);
  const search = query ? `?${query}` : '';

  if (urlPath === '/api' || urlPath.startsWith('/api/')) return proxyApi(req, res);

  const blog = urlPath.match(BLOG_REDIRECT);
  if (blog) {
    const location = `/${blog[1] ?? ''}insights${blog[2]}${search}`;
    res.writeHead(301, { location });
    return res.end();
  }

  const share = urlPath.match(SHARE_REDIRECT);
  if (share) {
    res.writeHead(301, { location: share[1] ? '/en' : '/' });
    return res.end();
  }

  const slash = urlPath.match(TRAILING_SLASH);
  if (slash) {
    res.writeHead(301, { location: `/${slash[1]}${search}` });
    return res.end();
  }

  // nginx `try_files $uri /app.html` for the dynamic-route fallback.
  if (SPA_FALLBACK.test(urlPath)) {
    const hit = (await resolveFile(urlPath)) || (await resolveFile(SHELL));
    if (hit && /^\/(en\/)?insights\/(?!new$)[^/]+$/.test(urlPath)) {
      return sendArticleShell(res, rawPath, hit);
    }
    if (hit) return send(res, 200, hit);
  }

  // nginx `location /`: try_files $uri $uri/index.html =404 — except the shell
  // itself, which `internal` hides from direct requests.
  if (urlPath !== SHELL) {
    const hit = (await resolveFile(urlPath)) || (await resolveFile(join(urlPath, 'index.html')));
    if (hit) return send(res, 200, hit);
  }

  // nginx `error_page 404 /app.html` — real 404 status, SPA shell body, so
  // React Router's catch-all renders the localized NotFound page.
  const shell = await resolveFile(SHELL);
  if (shell) return send(res, 404, shell);

  res.writeHead(404, { 'content-type': 'text/plain' });
  res.end('build/ not found — run `npm run build` first');
}).listen(PORT, () => {
  console.log(`E2E static server (nginx-equivalent) serving build/ on http://localhost:${PORT}`);
});
