"""
AI Insights & Chat — powered by Google Gemini
Endpoints:
  GET  /stores/{store_id}/ai/insights  — structured 3-insight analysis + priority action
  POST /stores/{store_id}/ai/chat      — natural language Q&A with live store data context

Model fallback order (free tier friendly):
  1. gemini-2.0-flash-lite  (highest free RPM)
  2. gemini-1.5-flash-8b    (generous free quota)
  3. gemini-1.5-flash       (last resort)
"""

import os
import re
import json
import time
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.database import get_db, get_target_date

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stores/{store_id}/ai", tags=["AI Insights"])

# ── Model fallback chain — verified available on v1beta API ─────────────────
MODELS = [
    "gemini-2.0-flash",          # Primary (best quality)
    "gemini-2.0-flash-lite",     # Lighter, higher free RPM
    "gemini-3-flash",          # Reliable fallback
    "gemini-3-flash-preview",            # Last resort
]

# ── Client singleton ──────────────────────────────────────────────────────────
_gemini_client = None

def _get_client():
    global _gemini_client
    if _gemini_client is not None:
        return _gemini_client

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "GEMINI_API_KEY not configured",
                "hint": "Set the GEMINI_API_KEY environment variable. Get a free key at https://aistudio.google.com"
            }
        )

    try:
        from google import genai
        _gemini_client = genai.Client(api_key=api_key)
        return _gemini_client
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail={"error": "google-genai package not installed", "hint": "Run: pip install google-genai"}
        )


# ── Rate-limit aware Gemini caller with model fallback ────────────────────────

def _extract_retry_delay(error_str: str) -> int:
    """Parse retryDelay seconds from a 429 error string."""
    match = re.search(r"retryDelay.*?(\d+)s", error_str)
    if match:
        return int(match.group(1))
    match = re.search(r"retry in (\d+)", error_str, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return 60  # sensible default


def _call_gemini_with_fallback(client, prompt: str) -> tuple[str, str]:
    """
    Try each model in MODELS order.
    Returns (response_text, model_used).
    Raises HTTPException(429) with retry_after if ALL models are exhausted.
    """
    last_retry_after = 60
    last_error = ""

    for model in MODELS:
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt
            )
            logger.info(f"Gemini success with model: {model}")
            return response.text.strip(), model

        except Exception as e:
            err = str(e)
            logger.warning(f"Model {model} failed: {err[:120]}")

            if "429" in err or "RESOURCE_EXHAUSTED" in err:
                last_retry_after = _extract_retry_delay(err)
                last_error = err
                continue  # Rate limited — try next model

            if "404" in err or "NOT_FOUND" in err:
                last_error = err
                continue  # Model not available — try next model

            # Any other error (auth failure, bad request, etc.) — raise immediately
            raise HTTPException(status_code=502, detail=f"Gemini API error ({model}): {err[:300]}")

    # All models exhausted
    raise HTTPException(
        status_code=429,
        detail={
            "error": "All Gemini models rate-limited",
            "retry_after_seconds": last_retry_after,
            "hint": (
                f"All free-tier models ({', '.join(MODELS)}) are quota-exhausted. "
                f"Please retry in {last_retry_after}s, or enable billing at https://console.cloud.google.com"
            )
        }
    )


# ── Store context aggregator ──────────────────────────────────────────────────

async def _gather_store_context(store_id: str, db) -> dict:
    """Pull all relevant store metrics into a single dict for the prompt."""
    target_date = await get_target_date(db, store_id, None)

    cur = await db.execute(
        "SELECT COUNT(DISTINCT visitor_id) as c FROM events "
        "WHERE store_id=? AND event_type='ENTRY' AND is_staff=0 AND date(timestamp)=?",
        (store_id, target_date)
    )
    unique_visitors = (await cur.fetchone())["c"] or 0

    cur = await db.execute(
        "SELECT COUNT(*) as c FROM pos_transactions WHERE store_id=? AND date(timestamp)=?",
        (store_id, target_date)
    )
    tx_count = (await cur.fetchone())["c"] or 0
    conversion_rate = round((tx_count / unique_visitors) if unique_visitors else 0.0, 4)

    cur = await db.execute(
        "SELECT queue_depth FROM events WHERE store_id=? AND event_type='BILLING_QUEUE_JOIN' "
        "AND date(timestamp)=? ORDER BY timestamp DESC LIMIT 1",
        (store_id, target_date)
    )
    row = await cur.fetchone()
    queue_depth = row["queue_depth"] if row else 0

    cur = await db.execute(
        "SELECT SUM(CASE WHEN event_type='BILLING_QUEUE_JOIN' THEN 1 ELSE 0 END) as joins, "
        "SUM(CASE WHEN event_type='BILLING_QUEUE_ABANDON' THEN 1 ELSE 0 END) as abandons "
        "FROM events WHERE store_id=? AND date(timestamp)=?",
        (store_id, target_date)
    )
    row = await cur.fetchone()
    joins = row["joins"] or 0
    abandons = row["abandons"] or 0
    abandonment_rate = round((abandons / joins) if joins else 0.0, 4)

    cur = await db.execute(
        "SELECT COUNT(DISTINCT visitor_id) as c FROM events "
        "WHERE store_id=? AND event_type IN ('ZONE_ENTER','ZONE_DWELL') AND is_staff=0 AND date(timestamp)=?",
        (store_id, target_date)
    )
    zone_visits = (await cur.fetchone())["c"] or 0

    cur = await db.execute(
        "SELECT COUNT(DISTINCT visitor_id) as c FROM events "
        "WHERE store_id=? AND event_type='BILLING_QUEUE_JOIN' AND is_staff=0 AND date(timestamp)=?",
        (store_id, target_date)
    )
    billing_queues = (await cur.fetchone())["c"] or 0

    cur = await db.execute(
        "SELECT zone_id, AVG(dwell_ms) as avg_dwell FROM events "
        "WHERE store_id=? AND event_type IN ('ZONE_DWELL','ZONE_EXIT') AND zone_id IS NOT NULL "
        "AND is_staff=0 AND date(timestamp)=? GROUP BY zone_id ORDER BY avg_dwell DESC",
        (store_id, target_date)
    )
    zone_rows = await cur.fetchall()
    zone_dwells = {r["zone_id"]: round(r["avg_dwell"] / 1000, 1) for r in zone_rows}

    cur = await db.execute(
        "SELECT event_type, zone_id, queue_depth FROM events "
        "WHERE store_id=? ORDER BY timestamp DESC LIMIT 50",
        (store_id,)
    )
    recent_events = [dict(r) for r in (await cur.fetchall())]
    anomaly_hints = []
    for ev in recent_events:
        if ev.get("queue_depth") and ev["queue_depth"] > 5:
            anomaly_hints.append(f"Queue spike: depth={ev['queue_depth']}")
            break

    return {
        "store_id": store_id,
        "date": target_date,
        "unique_visitors": unique_visitors,
        "pos_transactions": tx_count,
        "conversion_rate_pct": round(conversion_rate * 100, 2),
        "queue_depth": queue_depth,
        "queue_abandonment_rate_pct": round(abandonment_rate * 100, 2),
        "funnel": {
            "entry": unique_visitors,
            "zone_visits": zone_visits,
            "billing_queue": billing_queues,
            "purchases": tx_count
        },
        "avg_dwell_per_zone_seconds": zone_dwells,
        "anomaly_hints": anomaly_hints
    }


# ── Request Models ────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/insights", summary="AI-powered store analysis (Gemini)")
async def get_ai_insights(store_id: str):
    client = _get_client()

    async with await get_db() as db:
        ctx = await _gather_store_context(store_id, db)

    prompt = f"""You are a senior retail operations analyst reviewing real-time store data.

Store Data (JSON):
{json.dumps(ctx, indent=2)}

Based on this data, respond with ONLY valid JSON in this exact format (no markdown, no code blocks):
{{
  "insights": [
    {{
      "title": "Short insight title (max 8 words)",
      "detail": "2-3 sentence explanation with specific numbers from the data",
      "severity": "info|warn|critical"
    }},
    {{
      "title": "...",
      "detail": "...",
      "severity": "..."
    }},
    {{
      "title": "...",
      "detail": "...",
      "severity": "..."
    }}
  ],
  "priority_action": "One concrete, specific action the store manager should take RIGHT NOW (1-2 sentences)"
}}

Rules:
- Use actual numbers from the data
- Be specific and actionable, not generic
- severity must be exactly one of: info, warn, critical
- If conversion_rate_pct < 15%, that's a critical concern
- If queue_depth > 5 or abandonment_rate > 30%, flag as warn or critical
- Respond with raw JSON only, no other text"""

    raw, model_used = _call_gemini_with_fallback(client, prompt)

    try:
        # Strip any accidental markdown code fences
        raw = re.sub(r"^```(?:json)?", "", raw.strip()).rstrip("```").strip()
        result = json.loads(raw)
        result["store_id"] = store_id
        result["data_date"] = ctx["date"]
        result["model_used"] = model_used
        result["context_summary"] = {
            "visitors": ctx["unique_visitors"],
            "conversion_pct": ctx["conversion_rate_pct"],
            "queue_depth": ctx["queue_depth"]
        }
        return result
    except json.JSONDecodeError as e:
        logger.warning(f"Gemini returned non-JSON: {e}. Raw: {raw[:200]}")
        return {
            "store_id": store_id,
            "data_date": ctx["date"],
            "model_used": model_used,
            "insights": [{"title": "AI Analysis", "detail": raw, "severity": "info"}],
            "priority_action": "Review the analysis above for actionable steps.",
            "context_summary": {}
        }


@router.post("/chat", summary="Natural language Q&A with store context (Gemini)")
async def ai_chat(store_id: str, body: ChatRequest):
    client = _get_client()

    if not body.question or not body.question.strip():
        raise HTTPException(status_code=400, detail="question cannot be empty")

    async with await get_db() as db:
        ctx = await _gather_store_context(store_id, db)

    prompt = f"""You are an AI assistant for retail store managers, built into the APEX Store Intelligence dashboard.

Current store data for {store_id} (date: {ctx['date']}):
- Unique visitors: {ctx['unique_visitors']}
- POS transactions: {ctx['pos_transactions']}
- Conversion rate: {ctx['conversion_rate_pct']}%
- Queue depth: {ctx['queue_depth']}
- Queue abandonment: {ctx['queue_abandonment_rate_pct']}%
- Funnel: {json.dumps(ctx['funnel'])}
- Zone dwell times (seconds): {json.dumps(ctx['avg_dwell_per_zone_seconds'])}
- Active anomalies: {ctx['anomaly_hints'] or 'None detected'}

Manager's question: {body.question.strip()}

Answer in 2-4 sentences. Be specific, use numbers from the data, and give practical advice.
Do not use markdown formatting — plain text only."""

    answer, model_used = _call_gemini_with_fallback(client, prompt)

    return {
        "store_id": store_id,
        "question": body.question.strip(),
        "answer": answer,
        "model_used": model_used,
        "data_date": ctx["date"]
    }
