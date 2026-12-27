/**
 * 단가까는고양이 아카이브 허브 — 클릭 계측 리다이렉트 워커
 *
 *   GET /go/:slug?src=hub
 *
 * 동작
 *  1. GitHub Pages의 deals.json을 가져와(Cloudflare Cache API 5분 캐시)
 *     deals.json에 등록된 slug만 302 리다이렉트한다. (오픈 리다이렉트 방지)
 *  2. src 파라미터는 ^[a-z0-9_-]{1,32}$ 만 허용하고, 아니면 "unknown"으로 정규화한다.
 *  3. KV(CLICKS)에 slug별·channel별·src별·일별 클릭 카운터를 1씩 올린다.
 *  4. affiliate_url이 http(s)가 아니면(샘플 카드 등) 리다이렉트하지 않고 404를 돌려준다.
 *
 * 필요한 바인딩
 *  - KV: CLICKS   (예: wrangler kv namespace create CLICKS)
 *  - var: DEALS_URL (wrangler.toml [vars], 기본값은 아래 DEALS_URL_DEFAULT)
 */

const DEALS_URL_DEFAULT = 'https://marqhelp-spec.github.io/dangacat-hub/deals.json';
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,63}$/;
const SRC_RE = /^[a-z0-9_-]{1,32}$/;
const CHANNEL_RE = /^[a-z_]{1,24}$/;
const CACHE_TTL_SECONDS = 300;

async function loadDeals(env, ctx) {
  const url = (env && env.DEALS_URL) || DEALS_URL_DEFAULT;
  const cache = caches.default;
  const cacheKey = new Request(url, { method: 'GET' });

  let res = await cache.match(cacheKey);
  if (!res) {
    const upstream = await fetch(url, {
      headers: { accept: 'application/json', 'user-agent': 'dangacat-hub-redirect/1.0' },
      cf: { cacheTtl: CACHE_TTL_SECONDS, cacheEverything: true },
    });
    if (!upstream.ok) {
      throw new Error(`deals.json fetch failed: HTTP ${upstream.status}`);
    }
    const text = await upstream.text();
    res = new Response(text, {
      headers: {
        'content-type': 'application/json; charset=utf-8',
        'cache-control': `public, max-age=${CACHE_TTL_SECONDS}`,
      },
    });
    ctx.waitUntil(cache.put(cacheKey, res.clone()));
  }

  const data = await res.json();
  const items = Array.isArray(data) ? data : (data && Array.isArray(data.items) ? data.items : []);
  const bySlug = new Map();
  for (const item of items) {
    if (item && typeof item.slug === 'string') {
      bySlug.set(item.slug.toLowerCase(), item);
    }
  }
  return bySlug;
}

function jsonError(status, code, message) {
  return new Response(JSON.stringify({ ok: false, error: code, message }), {
    status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'no-store',
    },
  });
}

async function bump(env, key) {
  if (!env || !env.CLICKS) return;
  const raw = await env.CLICKS.get(key);
  const current = Number.parseInt(raw || '0', 10) || 0;
  await env.CLICKS.put(key, String(current + 1));
}

export default {
  async fetch(request, env, ctx) {
    const reqUrl = new URL(request.url);
    const match = reqUrl.pathname.match(/^\/go\/([^/]+)\/?$/);

    if (!match) {
      return jsonError(404, 'NOT_FOUND', 'Use /go/:slug?src=hub');
    }
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return jsonError(405, 'METHOD_NOT_ALLOWED', 'Only GET and HEAD are allowed');
    }

    let slug;
    try {
      slug = decodeURIComponent(match[1]).toLowerCase();
    } catch {
      return jsonError(400, 'BAD_SLUG', 'Slug could not be decoded');
    }
    if (!SLUG_RE.test(slug)) {
      return jsonError(400, 'BAD_SLUG', 'Slug must match ^[a-z0-9][a-z0-9-]{0,63}$');
    }

    let deals;
    try {
      deals = await loadDeals(env, ctx);
    } catch (error) {
      return jsonError(502, 'DEALS_UNAVAILABLE', error.message);
    }

    const item = deals.get(slug);
    if (!item) {
      return jsonError(404, 'UNKNOWN_SLUG', 'Slug is not registered in deals.json');
    }

    const target = typeof item.affiliate_url === 'string' ? item.affiliate_url.trim() : '';
    if (!/^https?:\/\//i.test(target)) {
      return jsonError(404, 'NO_AFFILIATE_URL', 'This deal has no affiliate URL yet (sample card)');
    }

    const rawSrc = reqUrl.searchParams.get('src') || '';
    const src = SRC_RE.test(rawSrc) ? rawSrc.toLowerCase() : 'unknown';
    const channel = typeof item.channel === 'string' && CHANNEL_RE.test(item.channel)
      ? item.channel
      : 'unknown';

    // UTC 날짜(yyyy-mm-dd) — KST 일별 집계가 필요하면 조회 때 +9시간 보정
    const day = new Date().toISOString().slice(0, 10);

    await Promise.all([
      bump(env, `click:slug:${slug}`),
      bump(env, `click:channel:${channel}`),
      bump(env, `click:src:${src}`),
      bump(env, `click:day:${day}`),
      bump(env, `click:slug:${slug}:src:${src}`),
      bump(env, `click:slug:${slug}:day:${day}`),
    ]);

    return new Response(null, {
      status: 302,
      headers: {
        location: target,
        'cache-control': 'no-store',
        'referrer-policy': 'no-referrer',
        'x-deal-slug': slug,
        'x-deal-channel': channel,
      },
    });
  },
};
