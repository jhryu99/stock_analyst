from __future__ import annotations

import json
import logging
import os
from collections import defaultdict
from typing import Any

from .gemini_client import generate_json

log = logging.getLogger(__name__)


def _evidence_pack(items: list[dict], cfg: dict) -> list[dict]:
    cap = int(cfg.get("pipeline", {}).get("max_text_chars_per_item", 1800))
    max_items = int(cfg.get("pipeline", {}).get("max_evidence_items", 55))
    ordered = sorted(items, key=lambda x: x.get("published_at", ""), reverse=True)[:max_items]
    return [{k: str(row.get(k, ""))[:cap] for k in
             ("id", "kind", "title", "url", "publisher", "published_at", "text", "source_type")}
            for row in ordered]


def agent3_curate(items: list[dict], market: dict, cfg: dict) -> dict:
    evidence = _evidence_pack(items, cfg)
    system = """당신은 금융 리서치 데이터 정리 에이전트입니다. 입력 자료만 근거로 씁니다.
자료에 없는 수치·날짜·인과관계를 만들어내지 마세요. 출처 간 중복을 합치고, 모순은 모순으로 표시합니다.
원문이 불충분하면 추정으로 채우지 말고 확인 필요로 표시합니다. 한국어로 작성하고 JSON만 반환합니다."""
    prompt = f"""다음 원천자료와 시장 시세를 정리하십시오.
각 핵심 주장(claim)은 반드시 evidence_ids에 입력자료의 id를 포함하고, 입력자료에 없는 출처 ID를 만들면 안 됩니다.
회사 실적, 정책, 금리, 환율, 가격, 목표주가, 전망치 등 수치가 포함된 문장은 단위와 기준일을 보존하십시오.
반드시 아래 JSON 스키마를 따르십시오.
{{"market_summary":"문자열", "claims":[{{"id":"C1", "statement":"검토할 단일 사실 주장", "evidence_ids":["자료id"], "importance":"high|medium|low", "claim_type":"fact|interpretation|forecast", "notes":"보완/상충 여부"}}], "data_gaps":["확인되지 않은 사항"]}}
최대 {cfg.get('pipeline', {}).get('max_claims', 25)}개 주장만 만드십시오.
시장데이터: {json.dumps(market, ensure_ascii=False)[:7000]}
원천자료: {json.dumps(evidence, ensure_ascii=False)[:48000]}"""
    return generate_json(system, prompt, temperature=0.1)


def agent4_verify(curated: dict, items: list[dict]) -> dict:
    source_map = {x["id"]: x for x in items}
    claims = curated.get("claims", [])
    system = """당신은 독립적인 사실 검증 에이전트입니다. 주장마다 실제로 제공된 자료만 확인하십시오.
자료의 제목만으로 본문 내용을 단정하지 마십시오. 원문 요약이 주장과 직접 관련 있는지 평가하십시오.
자료 사이에 숫자·날짜·방향이 충돌하면 conflict로 표시하십시오. 검증 근거가 부족하면 review_required입니다.
'검증 완료'를 남발하지 말고 JSON만 반환하십시오."""
    pack = []
    for claim in claims:
        ids = [sid for sid in claim.get("evidence_ids", []) if sid in source_map]
        pack.append({"claim": claim, "evidence": [source_map[sid] for sid in ids]})
    prompt = f"""각 주장을 검증하십시오. status는 verified, review_required, conflict 중 하나입니다.
verified는 증거가 주장을 직접 뒷받침할 때만 사용하십시오. 수정이 필요하면 corrected_statement를 제안하되, 근거가 없으면 빈 문자열로 둡니다.
반드시 JSON: {{"verifications":[{{"claim_id":"C1", "status":"verified|review_required|conflict", "reason":"근거", "corrected_statement":"", "evidence_ids":["실제 자료 id"]}}]}}
입력자료: {json.dumps(pack, ensure_ascii=False)[:48000]}"""
    model_result = generate_json(system, prompt, temperature=0.0, model_override=os.getenv("GEMINI_VERIFY_MODEL") or None)
    model_checks = {v.get("claim_id"): v for v in model_result.get("verifications", [])}

    # Deterministic gate: model agreement is not enough. Verified facts need either
    # one primary filing source or two distinct publishers. Otherwise downgrade.
    final_checks = []
    for claim in claims:
        check = model_checks.get(claim.get("id"), {})
        evidence_ids = [sid for sid in check.get("evidence_ids", []) if sid in source_map]
        used = [source_map[sid] for sid in evidence_ids]
        distinct_publishers = {x.get("publisher", "") for x in used if x.get("publisher")}
        has_primary = any(x.get("source_type") == "primary" for x in used)
        status = check.get("status", "review_required")
        if status not in {"verified", "review_required", "conflict"}:
            status = "review_required"
        if status == "verified" and not (has_primary or len(distinct_publishers) >= 2):
            status = "review_required"
        if not used:
            status = "review_required"
        final_checks.append({
            "claim_id": claim.get("id"),
            "statement": check.get("corrected_statement") or claim.get("statement", ""),
            "original_statement": claim.get("statement", ""),
            "status": status,
            "reason": check.get("reason", "검증 근거가 충분하지 않습니다."),
            "evidence_ids": evidence_ids,
            "importance": claim.get("importance", "medium"),
            "claim_type": claim.get("claim_type", "fact"),
        })
    return {"verifications": final_checks,
            "verified_count": sum(x["status"] == "verified" for x in final_checks),
            "review_count": sum(x["status"] == "review_required" for x in final_checks),
            "conflict_count": sum(x["status"] == "conflict" for x in final_checks)}


def agent5_write_report(curated: dict, verified: dict, market: dict, items: list[dict]) -> dict:
    source_map = {x["id"]: x for x in items}
    verified_claims = [x for x in verified.get("verifications", []) if x["status"] == "verified"]
    review_claims = [x for x in verified.get("verifications", []) if x["status"] != "verified"]
    system = """당신은 개인 투자자를 위한 일일 시장전략 리포트 작성 에이전트입니다.
확정 사실은 verified_facts에 있는 주장만 사용합니다. 검증 보류/충돌 주장은 사실처럼 쓰지 말고 별도 확인 사항으로 표시합니다.
시장 데이터가 불완전하면 불완전하다고 밝힙니다. 투자 권유나 수익 보장은 하지 않습니다.
사실과 해석·시나리오를 구분하고, 해석 문장에는 근거 claim_id를 포함합니다. 한국어 JSON만 반환합니다."""
    prompt = f"""다음 재료를 이용해 오늘의 투자 리포트를 만드십시오.
JSON 스키마:
{{"headline":"한 문장 헤드라인", "executive_summary":"핵심 요약 3~5문장", "market_overview":"글로벌/국내 시장 요약", "key_themes":[{{"title":"테마", "analysis":"해석", "claim_ids":["C1"], "watch_points":["점검 항목"]}}], "macro_watch":[{{"item":"변수", "why_it_matters":"영향", "direction":"positive|negative|neutral|uncertain"}}], "watchlist_notes":[{{"name":"종목", "view":"관찰 포인트", "claim_ids":["C1"]}}], "risk_checklist":["리스크"], "next_session_plan":["다음 거래일 확인사항"], "limitations":"자료의 한계와 유의사항"}}
검증된 주장: {json.dumps(verified_claims, ensure_ascii=False)[:28000]}
검증 보류/충돌: {json.dumps(review_claims, ensure_ascii=False)[:10000]}
시장 데이터: {json.dumps(market, ensure_ascii=False)[:9000]}
정리 에이전트 요약: {curated.get('market_summary', '')}"""
    return generate_json(system, prompt, temperature=0.25)
