# dangacat-hub — 단가까는고양이(@dangacat.pick) 단가 영수증 아카이브

스레드·인스타그램 **단가까는고양이**가 직접 확인한 최저가 단가를 모아 두는 정적 허브입니다.
서버비 0원(GitHub Pages) + 선택적 Cloudflare Worker `/go/:slug?src=` 클릭 계측으로 돌아갑니다.

- **라이브 사이트**: https://marqhelp-spec.github.io/dangacat-hub/
- **데이터**: [`deals.json`](./deals.json) — 이 파일 하나만 고치면 사이트·워커에 바로 반영됩니다.
- **클릭 계측 워커**: [`worker/`](./worker/README.md) (배포 전에는 사이트가 `affiliate_url`로 직접 링크)
- **토스쇼핑 실적·정산 수집**: [`scripts/fetch_toss_stats.py`](./scripts/fetch_toss_stats.py)

> 현재 `deals.json`의 4건은 최근 스레드에서 확인한 가격을 바탕으로 한 **샘플**입니다(`"is_sample": true`).
> 실제 상품을 넣을 때는 `is_sample`을 지우고 `thumb_url`·`affiliate_url`을 실제 값으로 바꾸면 됩니다.

---

## 1. 상품 추가하기 (제일 자주 하는 일)

`deals.json`을 열어 `items` 배열에 아래 한 덩어리를 추가하고 커밋·푸시하면 끝입니다.

```json
{
  "id": "deal-005",
  "slug": "coupang-sensodyne-multicare-10pack",
  "title": "센소다인 멀티케어 치약 100g × 10개",
  "category": "생필품",
  "channel": "coupang",
  "commission_tier": "coupang_3",
  "unit_label": "개",
  "unit_price": 4053,
  "sale_price": 40530,
  "drop_pct": 15,
  "thumb_url": "https://.../원본-썸네일.jpg",
  "affiliate_url": "https://link.coupang.com/a/발급받은코드",
  "checked_at": "2026-12-28",
  "is_hot": false
}
```

### 필드 표

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `id` | ✓ | 내부 관리용 ID (예: `deal-005`) |
| `slug` | ✓ | URL·워커용 고유 주소. **영문 소문자·숫자·하이픈** `^[a-z0-9][a-z0-9-]{0,63}$` (한글·공백 금지) |
| `title` | ✓ | 상품명 (카드 제목) |
| `category` | ✓ | `생필품` · `식품` · `육아/반려` · `가전/생활` 중 하나 |
| `channel` | ✓ | `toss_shopping` · `coupang` · `naver` 중 하나 |
| `commission_tier` | ✓ | `base_5`(토스쇼핑 기본 5%) · `flash_3`(토스쇼핑 선착순특가 3%) · `coupang_3`(쿠팡 파트너스 3%) · `naver`(네이버 쇼핑 커넥트) |
| `unit_label` | ✓ | 단가 기준 단위: `100g` · `100ml` · `개` · `팩` · `정` · `캡슐` · `매` 등 (`100g당 523원`처럼 표시) |
| `unit_price` | ✓ | 기준 단위당 가격(원, 숫자만) |
| `sale_price` | ✓ | 판매가(원, 숫자만) |
| `drop_pct` | ✓ | 직전 확인가 대비 단가 하락률(%). 0이면 표시 안 함 |
| `thumb_url` | ✓ | 상품 썸네일 URL 또는 `assets/thumbs/...` 경로. **토스쇼핑은 원본 그대로** (아래 2번) |
| `affiliate_url` | ✓ | 발급받은 제휴 링크. 아직 없으면 `#sample-url` (버튼이 '제휴 링크 등록 전'으로 표시됨) |
| `checked_at` | ✓ | 가격 확인 날짜 `YYYY-MM-DD` |
| `is_hot` | ✓ | `true`면 카드 상단에 `HOT` 배지 (이미지 밖) |
| `is_sample` | – | 선택. `true`면 `샘플` 배지 + 상단 샘플 안내 표시. 실제 상품으로 바꿀 때 삭제 |

- `updated_at`(맨 위)은 사이트 우측 상단 `UPDATED` 표시에 쓰입니다.
- `deals.json`은 배열(`[...]`)로 저장해도 사이트·워커가 그대로 읽습니다.
- 추가 후 확인: 로컬에서 `python3 -m http.server 8000` → `http://localhost:8000/` (또는 Pages 배포 1분 뒤).

---

## 2. 토스쇼핑 쉐어링크 이미지·문구 원칙 (꼭 지킬 것)

토스쇼핑 쉐어링크 [이용 주의사항](https://sharelink-docs.toss.im/precautions) 기준입니다.

- **이미지 가공 금지**: 썸네일은 크롭·합성·편집·번역하지 않고 원본 그대로. 이 사이트는 `toss_shopping` 카드에
  `object-fit: contain` + 자연 비율 컨테이너(`height: auto`)를 쓰고, 배지·태그·버튼은 전부 `.thumb` **바깥**(`.deal__top` / `.deal__body`)에 둡니다.
  `border-radius`·`filter`·`transform`·덧씌우기 없음. CSS의 `.thumb` 주석 참고.
- **썸네일만 사용 권장**: 상세페이지 이미지보다 상품 썸네일을 그대로 사용.
- **사용 금지 표시 상품 제외**: 상세페이지에 이미지 사용 금지가 표시된 상품은 썸네일도 쓰지 않기.
- **셀러 요청 시 즉시 삭제**: 요청이 오면 해당 항목을 `deals.json`에서 빼거나 `thumb_url`을 비우고 재배포.
- **대가성 문구**: 사이트 상단 배너에 3개 채널 문구를 상시 노출 중입니다.
  - 토스쇼핑 권장: "이 콘텐츠는 토스쇼핑 쉐어링크 활동의 일환으로, 링크를 통한 구매가 발생하면 일정 수수료를 지급받습니다."
  - 현재 배너: "이 페이지의 구매 링크는 쿠팡 파트너스·토스쇼핑 쉐어링크·네이버 쇼핑 커넥트 활동의 일환으로, 링크를 통한 구매가 발생하면 일정 수수료를 지급받습니다."
  - 스레드·인스타 게시물에도 게시글마다 대가성 문구를 함께 넣어야 합니다.
- **API로 받은 가격을 쌓아 비교하는 사이트 금지**: 토스 상품 조회 API는 토스쇼핑 인증 크리에이터만 쓸 수 있고, API 가격을 DB에 쌓아
  커머스형 가격비교 사이트로 전시하는 것은 허용되지 않습니다. 이 허브는 **직접 확인한 글감을 사람이 `deals.json`에 옮겨 적는 아카이브**이며,
  토스 상품 조회 API를 자동 수집하지 않습니다. `scripts/fetch_toss_stats.py`는 **내 실적·정산 조회만** 합니다.
- **귀속 규칙**: 쉐어링크 발급 API(`POST /openapi/links`)로 받은 `shortUrl`/`originUrl`만 수익으로 집계됩니다. 클릭 후 **24시간 내 결제**,
  다른 상품 구매도 인정(간접), 결제 전 마지막 클릭 기준. 수수료는 2026-11-05 구매확정분부터 기본 **5%**, 선착순특가 **3%**.

---

## 3. Cloudflare Worker `/go/:slug?src=` 클릭 계측

**배포 완료 (2027-01-02, 무료 플랜)** — Worker `dangacat-hub-redirect`
(`https://dangacat-hub-redirect.marq-help.workers.dev`), KV `dangacat-hub-clicks`
(`2d0e2d08ac334abcbedf9bc4aa89e573`), binding `CLICKS`, var `DEALS_URL`.
루트 `app.js` 맨 위 `REDIRECT_BASE`가 이 주소를 가리키고 있어 허브의 구매 링크는 모두 Worker를 거칩니다.

```js
const REDIRECT_BASE = 'https://dangacat-hub-redirect.marq-help.workers.dev';
```

Worker를 바꿔 다시 배포할 때는 [`worker/README.md`](./worker/README.md)를 참고하세요.

비워 두면 `affiliate_url`로 바로 이동합니다. Worker는 `deals.json`에 등록된 `slug`만 302 리다이렉트하고
(오픈 리다이렉트 방지), `src`를 `^[a-z0-9_-]{1,32}$`로 정규화한 뒤 KV(`CLICKS`)에
`click:slug:<slug>` · `click:channel:<channel>` · `click:src:<src>` · `click:day:<날짜>` 카운터를 쌓습니다.

### 정적 `/go/:slug?src=` 대체 라우트 (Worker 미배포 시)
워커를 아직 배포하지 않았을 때는 `go/<slug>/index.html`에 같은 슬러그의 정적 리다이렉트 페이지를 둡니다.
GitHub Pages가 `/go/<slug>?src=...` → `/go/<slug>/?src=...`로 넘기면 그 페이지가 `affiliate_url`(쉐어링크)로
즉시 이동시킵니다. 새 딜을 넣을 때 `deals.json`의 `slug`·`affiliate_url`과 똑같이 맞춰 복제하면 됩니다.

---

## 4. 토스쇼핑 쉐어링크 실적·정산 수집 (선택)

[`scripts/fetch_toss_stats.py`](./scripts/fetch_toss_stats.py) — 표준 라이브러리만 사용(Python 3.9+).

1. <https://sharelink.toss.im> → **연동 → API 키 발급**에서 Access Key / Secret Key 발급
   (**신청·심사 없음**. 실적·정산 조회는 키만 있으면 됨. 상품 조회 API 5종만 토스쇼핑 인증 필요)
2. 같은 화면에서 **출발지 IP 등록** — API를 호출하는 서버의 고정 IP (최대 10개, 미등록 시 `SHARELINK_OPENAPI_ACCESS_DENIED`)
3. 실행:

```bash
export TOSS_SHARELINK_CLIENT_ID="Access Key"
export TOSS_SHARELINK_CLIENT_SECRET="Secret Key"

python3 scripts/fetch_toss_stats.py --health                 # 연결·IP 확인
python3 scripts/fetch_toss_stats.py                          # 최근 7일 실적 + 지난달 정산 → data/toss-stats.json
python3 scripts/fetch_toss_stats.py --from 2026-12-01 --to 2026-12-28 --settlement-month 2026-11
```

- `GET /openapi/performance` (기간별 클릭·판매·예상 수익금, 최대 31일씩 자동 분할)
- `GET /openapi/settlements/{YYYY-MM}` (정산 회차별 확정 수익금)
- GitHub Actions로 돌리려면 `.github/workflows/toss-stats.yml`(수동 실행)을 쓰면 됩니다.
  단, **GitHub-hosted 러너는 출발지 IP가 매번 바뀌므로** 고정 IP가 있는 self-hosted 러너/서버에서 실행하거나
  쉐어링크 어드민에 해당 IP를 미리 등록해야 합니다. (그래서 기본은 로컬 실행 권장)

---

## 5. GitHub Pages 설정 (이미 완료)

- Settings → Pages → Source: `Deploy from a branch` · Branch `main` · 폴더 `/ (root)`
- 배포 주소: https://marqhelp-spec.github.io/dangacat-hub/
- `.nojekyll` 포함 — 정적 파일 그대로 서빙

## 폴더 구조

```
dangacat-hub/
├─ index.html                # 단일 페이지 허브
├─ styles.css                # 에디토리얼 영수증 스타일 + 토스 이미지 원본 표시 규칙
├─ app.js                    # deals.json 로드·필터·카드 렌더·REDIRECT_BASE
├─ deals.json                # 상품 데이터 (여기만 고치면 됨)
├─ assets/thumbs/            # 샘플 SVG 썸네일 (4:5 · 1:1 · 3:2 · 16:9)
├─ worker/                   # Cloudflare Worker (index.js · wrangler.toml · README.md)
├─ scripts/
│  ├─ fetch_toss_stats.py    # 토스쇼핑 쉐어링크 실적·정산 수집
│  └─ toss-stats.workflow.yml# GitHub Actions 수동 실행 템플릿
└─ .github/workflows/toss-stats.yml  # 위 템플릿과 동일 (Actions 탭에서 수동 실행)
```
