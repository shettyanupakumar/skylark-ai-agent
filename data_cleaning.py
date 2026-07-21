"""
Normalization layer applied to rows AFTER they're fetched live from monday.com.

This is the "data resilience" piece of the assignment. It's deliberately kept
separate from the monday.com client and from the agent logic, so:
  - it can be unit tested on its own
  - the same functions are reused both at import-time (cleaning before writing
    to monday.com) and at query-time (cleaning/re-validating what we read back)

Patterns this file specifically defends against, observed in the real data:
  - Blank / junk rows (e.g. a stray repeated header row bleeding into the
    Deal Funnel sheet around row 52)
  - Inconsistent date formats / blank dates
  - Numeric fields that aren't numeric: "#VALUE!", "NA", "", units glued to
    numbers ("5360 HA", "24 Months", "40MW", "3 Rooftops", "1,310.850")
  - Inconsistent category naming (sector casing/spacing, deal-stage labels
    like "N. Not relevant at the moment" vs "O. Not Relevant at all")
  - Missing owner/sector/client codes
"""

import re
from datetime import datetime

from board_schema import CANONICAL_SECTORS, STAGE_BUCKETS

_DATE_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y",
    "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y",
]

_NUMBER_UNIT_RE = re.compile(r"[-+]?\d[\d,]*\.?\d*")


def is_probably_junk_row(row: dict) -> bool:
    """
    Detects rows that are structurally not real data - e.g. a header row
    that got duplicated into the data area, or a fully blank row.
    Heuristic: if most text-ish fields exactly equal their own column title
    (a duplicated header), or nearly every field is empty, treat as junk.
    """
    values = [str(v).strip() for v in row.values() if v is not None]
    non_empty = [v for v in values if v != ""]
    if len(non_empty) == 0:
        return True
    # duplicated-header heuristic: check if column title text appears
    # verbatim as its own value for several columns at once
    title_echo_count = 0
    for k, v in row.items():
        if v is not None and str(v).strip() == str(k).strip() and str(k).strip() != "":
            title_echo_count += 1
    if title_echo_count >= 3:
        return True
    return False


def clean_text(value) -> str | None:
    if value is None:
        return None
    v = str(value).strip()
    if v == "" or v.upper() in {"NA", "N/A", "NONE", "NULL", "#VALUE!"}:
        return None
    return v


def normalize_sector(value) -> str:
    """Maps messy sector strings onto a canonical, fixed set."""
    v = clean_text(value)
    if v is None:
        return "Unspecified"
    v_norm = v.strip().lower()
    for canonical in CANONICAL_SECTORS:
        if v_norm == canonical.lower():
            return canonical
    # loose contains-match for near variants (e.g. "renewable" vs "Renewables")
    for canonical in CANONICAL_SECTORS:
        if canonical.lower().rstrip("s") in v_norm:
            return canonical
    return "Others"


def normalize_deal_stage_bucket(raw_stage) -> str:
    v = clean_text(raw_stage)
    if v is None:
        return "unknown"
    v_norm = v.strip().lower()
    for bucket, variants in STAGE_BUCKETS.items():
        if v_norm in variants:
            return bucket
    # partial match fallback (handles stray whitespace / punctuation diffs)
    for bucket, variants in STAGE_BUCKETS.items():
        for variant in variants:
            if variant.split(".")[-1].strip() in v_norm:
                return bucket
    return "unknown"


def parse_date(value):
    """Returns a datetime.date, or None if unparseable/blank."""
    v = clean_text(value)
    if v is None:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None  # unparseable - caller should treat as missing, not crash


def parse_number(value):
    """
    Extracts a float from messy numeric fields.
    Handles: plain numbers, comma thousands-separators, values with units
    glued on ("5360 HA" -> 5360, "40MW" -> 40, "24 Months" -> 24),
    error strings ("#VALUE!"), and "NA"/blank -> None.
    Returns None (not 0) when no number could be extracted, so callers can
    distinguish "genuinely zero" from "missing/unparseable".
    """
    v = clean_text(value)
    if v is None:
        return None
    match = _NUMBER_UNIT_RE.search(v.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group())
    except ValueError:
        return None


def clean_deal_row(raw: dict) -> dict | None:
    """Takes a raw row (dict of column title -> text) from the Deal Funnel
    board and returns a cleaned, typed dict. Returns None if row is junk."""
    if is_probably_junk_row(raw):
        return None

    def g(*keys):
        for k in keys:
            if k in raw and raw[k] not in (None, ""):
                return raw[k]
        return None

    cleaned = {
        "deal_name": clean_text(g("Deal Name")) or "Unnamed Deal",
        "owner_code": clean_text(g("Owner Code", "Owner code")),
        "client_code": clean_text(g("Client Code")),
        "deal_status": clean_text(g("Deal Status")) or "Unknown",
        "close_date": parse_date(g("Close Date (Actual)", "Close Date (A)")),
        "closure_probability": clean_text(g("Closure Probability")),
        "deal_value": parse_number(g("Deal Value (Masked)", "Masked Deal value")),
        "tentative_close_date": parse_date(g("Tentative Close Date")),
        "deal_stage_raw": clean_text(g("Deal Stage")),
        "deal_stage_bucket": normalize_deal_stage_bucket(g("Deal Stage")),
        "product_deal": clean_text(g("Product Deal", "Product deal")),
        "sector": normalize_sector(g("Sector/Service", "Sector/service")),
        "created_date": parse_date(g("Created Date")),
    }
    # flag rows with missing critical fields, rather than silently guessing
    cleaned["_data_quality_flags"] = []
    if cleaned["owner_code"] is None:
        cleaned["_data_quality_flags"].append("missing_owner")
    if cleaned["deal_value"] is None:
        cleaned["_data_quality_flags"].append("missing_deal_value")
    if cleaned["deal_stage_bucket"] == "unknown":
        cleaned["_data_quality_flags"].append("unrecognized_deal_stage")
    return cleaned


def clean_work_order_row(raw: dict) -> dict | None:
    """Cleans a raw row from the Work Order Tracker board."""
    if is_probably_junk_row(raw):
        return None

    def g(*keys):
        for k in keys:
            if k in raw and raw[k] not in (None, ""):
                return raw[k]
        return None

    cleaned = {
        "deal_name_masked": clean_text(g("Deal Name (Masked)", "Deal name masked")),
        "customer_code": clean_text(g("Customer Code", "Customer Name Code")),
        "serial_no": clean_text(g("Serial #")),
        "nature_of_work": clean_text(g("Nature of Work")),
        "execution_status": clean_text(g("Execution Status")) or "Unknown",
        "po_loi_date": parse_date(g("Date of PO/LOI")),
        "probable_start_date": parse_date(g("Probable Start Date")),
        "probable_end_date": parse_date(g("Probable End Date")),
        "bd_kam_owner_code": clean_text(g("BD/KAM Owner Code", "BD/KAM Personnel code")),
        "sector": normalize_sector(g("Sector")),
        "type_of_work": clean_text(g("Type of Work")),
        "amount_excl_gst": parse_number(g("Amount Excl GST (Masked)",
                                           "Amount in Rupees (Excl of GST) (Masked)")),
        "amount_incl_gst": parse_number(g("Amount Incl GST (Masked)",
                                           "Amount in Rupees (Incl of GST) (Masked)")),
        "billed_incl_gst": parse_number(g("Billed Value Incl GST (Masked)",
                                           "Billed Value in Rupees (Incl of GST.) (Masked)")),
        "collected_incl_gst": parse_number(g("Collected Amount Incl GST (Masked)",
                                              "Collected Amount in Rupees (Incl of GST.) (Masked)")),
        "amount_receivable": parse_number(g("Amount Receivable (Masked)")),
        "qty_as_per_po": parse_number(g("Quantity as per PO (raw)", "Quantities as per PO")),
        "invoice_status": clean_text(g("Invoice Status")),
        "wo_status": clean_text(g("WO Status", "WO Status (billed)")) or "Unknown",
        "billing_status": clean_text(g("Billing Status")),
    }
    cleaned["_data_quality_flags"] = []
    if cleaned["sector"] == "Unspecified":
        cleaned["_data_quality_flags"].append("missing_sector")
    if cleaned["amount_incl_gst"] is None:
        cleaned["_data_quality_flags"].append("missing_amount")
    if cleaned["bd_kam_owner_code"] is None:
        cleaned["_data_quality_flags"].append("missing_owner")
    return cleaned


def clean_dataset(raw_rows: list[dict], row_type: str) -> tuple[list[dict], dict]:
    """
    Cleans a full list of raw rows from one board.
    Returns (cleaned_rows, quality_report) where quality_report summarizes
    how much of the data had issues, so the agent can surface caveats to
    the user rather than silently presenting incomplete data as complete.
    """
    cleaner = clean_deal_row if row_type == "deals" else clean_work_order_row
    cleaned_rows = []
    dropped_junk = 0
    flag_counts: dict[str, int] = {}

    for raw in raw_rows:
        cleaned = cleaner(raw)
        if cleaned is None:
            dropped_junk += 1
            continue
        for flag in cleaned.get("_data_quality_flags", []):
            flag_counts[flag] = flag_counts.get(flag, 0) + 1
        cleaned_rows.append(cleaned)

    quality_report = {
        "total_raw_rows": len(raw_rows),
        "rows_dropped_as_junk": dropped_junk,
        "rows_kept": len(cleaned_rows),
        "quality_flag_counts": flag_counts,
    }
    return cleaned_rows, quality_report
