# Cloudflare Worker — `/go/:slug?src=` 클릭 계측 리다이렉트

`deals.json`에 등록된 `slug`만 302 리다이렉트하고, KV에 클릭 수를 쌓는 무료 Worker입니다.
(오픈 리다이렉트 방지 + `src` 정규화 포함)

> **배포 완료 (2027-01-02)** — Worker `dangacat-hub-redirect` · `https://dangacat-hub-redirect.marq-help.workers.dev`
> · KV `dangacat-hub-clicks` (`2d0e2d08ac334abcbedf9bc4aa89e573`) · binding `CLICKS` · var `DEALS_URL`
> · `wrangler.toml`에 KV ID 반영됨 · `app.js`의 `REDIRECT_BASE` 연결됨.
> 아래 3단계는 새로 배포하거나 설정을 옮길 때의 안내입니다.

- 입력: `GET https://<worker-domain>/go/<slug>?src=hub`
- 검증: `slug`는 `^[a-z0-9][a-z0-9-]{0,63}$` 이면서 `deals.json`에 존재해야 함
- `src`: `^[a-z0-9_-]{1,32}$`만 허용, 그 외는 `unknown`
- `affiliate_url`이 `http(s)://`가 아니면(샘플 카드) 404 `NO_AFFILIATE_URL`
- KV(`CLICKS`) 카운터 키
  - `click:slug:<slug>`
  - `click:channel:<channel>`
  - `click:src:<src>`
  - `click:day:<YYYY-MM-DD>` (UTC)
  - `click:slug:<slug>:src:<src>`
  - `click:slug:<slug>:day:<YYYY-MM-DD>`

> Cloudflare 무료 플랜: Workers 10만 요청/일, KV 읽기 10만/일 · 쓰기 1,000/일. 클릭 수가 하루 1,000을 넘으면 KV 쓰기 한도에 걸리니, 그때는 Workers Analytics 또는 D1/로그로 옮기면 됩니다.

---

## 사용자용 배포 3단계 (무료, 약 5분)

### 1단계 — KV namespace 만들기
1. <https://dash.cloudflare.com> 로그인 → 왼쪽 **Storage & Databases → KV** → **Create a namespace**
2. 이름: `dangacat-hub-clicks` → 생성 후 화면에 뜨는 **Namespace ID** 복사
3. 이 폴더의 `wrangler.toml`에 그 **Namespace ID**를 적습니다. (현재 `2d0e2d08ac334abcbedf9bc4aa89e573`로 반영됨)

### 2단계 — Worker 배포
터미널에서 이 `worker/` 폴더로 이동해:

```bash
npx wrangler login      # 브라우저에서 Cloudflare 계정 승인 (처음 한 번)
npx wrangler deploy     # 배포 → https://dangacat-hub-redirect.<내서브도메인>.workers.dev 출력
```

- `npx wrangler deploy`가 출력한 **workers.dev 주소**를 복사합니다.
- (대시보드에서 붙여넣기로 배포하고 싶다면: Workers & Pages → Create → Worker → `index.js` 내용 붙여넣기 → Settings → Variables에서 KV binding `CLICKS`를 1단계 namespace에 연결 → Deploy)

### 3단계 — 사이트에 Worker 주소 연결
1. 루트의 `app.js` 맨 위 `REDIRECT_BASE` 를 Worker 주소로 바꿉니다:
   ```js
   const REDIRECT_BASE = 'https://dangacat-hub-redirect.내서브도메인.workers.dev';
   ```
2. 커밋·푸시 → GitHub Pages에 반영(1분 내)
3. 확인:
   ```bash
   curl -I "https://dangacat-hub-redirect.내서브도메인.workers.dev/go/crenex-mybidet-46-count-12pack?src=hub"
   # → HTTP/2 302, location: https://link.coupang.com/a/jJhERtC36O
   curl -I "https://dangacat-hub-redirect.내서브도메인.workers.dev/go/does-not-exist?src=hub"
   # → HTTP/2 404  (등록되지 않은 slug는 리다이렉트하지 않음)
   ```

`REDIRECT_BASE` 를 비워 두면 사이트는 `deals.json`의 `affiliate_url` 로 바로 링크합니다. (클릭 계측 없음)

---

## 클릭 수 확인하기

Cloudflare 대시보드 → **Storage & Databases → KV → dangacat-hub-clicks → View** 에서 키별 값을 볼 수 있습니다.
로컬에서 읽으려면:

```bash
npx wrangler kv key get --binding CLICKS "click:slug:crenex-mybidet-46-count-12pack"
npx wrangler kv key get --binding CLICKS "click:channel:coupang"
```
