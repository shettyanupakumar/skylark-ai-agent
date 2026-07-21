"""
The "tools" layer: functions the Claude agent can call to actually get
grounded answers, instead of guessing. Each tool fetches LIVE from
monday.com (never from the CSVs) and returns cleaned, structured data
plus a data-quality summary.

A lightweight in-process cache avoids hammering the monday.com API on
every single agent turn within one conversation (monday.com API is rate
limited). Cache is time-boxed, not persistent across process restarts.
"""

import json
import os
import time

from monday_client import MondayClient
from data_cleaning import clean_dataset


def _jsonable(obj):
    """Round-trips a value through JSON so date objects, etc. become plain
    strings - required because the GROQ SDK's automatic function calling
    needs tool return values to be directly JSON-serializable."""
    return json.loads(json.dumps(obj, default=str))

CACHE_TTL_SECONDS = 120
_cache: dict[str, tuple[float, list[dict], dict]] = {}


def _get_client() -> MondayClient:
    return MondayClient()


def _get_board_data(board_env_var: str, row_type: str) -> tuple[list[dict], dict]:
    board_id = os.environ.get(board_env_var)
    if not board_id:
        raise RuntimeError(
            f"{board_env_var} is not set. Add your monday.com board ID to .env "
            f"(see README for how to find it)."
        )

    now = time.time()
    if board_id in _cache:
        ts, rows, report = _cache[board_id]
        if now - ts < CACHE_TTL_SECONDS:
            return rows, report

    client = _get_client()
    raw_rows = client.fetch_board_items(board_id)
    cleaned_rows, report = clean_dataset(raw_rows, row_type)
    _cache[board_id] = (now, cleaned_rows, report)
    return cleaned_rows, report


def get_deals(sector: str | None = None, deal_status: str | None = None) -> dict:
    """Fetch cleaned Deal Funnel rows, live from monday.com, optionally filtered."""
    rows, report = _get_board_data("MONDAY_DEALS_BOARD_ID", "deals")
    if sector:
        rows = [r for r in rows if r["sector"].lower() == sector.lower()]
    if deal_status:
        rows = [r for r in rows if (r["deal_status"] or "").lower() == deal_status.lower()]
    return _jsonable({"rows": rows, "quality_report": report, "row_count": len(rows)})


def get_work_orders(sector: str | None = None, execution_status: str | None = None) -> dict:
    """Fetch cleaned Work Order Tracker rows, live from monday.com, optionally filtered."""
    rows, report = _get_board_data("MONDAY_WORK_ORDERS_BOARD_ID", "work_orders")
    if sector:
        rows = [r for r in rows if r["sector"].lower() == sector.lower()]
    if execution_status:
        rows = [r for r in rows
                if (r["execution_status"] or "").lower() == execution_status.lower()]
    return _jsonable({"rows": rows, "quality_report": report, "row_count": len(rows)})


def summarize_pipeline(sector: str | None = None) -> dict:
    """
    Aggregate the deal funnel into open pipeline value, stage breakdown,
    and win/loss counts. This is a genuine aggregation tool (not just a
    filter) because "pipeline health" questions need real math, not just
    a row dump handed to the LLM.
    """
    result = get_deals(sector=sector)
    rows = result["rows"]

    open_rows = [r for r in rows if r["deal_status"] not in ("Dead", "Lost")]
    open_value = sum(r["deal_value"] for r in open_rows if r["deal_value"])
    missing_value_count = sum(1 for r in open_rows if r["deal_value"] is None)

    by_stage: dict[str, dict] = {}
    for r in rows:
        stage = r["deal_stage_bucket"]
        by_stage.setdefault(stage, {"count": 0, "value": 0.0})
        by_stage[stage]["count"] += 1
        if r["deal_value"]:
            by_stage[stage]["value"] += r["deal_value"]

    won = sum(1 for r in rows if r["deal_stage_bucket"] == "won")
    lost = sum(1 for r in rows if r["deal_stage_bucket"] == "lost")

    return _jsonable({
        "sector_filter": sector or "All sectors",
        "total_deals": len(rows),
        "open_deals": len(open_rows),
        "open_pipeline_value": open_value,
        "open_deals_missing_value_field": missing_value_count,
        "by_stage": by_stage,
        "won_count": won,
        "lost_count": lost,
        "quality_report": result["quality_report"],
    })


def summarize_revenue(sector: str | None = None) -> dict:
    """
    Aggregate the Work Order Tracker into billed/collected/receivable
    totals, so revenue questions get real numbers instead of raw rows.
    """
    result = get_work_orders(sector=sector)
    rows = result["rows"]

    def total(field):
        return sum(r[field] for r in rows if r.get(field) is not None)

    return _jsonable({
        "sector_filter": sector or "All sectors",
        "total_work_orders": len(rows),
        "total_contract_value_incl_gst": total("amount_incl_gst"),
        "total_billed_incl_gst": total("billed_incl_gst"),
        "total_collected_incl_gst": total("collected_incl_gst"),
        "total_receivable": total("amount_receivable"),
        "orders_missing_amount": sum(1 for r in rows if r.get("amount_incl_gst") is None),
        "quality_report": result["quality_report"],
    })


def list_sectors() -> dict:
    """Returns the distinct sectors seen across both boards (post-normalization),
    so the agent can validate a sector name the user mentions before filtering."""
    deals = get_deals()["rows"]
    wos = get_work_orders()["rows"]
    sectors = sorted(set(r["sector"] for r in deals) | set(r["sector"] for r in wos))
    return {"sectors": sectors}
