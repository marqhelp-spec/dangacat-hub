/* 단가까는고양이 — 단가 영수증 아카이브
 * 데이터: deals.json (배열 또는 { items: [...] })
 *
 * Cloudflare Worker(/go/:slug?src=)를 배포했으면 아래 REDIRECT_BASE에
 * Worker 주소를 넣어 주세요. 비워 두면 affiliate_url로 바로 이동합니다.
 */
const REDIRECT_BASE = ''; // 예: 'https://dangacat-hub-redirect.xxxx.workers.dev'
const SRC = 'hub';

const CATEGORIES = ['전체', '생필품', '식품', '육아/반려', '가전/생활'];
const CHANNELS = [
  { key: 'all', label: '전체' },
  { key: 'toss_shopping', label: '토스쇼핑' },
  { key: 'coupang', label: '쿠팡' },
  { key: 'naver', label: '네이버' },
];

const CHANNEL_LABEL = {
  toss_shopping: '토스쇼핑',
  coupang: '쿠팡',
  naver: '네이버',
};

const TIER_LABEL = {
  base_5: '토스쇼핑 기본 5%',
  flash_3: '토스쇼핑 선착순특가 3%',
  coupang_3: '쿠팡 파트너스 3%',
  naver: '네이버 쇼핑 커넥트',
};

const state = {
  items: [],
  updatedAt: '',
  category: '전체',
  channel: 'all',
};

const els = {
  categoryTabs: document.getElementById('category-tabs'),
  channelTabs: document.getElementById('channel-tabs'),
  list: document.getElementById('deal-list'),
  count: document.getElementById('result-count'),
  updated: document.getElementById('updated-at'),
  empty: document.getElementById('empty-state'),
  sampleNote: document.getElementById('sample-note'),
  toast: document.getElementById('toast'),
};

let toastTimer = null;
function toast(message) {
  if (!els.toast) return;
  els.toast.textContent = message;
  els.toast.classList.add('is-on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.remove('is-on'), 2600);
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function formatNumber(n) {
  const num = Number(n);
  if (!Number.isFinite(num)) return '—';
  return num.toLocaleString('ko-KR');
}

function formatDate(iso) {
  if (!iso) return '';
  return String(iso).slice(0, 10).replace(/-/g, '.');
}

function channelLabel(channel) {
  return CHANNEL_LABEL[channel] || channel || '기타';
}

function hasHttpUrl(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url.trim());
}

function buildHref(item) {
  if (REDIRECT_BASE) {
    const base = REDIRECT_BASE.replace(/\/+$/, '');
    return `${base}/go/${encodeURIComponent(item.slug)}?src=${encodeURIComponent(SRC)}`;
  }
  return item.affiliate_url;
}

function renderTabs() {
  els.categoryTabs.innerHTML = CATEGORIES.map((cat) => {
    const pressed = state.category === cat;
    return `<button type="button" class="tab" data-category="${escapeHtml(cat)}" aria-pressed="${pressed}">${escapeHtml(cat)}</button>`;
  }).join('');

  els.channelTabs.innerHTML = CHANNELS.map((ch) => {
    const pressed = state.channel === ch.key;
    return `<button type="button" class="tab" data-channel="${escapeHtml(ch.key)}" aria-pressed="${pressed}">${escapeHtml(ch.label)}</button>`;
  }).join('');
}

function filteredItems() {
  return state.items.filter((item) => {
    const catOk = state.category === '전체' || item.category === state.category;
    const chOk = state.channel === 'all' || item.channel === state.channel;
    return catOk && chOk;
  });
}

function renderCard(item, index) {
  const channel = escapeHtml(item.channel || '');
  const channelName = escapeHtml(channelLabel(item.channel));
  const title = escapeHtml(item.title);
  const isSample = Boolean(item.is_sample);
  const dropPct = Number(item.drop_pct);
  const hasDrop = Number.isFinite(dropPct) && dropPct > 0;
  const isLinkReady = hasHttpUrl(item.affiliate_url);
  const thumb = escapeHtml(item.thumb_url || '');
  const thumbAlt = isSample ? `${title} (샘플 썸네일)` : `${title} 상품 썸네일`;

  let cta;
  if (isLinkReady) {
    const href = escapeHtml(buildHref(item));
    cta = `<a class="cta" href="${href}" target="_blank" rel="noopener sponsored nofollow" data-slug="${escapeHtml(item.slug)}" data-channel="${channel}">${channelName}에서 최저가 보기 <span class="cta__arrow" aria-hidden="true">↗</span></a>`;
  } else {
    cta = `<span class="cta cta--disabled" aria-disabled="true">샘플 카드 · 제휴 링크 등록 전</span>`;
  }

  const chips = [
    `<span class="chip chip--channel chip--${channel}">${channelName}</span>`,
    item.is_hot ? `<span class="chip chip--hot">HOT</span>` : '',
    isSample ? `<span class="chip chip--sample">샘플</span>` : '',
  ].join('');

  return `
    <article class="deal" data-channel="${channel}" data-category="${escapeHtml(item.category || '')}" data-slug="${escapeHtml(item.slug)}">
      <div class="deal__top">
        <span class="deal__no">NO.${String(index + 1).padStart(2, '0')}</span>
        ${chips}
        <span class="deal__date">${escapeHtml(formatDate(item.checked_at))} 확인</span>
      </div>
      <div class="deal__main">
        <figure class="thumb thumb--${channel}">
          <img src="${thumb}" alt="${thumbAlt}" loading="lazy" decoding="async">
        </figure>
        <div class="deal__body">
          <h2 class="deal__title">${title}</h2>
          <div class="unit">
            <span class="unit__label">${escapeHtml(item.unit_label)}당</span>
            <span class="unit__value">${escapeHtml(formatNumber(item.unit_price))}<small>원</small></span>
            ${hasDrop ? `<span class="drop" title="직전 확인가 대비 단가 하락률">▼ ${escapeHtml(dropPct)}%</span>` : ''}
          </div>
          <div class="price-line">
            <span class="price-line__label">판매가</span>
            <span class="price-line__value">${escapeHtml(formatNumber(item.sale_price))}원</span>
          </div>
          ${cta}
        </div>
      </div>
      <div class="deal__foot">
        <span>확인 ${escapeHtml(formatDate(item.checked_at))}</span>
        <span>${escapeHtml(TIER_LABEL[item.commission_tier] || item.commission_tier || '')}</span>
      </div>
    </article>
  `;
}

function render() {
  const items = filteredItems();
  els.list.innerHTML = items.map(renderCard).join('');
  els.empty.hidden = items.length > 0;

  const channelCounts = state.items.reduce((acc, item) => {
    acc[item.channel] = (acc[item.channel] || 0) + 1;
    return acc;
  }, {});
  const breakdown = ['toss_shopping', 'coupang', 'naver']
    .filter((key) => channelCounts[key])
    .map((key) => `${channelLabel(key)} ${channelCounts[key]}`)
    .join(' · ');

  els.count.innerHTML = items.length
    ? `총 <strong>${items.length}건</strong>${breakdown ? ` <span class="muted">(${escapeHtml(breakdown)})</span>` : ''}`
    : '0건';

  const hasSample = state.items.some((item) => item.is_sample);
  els.sampleNote.hidden = !hasSample;

  if (state.updatedAt) {
    els.updated.textContent = `UPDATED ${formatDate(state.updatedAt)}`;
  }
}

function bindEvents() {
  els.categoryTabs.addEventListener('click', (event) => {
    const btn = event.target.closest('button[data-category]');
    if (!btn) return;
    state.category = btn.dataset.category;
    renderTabs();
    render();
  });

  els.channelTabs.addEventListener('click', (event) => {
    const btn = event.target.closest('button[data-channel]');
    if (!btn) return;
    state.channel = btn.dataset.channel;
    renderTabs();
    render();
  });

  // 샘플/미등록 링크 안내 (혹시 CTA가 링크 없이 눌릴 때 대비)
  els.list.addEventListener('click', (event) => {
    const link = event.target.closest('a.cta');
    if (!link) return;
    const slug = link.dataset.slug;
    const item = state.items.find((it) => it.slug === slug);
    if (!item || !hasHttpUrl(item.affiliate_url)) {
      event.preventDefault();
      toast('샘플 카드예요. deals.json에 실제 제휴 링크를 등록하면 연결됩니다.');
    }
  });
}

async function init() {
  renderTabs();
  bindEvents();

  try {
    const res = await fetch('deals.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const items = Array.isArray(data) ? data : (Array.isArray(data.items) ? data.items : []);
    state.items = items.filter((item) => item && item.slug && item.title);
    state.updatedAt = (data && !Array.isArray(data) && data.updated_at) || '';
    render();
  } catch (error) {
    els.count.textContent = '불러오기 실패';
    els.empty.hidden = false;
    els.empty.innerHTML = `<p class="empty__title">deals.json을 불러오지 못했어요.</p><p class="empty__sub">잠시 뒤 새로고침해 주세요. (${escapeHtml(error.message)})</p>`;
  }
}

init();
