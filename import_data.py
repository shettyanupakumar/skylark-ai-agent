"""
One-time setup script: imports the two raw CSVs into monday.com as two boards.

Run this ONCE per monday.com workspace:
    python import_data.py data/deal_funnel.csv data/work_order_tracker.csv

Deliberate design choice: this script pushes the data through with almost
NO cleaning. The messiness (missing fields, inconsistent categories, stray
junk rows) is preserved on the monday.com boards on purpose, because the
assignment asks the AGENT to handle messy real-world data gracefully at
query time - not for us to quietly launder it away before it ever reaches
monday.com. See data_cleaning.py / DECISION_LOG.md for where cleaning
actually happens.

The only per-row work this script does:
  - auto-detects the real header row (the Work Order Tracker sheet has a
    blank first row in the raw export)
  - converts each cell into the JSON shape monday.com expects for that
    column's type (status columns need {"label": ...}, dates need
    {"date": "YYYY-MM-DD"}, etc.)
  - skips fully-blank rows (nothing to create an item from)
"""

import sys
import json
import time

import pandas as pd

from monday_client import MondayClient
from board_schema import (
    DEALS_BOARD_NAME, WORK_ORDERS_BOARD_NAME,
    DEALS_COLUMNS, WORK_ORDERS_COLUMNS,
)

# Maps our internal column key -> the exact header text found in the raw CSV.
# (Exact strings as they appear in the source sheets provided for this assignment.)
DEALS_CSV_HEADERS = {
    "deal_name": "Deal Name",
    "owner_code": "Owner code",
    "client_code": "Client Code",
    "deal_status": "Deal Status",
    "close_date": "Close Date (A)",
    "closure_probability": "Closure Probability",
    "deal_value": "Masked Deal value",
    "tentative_close_date": "Tentative Close Date",
    "deal_stage": "Deal Stage",
    "product_deal": "Product deal",
    "sector": "Sector/service",
    "created_date": "Created Date",
}

WORK_ORDERS_CSV_HEADERS = {
    "deal_name_masked": "Deal name masked",
    "customer_code": "Customer Name Code",
    "serial_no": "Serial #",
    "nature_of_work": "Nature of Work",
    "last_exec_month": "Last executed month of recurring project",
    "execution_status": "Execution Status",
    "data_delivery_date": "Data Delivery Date",
    "po_loi_date": "Date of PO/LOI",
    "document_type": "Document Type",
    "probable_start_date": "Probable Start Date",
    "probable_end_date": "Probable End Date",
    "bd_kam_owner_code": "BD/KAM Personnel code",
    "sector": "Sector",
    "type_of_work": "Type of Work",
    "skylark_platform": "Is any Skylark software platform part of the client deliverables in this deal?",
    "last_invoice_date": "Last invoice date",
    "latest_invoice_no": "latest invoice no.",
    "amount_excl_gst": "Amount in Rupees (Excl of GST) (Masked)",
    "amount_incl_gst": "Amount in Rupees (Incl of GST) (Masked)",
    "billed_excl_gst": "Billed Value in Rupees (Excl of GST.) (Masked)",
    "billed_incl_gst": "Billed Value in Rupees (Incl of GST.) (Masked)",
    "collected_incl_gst": "Collected Amount in Rupees (Incl of GST.) (Masked)",
    "to_be_billed_excl": "Amount to be billed in Rs. (Exl. of GST) (Masked)",
    "to_be_billed_incl": "Amount to be billed in Rs. (Incl. of GST) (Masked)",
    "amount_receivable": "Amount Receivable (Masked)",
    "ar_priority": "AR Priority account",
    "qty_by_ops": "Quantity by Ops",
    "qty_as_per_po": "Quantities as per PO",
    "qty_billed_to_date": "Quantity billed (till date)",
    "qty_balance": "Balance in quantity",
    "invoice_status": "Invoice Status",
    "expected_billing_month": "Expected Billing Month",
    "actual_billing_month": "Actual Billing Month",
    "actual_collection_month": "Actual Collection Month",
    "wo_status_billed": "WO Status (billed)",
    "collection_status": "Collection status",
    "collection_date": "Collection Date",
    "billing_status": "Billing Status",
}


def load_csv_autodetect_header(path: str, marker_column: str) -> pd.DataFrame:
    """Reads a CSV and auto-detects which row is the real header, by
    searching for a row that contains `marker_column`. Handles the Work
    Order Tracker sheet's blank leading row."""
    raw = pd.read_csv(path, header=None, dtype=str, keep_default_na=False)
    header_row_idx = 0
    for i, row in raw.iterrows():
        if marker_column in row.values:
            header_row_idx = i
            break
    df = pd.read_csv(path, header=header_row_idx, dtype=str, keep_default_na=False)
    return df


def to_column_value(col_type: str, raw_value: str):
    """Converts a raw CSV cell into the JSON shape monday.com's create_item expects."""
    raw_value = (raw_value or "").strip()
    if raw_value == "":
        return None
    if col_type == "date":
        # best-effort: only push through values that already look like YYYY-MM-DD;
        # anything else is left blank on monday.com rather than guessed here -
        # the agent's own date parser (data_cleaning.parse_date) handles the
        # wider variety of formats at query time.
        import re
        if re.match(r"^\d{4}-\d{2}-\d{2}$", raw_value):
            return {"date": raw_value}
        return None
    if col_type == "status":
        return {"label": raw_value}
    if col_type == "numbers":
        import re
        m = re.search(r"[-+]?\d[\d,]*\.?\d*", raw_value.replace(",", ""))
        return m.group() if m else None
    return raw_value  # text


def import_board(client: MondayClient, board_name: str, columns_schema,
                  csv_headers_map: dict, df: pd.DataFrame, name_key: str):
    print(f"\nCreating board: {board_name}")
    board_id = client.create_board(board_name)
    print(f"  board_id = {board_id}")

    col_ids = {}
    for key, title, col_type in columns_schema:
        if key == name_key:
            continue  # first column ("name") already exists on every board
        col_id = client.create_column(board_id, title, col_type)
        col_ids[key] = (col_id, col_type)
        time.sleep(0.8)  # be gentle on API rate limits (columns are the heaviest burst)

    created = 0
    skipped = 0
    for _, row in df.iterrows():
        item_name_col = csv_headers_map.get(name_key)
        item_name = str(row.get(item_name_col, "")).strip() or "Unnamed"

        # skip fully blank rows
        if all(str(row.get(v, "")).strip() == "" for v in csv_headers_map.values()):
            skipped += 1
            continue

        column_values = {}
        for key, (col_id, col_type) in col_ids.items():
            csv_header = csv_headers_map.get(key)
            if csv_header is None or csv_header not in df.columns:
                continue
            val = to_column_value(col_type, row.get(csv_header, ""))
            if val is not None:
                column_values[col_id] = val

        try:
            client.create_item(board_id, item_name, column_values)
            created += 1
        except Exception as e:  # noqa: BLE001
            print(f"  ⚠️ failed to create item '{item_name}': {e}")
            skipped += 1
        if created % 25 == 0 and created > 0:
            print(f"  ...{created} items created")
        time.sleep(0.3)

    print(f"  Done: {created} items created, {skipped} skipped.")
    return board_id


def main():
    if len(sys.argv) < 3:
        print("Usage: python import_data.py <deal_funnel.csv> <work_order_tracker.csv> [--only deals|work_orders]")
        sys.exit(1)

    deals_csv, wo_csv = sys.argv[1], sys.argv[2]
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]

    client = MondayClient()
    deals_board_id = None
    wo_board_id = None

    if only in (None, "deals"):
        deals_df = load_csv_autodetect_header(deals_csv, "Deal Name")
        deals_board_id = import_board(
            client, DEALS_BOARD_NAME, DEALS_COLUMNS, DEALS_CSV_HEADERS, deals_df, "deal_name"
        )

    if only in (None, "work_orders"):
        wo_df = load_csv_autodetect_header(wo_csv, "Deal name masked")
        wo_board_id = import_board(
            client, WORK_ORDERS_BOARD_NAME, WORK_ORDERS_COLUMNS, WORK_ORDERS_CSV_HEADERS,
            wo_df, "deal_name_masked",
        )

    print("\n✅ Import complete. Add these to your .env file:\n")
    if deals_board_id:
        print(f"MONDAY_DEALS_BOARD_ID={deals_board_id}")
    else:
        print("MONDAY_DEALS_BOARD_ID=5030094957   # (from your earlier successful run)")
    if wo_board_id:
        print(f"MONDAY_WORK_ORDERS_BOARD_ID={wo_board_id}")


if __name__ == "__main__":
    main()
