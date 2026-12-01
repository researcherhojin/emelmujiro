import React, { memo, useEffect } from 'react';
import { Helmet } from 'react-helmet-async';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router';
import { CONTACT_EMAIL, SITE_URL } from '../../utils/constants';
import { stripLangPrefix } from '../../hooks/useLocalizedPath';

/**
 * Imperatively manage hreflang alternate <link> tags.
 *
 * We can't render these inside <Helmet> under React 19: react-helmet-async's
 * React19Dispatcher renders tags as React children relying on React 19's
 * automatic head-hoisting. React 19 hoists and dedupes <title> by tagName and
 * <link rel="canonical"> by the `rel` key, but multiple <link rel="alternate">
 * tags with the same rel and differing hreflang/href are each treated as a
 * distinct resource. When SEOHelmet re-renders (e.g. i18n language change on
 * /en/* routes, or i18next `t()` resolving keys after initial mount), the old
 * hoisted alternates are NOT removed — they accumulate. Prerendered HTML ended
 * up with 6–9 duplicate alternates per route, which GSC reads as conflicting
 * canonical signals.
 *
 * Imperative DOM control sidesteps the hoisting path entirely: we own a set of
 * <link> nodes marked with `data-seohelmet-hreflang`, clear them on each run,
 * and append fresh ones. Reruns only on URL prop change.
 */
const HREFLANG_MARKER = 'data-seohelmet-hreflang';

const PRERENDERED_MARKER = 'data-prerendered-seo';

/**
 * Identity of a head tag for duplicate detection: two nodes with the same key
 * are the same logical SEO tag, so only one of them belongs in the document.
 */
function headTagKey(el: Element): string {
  if (el.tagName === 'TITLE') return 'title';
  const name = el.getAttribute('name');
  if (name) return `meta:name=${name}`;
  const property = el.getAttribute('property');
  if (property) return `meta:property=${property}`;
  // No `?? ''` here: the only nodes reaching this line without a rel are the
  // odd `<meta name="">` / `<meta property="">` that `[name]`/`[property]`
  // match but whose empty value is falsy. Those key as `meta:null` instead of
  // `meta:` — identical behavior, since either way the key is unique to that
  // shape and collides with nothing else. Verified by mutation: dropping the
  // fallback leaves all SEOHelmet tests passing, so it guarded nothing.
  return `${el.tagName.toLowerCase()}:${el.getAttribute('rel')}`;
}

/**
 * Drop the prerendered SEO tags that React has since replaced.
 *
 * `main.tsx` uses `createRoot()`, never `hydrateRoot()` (a documented
 * constraint), so React 19 cannot claim the prerendered `<head>` tags as its
 * own hoistables — it mounts fresh ones alongside them. Without this the live
 * DOM carries two of every SEO tag on all 10 prerendered routes: measured
 * `title 2, description 2, og:title 2, og:url 2, canonical 2`. `prerender.ts`
 * dedupes only inside the snapshot, which is why `curl` looks correct while a
 * real browser does not.
 *
 * A marked node is removed **only** when an unmarked counterpart with the same
 * key exists, so this can never leave a tag missing — and static tags that
 * SEOHelmet does not render (theme-color and friends) keep their marker and
 * stay put forever.
 */
function dropSupersededPrerenderedTags() {
  const marked = new Map<string, Element[]>();
  const liveKeys = new Set<string>();

  document
    .querySelectorAll('head title, head meta[name], head meta[property], head link[rel]')
    .forEach((el) => {
      const key = headTagKey(el);
      if (el.hasAttribute(PRERENDERED_MARKER)) {
        const list = marked.get(key);
        if (list) list.push(el);
        else marked.set(key, [el]);
      } else {
        liveKeys.add(key);
      }
    });

  marked.forEach((els, key) => {
    if (liveKeys.has(key)) els.forEach((el) => el.remove());
  });
}

function removeAllHreflangAlternates() {
  document.querySelectorAll(`link[${HREFLANG_MARKER}]`).forEach((el) => el.remove());
}

/**
 * `null` URLs mean the page has a single language version: no alternates are
 * injected, and any left by a previous route are cleared.
 */
function useHreflangAlternates(koUrl: string | null, enUrl: string | null) {
  useEffect(() => {
    removeAllHreflangAlternates();
    if (!koUrl || !enUrl) return;

    const add = (hreflang: string, href: string) => {
      const link = document.createElement('link');
      link.setAttribute('rel', 'alternate');
      link.setAttribute('hreflang', hreflang);
      link.setAttribute('href', href);
      link.setAttribute(HREFLANG_MARKER, 'true');
      document.head.appendChild(link);
    };

    add('ko', koUrl);
    add('en', enUrl);
    add('x-default', koUrl);

    // Clean up on unmount / before re-run so alternates from a previous route
    // don't linger in the head after SEOHelmet unmounts. This matters on SPA
    // navigations where a route without a SEOHelmet (unlikely in practice but
    // possible) would otherwise inherit the previous route's hreflang set.
    return () => {
      removeAllHreflangAlternates();
    };
  }, [koUrl, enUrl]);
}

interface SEOHelmetProps {
  title?: string;
  description?: string;
  keywords?: string;
  author?: string;
  image?: string;
  url?: string;
  type?: string;
  lang?: string;
  robots?: string;
  /**
   * `false` when the content exists in Korean only, so `/en/...` renders the
   * same Korean body: canonical points at the Korean URL on both paths and no
   * hreflang alternates are emitted. Every blog post sets it today; flip it
   * per post together with its en sitemap entry (generate-sitemap.ts) once a
   * real translation exists.
   */
  translated?: boolean;
  publishedTime?: string;
  modifiedTime?: string;
  article?: {
    author?: string;
    publishedTime?: string;
    modifiedTime?: string;
    section?: string;
    tags?: string[];
  };
}

const SEOHelmet: React.FC<SEOHelmetProps> = memo(
  ({
    title,
    description,
    keywords,
    author,
    image = `${SITE_URL}/og-image.png`,
    url,
    type = 'website',
    lang,
    robots,
    translated = true,
    publishedTime,
    modifiedTime,
    article,
  }) => {
    const { t, i18n } = useTranslation();
    const location = useLocation();
    const resolvedLang = lang || i18n.language || 'ko';
    const siteName = t('common.companyName');
    const resolvedTitle = title || siteName;
    const resolvedDescription = description || t('seo.site.description');
    const resolvedKeywords = keywords || t('seo.seoHead.defaultKeywords');
    const resolvedAuthor = author || siteName;
    const siteTitle = resolvedTitle === siteName ? resolvedTitle : `${resolvedTitle} | ${siteName}`;

    // Build hreflang URLs: /profile (ko), /en/profile (en)
    const basePath = stripLangPrefix(location.pathname);
    const koUrl = `${SITE_URL}${basePath === '/' ? '' : basePath}`;
    const enUrl = `${SITE_URL}/en${basePath === '/' ? '' : basePath}`;

    // Auto-compute canonical URL from current path when not explicitly provided.
    // Untranslated content has one version, the Korean one.
    const cleanPath = location.pathname.replace(/\/$/, '') || '/';
    const canonicalUrl =
      url || (translated ? `${SITE_URL}${cleanPath === '/' ? '' : cleanPath}` : koUrl);

    useHreflangAlternates(translated ? koUrl : null, translated ? enUrl : null);

    // Runs after commit, so React's hoisted <head> tags already exist and the
    // superseded prerendered ones can be identified. Re-runs per route change
    // because each prerendered document ships its own set.
    useEffect(() => {
      dropSupersededPrerenderedTags();
    }, [canonicalUrl, siteTitle]);

    return (
      <Helmet>
        {/* Basic Meta Tags */}
        <title>{siteTitle}</title>
        <meta name="description" content={resolvedDescription} />
        <meta name="keywords" content={resolvedKeywords} />
        <meta name="author" content={resolvedAuthor} />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <meta charSet="utf-8" />

        {/* Open Graph Meta Tags */}
        <meta property="og:title" content={siteTitle} />
        <meta property="og:description" content={resolvedDescription} />
        <meta property="og:image" content={image} />
        <meta property="og:url" content={canonicalUrl} />
        <meta property="og:type" content={type} />
        <meta property="og:site_name" content={siteName} />
        <meta property="og:locale" content={resolvedLang === 'en' ? 'en_US' : 'ko_KR'} />
        <meta property="og:locale:alternate" content={resolvedLang === 'en' ? 'ko_KR' : 'en_US'} />

        {/* Twitter Card Meta Tags */}
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:title" content={siteTitle} />
        <meta name="twitter:description" content={resolvedDescription} />
        <meta name="twitter:image" content={image} />

        {/* Canonical URL */}
        <link rel="canonical" href={canonicalUrl} />

        {/* Language */}
        <html lang={resolvedLang} />

        {/* hreflang alternates are injected imperatively via useHreflangAlternates
            (see the hook above for the React 19 rationale) */}

        {/* Additional SEO Tags */}
        <meta
          name="robots"
          content={
            robots || 'index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1'
          }
        />
        <meta
          name="googlebot"
          content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"
        />
        <meta name="bingbot" content="index, follow" />
        <meta name="revisit-after" content="7 days" />
        <meta name="rating" content="general" />
        <meta name="distribution" content="global" />

        {/* Additional Open Graph Tags */}
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta
          property="og:image:alt"
          content={`${siteName} - ${t('seo.seoHead.orgDescription')}`}
        />

        {/* Twitter additional tags */}
        <meta
          name="twitter:image:alt"
          content={`${siteName} - ${t('seo.seoHead.orgDescription')}`}
        />

        {/* Article specific meta tags */}
        {type === 'article' && article && (
          <>
            <meta property="article:author" content={article.author || resolvedAuthor} />
            {article.publishedTime && (
              <meta property="article:published_time" content={article.publishedTime} />
            )}
            {article.modifiedTime && (
              <meta property="article:modified_time" content={article.modifiedTime} />
            )}
            {article.section && <meta property="article:section" content={article.section} />}
            {article.tags?.map((tag) => (
              <meta key={tag} property="article:tag" content={tag} />
            ))}
          </>
        )}

        {/* Publication dates for any content */}
        {publishedTime && <meta name="article:published_time" content={publishedTime} />}
        {modifiedTime && <meta name="article:modified_time" content={modifiedTime} />}

        {/* Content language */}
        <meta httpEquiv="content-language" content={resolvedLang} />

        {/* Schema.org JSON-LD */}
        <script type="application/ld+json">
          {JSON.stringify({
            '@context': 'https://schema.org',
            '@type': 'Organization',
            '@id': `${SITE_URL}/#organization`,
            name: siteName,
            description: t('seo.site.description'),
            url: SITE_URL,
            logo: `${SITE_URL}/logo512.png`,
            founder: {
              '@type': 'Person',
              name: t('seo.personName'),
            },
            contactPoint: {
              '@type': 'ContactPoint',
              email: CONTACT_EMAIL,
              telephone: t('contact.info.phone'),
              contactType: t('seo.contactType'),
              availableLanguage: ['Korean', 'English'],
            },
            address: {
              '@type': 'PostalAddress',
              addressCountry: 'KR',
              addressLocality: t('contact.info.address'),
            },
            sameAs: ['https://github.com/researcherhojin'],
            foundingDate: '2022',
            areaServed: t('seo.countryName'),
            serviceType: [
              t('services.consulting.title'),
              t('services.education.title'),
              t('services.llmGenai.title'),
            ],
          })}
        </script>
      </Helmet>
    );
  }
);

SEOHelmet.displayName = 'SEOHelmet';

export default SEOHelmet;
