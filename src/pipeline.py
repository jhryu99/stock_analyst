from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .agents import agent3_curate, agent4_verify, agent5_write_report
from .collectors import collect_broker_reports, collect_dart, collect_news
from .config import ROOT, load_config
from .gemini_client import GeminiError
from .market import collect_market


def _public_record(row: dict, max_text: int = 320) -> dict:
    # The full extracted report/disclosure text is only sent to the model, never republished.
    allowed = ("id", "kind", "title", "url", "publisher", "published_at", "text", "source_type")
    result = {k: row.get(k, "") for k in allowed}
    result["text"] = str(result.get("text", ""))[:max_text]
    return result


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def run() -> int:
    cfg = load_config()
    tz = ZoneInfo(cfg.get("timezone", "Asia/Seoul"))
    now = datetime.now(tz)
    statuses: list[dict] = []
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("agent0")
    site_data = ROOT / "site" / "data"

    # Agent 0: orchestration, run-state monitoring and failure policy.
    log.info("Agent 0: starting daily pipeline")
    try:
        news = collect_news(cfg)
        filings = collect_dart(cfg)
        reports = collect_broker_reports(cfg)
        market = collect_market(cfg)
        all_items = news + filings + reports
        statuses.extend([
            {"agent": "Agent 1 · 뉴스/공시", "status": "success" if news or filings else "partial",
             "collected": len(news) + len(filings), "detail": f"뉴스 {len(news)}건 / 공시 {len(filings)}건"},
            {"agent": "Agent 2 · 증권사 리포트", "status": "success" if reports else "partial",
             "collected": len(reports), "detail": "공개 RSS/PDF에서 확인된 항목만 수집" if reports else "설정된 공개 리포트 RSS가 없거나 신규 자료가 없습니다."},
            {"agent": "Market Data", "status": "success" if market.get("quotes") else "partial",
             "collected": len(market.get("quotes", [])), "detail": f"지수·환율·원자재 {len(market.get('quotes', []))}개 / 관심종목 {len(market.get('watchlist', []))}개"},
        ])

        curated = {"market_summary": "AI 분석을 실행하지 않았습니다.", "claims": [], "data_gaps": []}
        verification = {"verifications": [], "verified_count": 0, "review_count": 0, "conflict_count": 0}
        report = {
            "headline": "AI 분석 미실행",
            "executive_summary": "GEMINI_API_KEY 설정 후 수동 실행 또는 예약 실행을 진행하십시오.",
            "market_overview": "시장 데이터만 표시합니다.", "key_themes": [], "macro_watch": [],
            "watchlist_notes": [], "risk_checklist": [], "next_session_plan": [],
            "limitations": "Gemini API 키가 설정되지 않았습니다.",
        }

        if os.getenv("GEMINI_API_KEY", "").strip():
            try:
                curated = agent3_curate(all_items, market, cfg)
                statuses.append({"agent": "Agent 3 · 정보 정리", "status": "success",
                                 "collected": len(curated.get("claims", [])), "detail": "중복 통합 및 주장 구조화 완료"})
                verification = agent4_verify(curated, all_items)
                statuses.append({"agent": "Agent 4 · 사실 검증", "status": "success",
                                 "collected": verification.get("verified_count", 0),
                                 "detail": f"검증 {verification.get('verified_count', 0)} / 보류 {verification.get('review_count', 0)} / 충돌 {verification.get('conflict_count', 0)}"})
                report = agent5_write_report(curated, verification, market, all_items)
                statuses.append({"agent": "Agent 5 · 리포트 생성", "status": "success",
                                 "collected": 1, "detail": "검증 완료 주장 중심 리포트 생성"})
            except GeminiError as exc:
                log.exception("Gemini agent failed")
                statuses.append({"agent": "Agent 3~5 · Gemini", "status": "failed",
                                 "collected": 0, "detail": str(exc)[:350]})
                report["limitations"] = f"AI 분석에 실패했습니다. 원천 데이터만 표시합니다. 오류: {str(exc)[:250]}"
        else:
            statuses.append({"agent": "Agent 3~5 · Gemini", "status": "skipped",
                             "collected": 0, "detail": "GEMINI_API_KEY 미설정"})

        # Agent 6: publish only structured summaries and source links, never API keys or full PDFs.
        source_rows = []
        for row in all_items:
            source_rows.append({k: row.get(k, "") for k in
                                ("id", "kind", "title", "url", "publisher", "published_at", "text", "source_type")})
        payload = {
            "generated_at": now.isoformat(),
            "date": now.strftime("%Y-%m-%d"),
            "timezone": cfg.get("timezone", "Asia/Seoul"),
            "site_title": cfg.get("site_title", "PERSONAL MARKET INTELLIGENCE"),
            "report": report,
            "curation": {"market_summary": curated.get("market_summary", ""), "data_gaps": curated.get("data_gaps", [])},
            "verification": verification,
            "market": market,
            "news": [_public_record(x, 260) for x in news[:int(cfg.get("pipeline", {}).get("max_news_display", 12))]],
            "filings": [_public_record(x, 320) for x in filings[:int(cfg.get("pipeline", {}).get("max_filings_display", 10))]],
            "broker_reports": [_public_record(x, 260) for x in reports[:int(cfg.get("pipeline", {}).get("max_reports_display", 8))]],
            "sources": [{k: x.get(k, "") for k in ("id", "kind", "title", "url", "publisher", "published_at", "source_type")} for x in source_rows],
            "agent_status": statuses + [{"agent": "Agent 6 · 웹 게시", "status": "success", "collected": 1, "detail": "latest.json 생성 완료"}],
            "disclaimer": "본 자료는 공개 정보의 자동 수집·AI 요약물이며 투자자문이 아닙니다. 시세 지연·누락, 원문 오류, AI 해석 오류가 있을 수 있으므로 투자 판단 전 원문과 공식 자료를 확인하십시오.",
        }
        _write_json(site_data / "latest.json", payload)
        _write_json(site_data / "pipeline_status.json", {
            "updated_at": now.isoformat(), "status": "success", "agents": payload["agent_status"]})
        log.info("Agent 6: published JSON payload (%d sources)", len(source_rows))
        return 0
    except Exception as exc:
        log.exception("Agent 0: fatal pipeline error")
        _write_json(site_data / "pipeline_status.json", {
            "updated_at": now.isoformat(), "status": "failed", "error": str(exc)[:500], "agents": statuses})
        return 1


if __name__ == "__main__":
    sys.exit(run())
