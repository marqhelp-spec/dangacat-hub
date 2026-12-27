#!/usr/bin/env python3
"""토스쇼핑 쉐어링크 Open API — 실적·정산내역 수집 스크립트

문서: https://sharelink-docs.toss.im/developers/open-api
  · 토큰 발급   POST https://oauth2.cert.toss.im/token (client_credentials)
  · 실적 조회   GET  /openapi/performance?fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD
  · 정산 조회   GET  /openapi/settlements/{YYYY-MM}

준비 (사용자가 한 번만)
  1. 쉐어링크 크리에이터 어드민(https://sharelink.toss.im) → 연동 → API 키 발급
     - Access Key / Secret Key 발급 (신청·심사 없음, 실적·정산 조회는 이 키만 있으면 됨)
     - 출발지 IP 등록: API를 호출하는 서버의 고정 IP (최대 10개). 미등록 시
       SHARELINK_OPENAPI_ACCESS_DENIED 가 옵니다.
  2. 환경변수로 키 전달 (명령행 인자로 시크릿을 넘기지 마세요):
       export TOSS_SHARELINK_CLIENT_ID="Access Key"
       export TOSS_SHARELINK_CLIENT_SECRET="Secret Key"

사용 예
  python3 scripts/fetch_toss_stats.py                # 최근 7일(KST) 실적 + 지난달 정산
  python3 scripts/fetch_toss_stats.py --from 2026-12-01 --to 2026-12-28
  python3 scripts/fetch_toss_stats.py --settlement-month 2026-11 --out data/toss-stats.json
  python3 scripts/fetch_toss_stats.py --health       # 토큰·IP 연결 확인만
  python3 scripts/fetch_toss_stats.py --skip-settlement

출력
  data/toss-stats.json (기본값) — generated_at, period, performance, settlement
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TOKEN_URL = "https://oauth2.cert.toss.im/token"
API_BASE = "https://sharelink.toss.im/openapi"
SCOPE = "sharelink:read"  # 조회만. 링크 발급까지 하려면 "sharelink:read sharelink:write"
KST = ZoneInfo("Asia/Seoul")
MAX_RANGE_DAYS = 31
PAGE_SIZE = 100

PERF_NUMERIC_FIELDS = (
    "soldQuantity",
    "refundedQuantity",
    "salesAmount",
    "discountAmount",
    "netPaymentAmount",
    "expectedCommissionAmount",
    "confirmedCommissionAmount",
)
SETTLE_NUMERIC_FIELDS = (
    "orderProductCount",
    "productAmount",
    "promotionCost",
    "settlementBase",
    "commissionAmount",
)


class TossApiError(RuntimeError):
    def __init__(self, message: str, *, http_status: int | None = None, error_code: str | None = None):
        super().__init__(message)
        self.http_status = http_status
        self.error_code = error_code


def _read_error_body(raw: bytes) -> str:
    if not raw:
        return ""
    text = raw.decode("utf-8", errors="replace")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:500]
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, dict):
        return json.dumps(err, ensure_ascii=False)
    return json.dumps(data, ensure_ascii=False)[:500]


def get_token(client_id: str, client_secret: str, scope: str = SCOPE) -> str:
    body = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": scope,
        }
    ).encode("ascii")
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "dangacat-hub-toss-stats/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        raise TossApiError(
            f"토큰 발급 실패 (HTTP {exc.code}): {_read_error_body(raw)}",
            http_status=exc.code,
        ) from exc
    except urllib.error.URLError as exc:
        raise TossApiError(f"토큰 서버 연결 실패: {exc.reason}") from exc

    token = payload.get("access_token")
    if not token:
        raise TossApiError(f"토큰 응답에 access_token이 없습니다: {payload}")
    return token


def api_get(token: str, path: str, params: dict | None = None) -> dict:
    url = f"{API_BASE}{path}"
    if params:
        filtered = {k: v for k, v in params.items() if v not in (None, "")}
        if filtered:
            url = f"{url}?{urllib.parse.urlencode(filtered)}"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "dangacat-hub-toss-stats/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        raise TossApiError(
            f"{path} 호출 실패 (HTTP {exc.code}): {_read_error_body(raw)}",
            http_status=exc.code,
        ) from exc
    except urllib.error.URLError as exc:
        raise TossApiError(f"쉐어링크 API 연결 실패: {exc.reason}") from exc

    # HTTP 200이어도 resultType이 FAIL이면 실패 (공통 규약)
    if payload.get("resultType") == "SUCCESS":
        success = payload.get("success")
        if not isinstance(success, dict):
            raise TossApiError(f"{path}: success 본문이 비어 있습니다")
        return success

    err = payload.get("error") if isinstance(payload.get("error"), dict) else {}
    error_code = err.get("errorCode")
    reason = err.get("reason") or json.dumps(payload, ensure_ascii=False)[:300]
    hint = ERROR_HINTS.get(error_code or "")
    message = f"{path} 실패 [{error_code or 'UNKNOWN'}] {reason}"
    if hint:
        message += f"\n  → {hint}"
    raise TossApiError(message, error_code=error_code)


ERROR_HINTS = {
    "SHARELINK_OPENAPI_ACCESS_DENIED": (
        "인증 정보가 틀렸거나 출발지 IP가 어드민에 등록되지 않았습니다. "
        "sharelink.toss.im → 연동 → API 키 발급에서 'API를 호출하는 서버의 고정 IP'를 등록하세요 "
        "(내 PC IP가 아니라 호출 서버 IP입니다)."
    ),
    "SHARELINK_OPENAPI_QUOTA_EXCEEDED": "오늘 일 사용 상한을 다 썼습니다. 자정(KST) 이후 다시 실행하세요.",
    "INVALID_ARGUMENT": "요청 값이 올바르지 않습니다. 날짜 형식(YYYY-MM-DD, 최대 31일)과 정산 월(YYYY-MM)을 확인하세요.",
    "SHARELINK_MAINTENANCE_ISSUE_BLOCKED": "쉐어링크 점검 중입니다. 점검 종료 후 다시 실행하세요.",
}


def iter_pages(token: str, path: str, params: dict) -> dict:
    """커서 페이징으로 끝까지 읽어 items를 합칩니다."""
    items: list[dict] = []
    cursor = None
    meta: dict = {}
    while True:
        query = dict(params)
        query["size"] = PAGE_SIZE
        if cursor:
            query["cursor"] = cursor
        page = api_get(token, path, query)
        meta = page
        items.extend(page.get("items") or [])
        if not page.get("hasNext"):
            break
        cursor = page.get("nextCursor")
        if not cursor:
            break
    meta["items"] = items
    return meta


def split_date_ranges(start: date, end: date) -> list[tuple[date, date]]:
    """실적 조회는 1회 최대 31일 — 기간을 나눠 호출."""
    ranges: list[tuple[date, date]] = []
    if end < start:
        raise TossApiError(f"fromDate({start})가 toDate({end})보다 늦습니다")
    cur = start
    while cur <= end:
        chunk_end = min(cur + timedelta(days=MAX_RANGE_DAYS - 1), end)
        ranges.append((cur, chunk_end))
        cur = chunk_end + timedelta(days=1)
    return ranges


def _merge_items(items: list[dict], numeric_fields: tuple[str, ...], time_field: str) -> list[dict]:
    merged: dict[str, dict] = {}
    for item in items:
        key = f"{item.get('productId')}:{item.get('attribution')}"
        if key not in merged:
            merged[key] = dict(item)
            continue
        target = merged[key]
        for field in numeric_fields:
            val = item.get(field)
            if isinstance(val, (int, float)):
                target[field] = (target.get(field) or 0) + val
        for field in ("productName", "thumbnailUrl"):
            if not target.get(field) and item.get(field):
                target[field] = item[field]
        t_old = target.get(time_field)
        t_new = item.get(time_field)
        if t_new and (not t_old or str(t_new) > str(t_old)):
            target[time_field] = t_new
    return sorted(
        merged.values(),
        key=lambda row: row.get("expectedCommissionAmount") or row.get("commissionAmount") or 0,
        reverse=True,
    )


def _agg_time(rows: list[dict], time_field: str) -> str | None:
    values = [str(r[time_field]) for r in rows if r.get(time_field)]
    return max(values) if values else None


def fetch_performance(token: str, start: date, end: date, sub_tag: str | None = None) -> dict:
    strict_start = start
    strict_end = end
    if end < start:
        raise TossApiError("fromDate가 toDate보다 늦습니다")

    all_items: list[dict] = []
    summary = {
        "clickCount": 0,
        "soldQuantity": 0,
        "refundedQuantity": 0,
        "salesAmount": 0,
        "discountAmount": 0,
        "netPaymentAmount": 0,
        "expectedCommissionAmount": 0,
        "confirmedCommissionAmount": 0,
    }
    last_updated = None
    for chunk_start, chunk_end in split_date_ranges(start, end):
        page = iter_pages(
            token,
            "/performance",
            {
                "fromDate": chunk_start.isoformat(),
                "toDate": chunk_end.isoformat(),
                "subTagId": sub_tag,
            },
        )
        chunk_summary = page.get("summary") or {}
        for field in summary:
            val = chunk_summary.get(field)
            if isinstance(val, (int, float)):
                summary[field] += val
        all_items.extend(page.get("items") or [])
        lu = chunk_summary.get("lastUpdatedAt")
        if lu and (not last_updated or str(lu) > str(last_updated)):
            last_updated = lu

    items = _merge_items(all_items, PERF_NUMERIC_FIELDS, "lastUpdatedAt") if all_items else []
    summary["lastUpdatedAt"] = last_updated
    # clickCount는 상품별 값이 없으므로 합계만 의미 있음
    return {
        "fromDate": strict_start.isoformat(),
        "toDate": strict_end.isoformat(),
        "subTagId": sub_tag,
        "summary": summary,
        "items": items,
    }


def fetch_settlement(token: str, month: str, sub_tag: str | None = None) -> dict:
    page = iter_pages(
        token,
        f"/settlements/{urllib.parse.quote(month, safe='')}",
        {"subTagId": sub_tag},
    )
    all_items = page.get("items") or []
    summary = page.get("summary") or {}
    items = _merge_items(all_items, SETTLE_NUMERIC_FIELDS, "latestConfirmedAt") if all_items else []
    return {
        "settlementMonth": month,
        "subTagId": sub_tag,
        "summary": summary,
        "items": items,
    }


def previous_month(day: date) -> str:
    first = day.replace(day=1)
    prev = first - timedelta(days=1)
    return prev.strftime("%Y-%m")


def _warn(msg: str) -> None:
    print(f"⚠️  {msg}", file=sys.stderr)


def print_summary(result: dict) -> None:
    perf = result.get("performance")
    if perf:
        s = perf["summary"]
        print(
            f"[실적 {perf['fromDate']} ~ {perf['toDate']}] "
            f"클릭 {s.get('clickCount', 0):,} · 판매 {s.get('soldQuantity', 0):,}개 · "
            f"실결제 {s.get('netPaymentAmount', 0):,}원 · "
            f"예상 수수료 {s.get('expectedCommissionAmount', 0):,}원 · "
            f"확정 수수료 {s.get('confirmedCommissionAmount', 0):,}원"
        )
        for row in perf["items"][:5]:
            print(
                f"  - {row.get('productName') or row.get('productId')} "
                f"({row.get('attribution', '?')}): "
                f"예상 {row.get('expectedCommissionAmount', 0):,}원 · "
                f"확정 {row.get('confirmedCommissionAmount', 0):,}원"
            )
    settle = result.get("settlement")
    if settle:
        s = settle["summary"]
        print(
            f"[정산 {settle['settlementMonth']}] "
            f"구매확정 {s.get('orderProductCount', 0):,}건 · "
            f"실결제 {s.get('settlementBase', 0):,}원 · "
            f"확정 수수료 {s.get('commissionAmount', 0):,}원 (원천징수 전)"
        )


def main(argv: list[str] | None = None) -> int:
    today_kst = datetime.now(KST).date()
    parser = argparse.ArgumentParser(
        description="토스쇼핑 쉐어링크 Open API 실적·정산 수집",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--from", dest="from_date", default=(today_kst - timedelta(days=6)).isoformat(),
                        help="실적 시작일 YYYY-MM-DD (기본: 7일 전, KST)")
    parser.add_argument("--to", dest="to_date", default=today_kst.isoformat(),
                        help="실적 종료일 YYYY-MM-DD (기본: 오늘, KST)")
    parser.add_argument("--settlement-month", default=previous_month(today_kst),
                        help="정산 회차 YYYY-MM (기본: 지난달)")
    parser.add_argument("--skip-settlement", action="store_true", help="정산내역 조회 생략")
    parser.add_argument("--sub-tag", default=os.environ.get("TOSS_SHARELINK_SUBTAG_ID") or None,
                        help="특정 subTagId만 조회 (선택)")
    parser.add_argument("--out", default="data/toss-stats.json", help="출력 JSON 경로")
    parser.add_argument("--health", action="store_true", help="토큰 발급 + /health 연결 확인만")
    args = parser.parse_args(argv)

    client_id = os.environ.get("TOSS_SHARELINK_CLIENT_ID") or os.environ.get("TOSS_SHARELINK_ACCESS_KEY")
    client_secret = os.environ.get("TOSS_SHARELINK_CLIENT_SECRET") or os.environ.get("TOSS_SHARELINK_SECRET_KEY")
    if not client_id or not client_secret:
        _warn("환경변수 TOSS_SHARELINK_CLIENT_ID / TOSS_SHARELINK_CLIENT_SECRET 이 필요합니다.")
        _warn("쉐어링크 크리에이터 어드민(https://sharelink.toss.im → 연동 → API 키 발급)에서 Access Key / Secret Key를 발급해 넣어 주세요.")
        return 2

    try:
        token = get_token(client_id, client_secret)
        if args.health:
            health = api_get(token, "/health")
            print("✅ 연결 성공:", json.dumps(health, ensure_ascii=False))
            print("   (토큰 발급 + 출발지 IP 등록 + 인증 모두 OK)")
            return 0

        try:
            start = date.fromisoformat(args.from_date)
            end = date.fromisoformat(args.to_date)
        except ValueError as exc:
            raise TossApiError(f"날짜 형식이 YYYY-MM-DD가 아닙니다: {exc}") from exc
        if end < start:
            raise TossApiError("--from 날짜가 --to 날짜보다 늦습니다")
        if (end - start).days + 1 > 366:
            raise TossApiError("한 번에 최대 366일까지만 조회할 수 있습니다")

        result: dict = {
            "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
            "source": "toss-sharelink-openapi",
            "period": {"from": start.isoformat(), "to": end.isoformat()},
        }
        result["performance"] = fetch_performance(token, start, end, args.sub_tag)

        if not args.skip_settlement and args.settlement_month:
            if len(args.settlement_month) != 7 or args.settlement_month[4] != "-":
                raise TossApiError("--settlement-month 형식은 YYYY-MM 입니다")
            result["settlement"] = fetch_settlement(token, args.settlement_month, args.sub_tag)

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print_summary(result)
        print(f"저장: {out_path}")
        return 0
    except TossApiError as exc:
        _warn(str(exc))
        if exc.http_status in (401, 403):
            _warn("토큰이 만료됐거나 스코프가 부족합니다. 키·스코프(sharelink:read)를 확인하세요.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
