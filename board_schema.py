"""
Central definition of the two monday.com boards this project uses.

Keeping this in one place means the import script (which creates the boards)
and the agent's monday.com client (which reads from them) never drift apart.

Column "key" is the internal name we use everywhere in our own code.
Column "title" is what shows up in the monday.com UI.
Column "type" is the monday.com column type used when the board is created.
"""

DEALS_BOARD_NAME = "Skylark - Deal Funnel"
WORK_ORDERS_BOARD_NAME = "Skylark - Work Order Tracker"

# --- Deal Funnel board -------------------------------------------------
# Source columns (from the raw sheet), in our own normalized key names.
DEALS_COLUMNS = [
    # key                  title                        monday column type
    ("deal_name",          "Deal Name",                 "text"),
    ("owner_code",         "Owner Code",                 "text"),
    ("client_code",        "Client Code",                "text"),
    ("deal_status",        "Deal Status",                 "status"),
    ("close_date",         "Close Date (Actual)",         "date"),
    ("closure_probability","Closure Probability",         "status"),
    ("deal_value",         "Deal Value (Masked)",         "numbers"),
    ("tentative_close_date","Tentative Close Date",       "date"),
    ("deal_stage",         "Deal Stage",                  "text"),
    ("product_deal",       "Product Deal",                "text"),
    ("sector",             "Sector/Service",              "text"),
    ("created_date",       "Created Date",                "date"),
]

# --- Work Order Tracker board ------------------------------------------
WORK_ORDERS_COLUMNS = [
    ("deal_name_masked",   "Deal Name (Masked)",          "text"),
    ("customer_code",      "Customer Code",                "text"),
    ("serial_no",          "Serial #",                     "text"),
    ("nature_of_work",     "Nature of Work",               "text"),
    ("last_exec_month",    "Last Executed Month (Recurring)","text"),
    ("execution_status",   "Execution Status",             "status"),
    ("data_delivery_date", "Data Delivery Date",           "date"),
    ("po_loi_date",        "Date of PO/LOI",               "date"),
    ("document_type",      "Document Type",                "text"),
    ("probable_start_date","Probable Start Date",          "date"),
    ("probable_end_date",  "Probable End Date",            "date"),
    ("bd_kam_owner_code",  "BD/KAM Owner Code",            "text"),
    ("sector",             "Sector",                       "text"),
    ("type_of_work",       "Type of Work",                 "text"),
    ("skylark_platform",   "Skylark Platform Involved",    "text"),
    ("last_invoice_date",  "Last Invoice Date",            "date"),
    ("latest_invoice_no",  "Latest Invoice No.",           "text"),
    ("amount_excl_gst",    "Amount Excl GST (Masked)",     "numbers"),
    ("amount_incl_gst",    "Amount Incl GST (Masked)",     "numbers"),
    ("billed_excl_gst",    "Billed Value Excl GST (Masked)","numbers"),
    ("billed_incl_gst",    "Billed Value Incl GST (Masked)","numbers"),
    ("collected_incl_gst", "Collected Amount Incl GST (Masked)","numbers"),
    ("to_be_billed_excl",  "To Be Billed Excl GST (Masked)","numbers"),
    ("to_be_billed_incl",  "To Be Billed Incl GST (Masked)","numbers"),
    ("amount_receivable",  "Amount Receivable (Masked)",   "numbers"),
    ("ar_priority",        "AR Priority Account",          "text"),
    ("qty_by_ops",         "Quantity by Ops",              "text"),
    ("qty_as_per_po",      "Quantity as per PO (raw)",     "text"),
    ("qty_billed_to_date", "Quantity Billed to Date",      "text"),
    ("qty_balance",        "Balance Quantity (raw)",       "text"),
    ("invoice_status",     "Invoice Status",               "status"),
    ("expected_billing_month","Expected Billing Month",    "text"),
    ("actual_billing_month","Actual Billing Month",        "text"),
    ("actual_collection_month","Actual Collection Month",  "text"),
    ("wo_status_billed",   "WO Status",                    "status"),
    ("collection_status",  "Collection Status",            "text"),
    ("collection_date",    "Collection Date",              "date"),
    ("billing_status",     "Billing Status",                "text"),
]

# Canonical sector names both boards should be normalized into.
# Raw data uses inconsistent casing/spacing; the cleaner maps into this set.
CANONICAL_SECTORS = [
    "Mining", "Powerline", "Renewables", "Railways", "Construction",
    "DSP", "Tender", "Security and Surveillance", "Others", "Unspecified",
]

# Deal stage values seen in raw data are inconsistent
# (e.g. "N. Not relevant at the moment" vs "O. Not Relevant at all").
# We bucket them into a small set of funnel stages for reporting.
STAGE_BUCKETS = {
    "lead":        ["a. lead generated"],
    "qualified":   ["b. sales qualified leads"],
    "demo":        ["c. demo done"],
    "feasibility": ["d. feasibility"],
    "proposal":    ["e. proposal/commercials sent"],
    "negotiation": ["f. negotiations"],
    "won":         ["h. work order received", "j. invoice sent"],
    "on_hold":     ["m. projects on hold"],
    "lost":        ["l. project lost", "n. not relevant at the moment",
                     "o. not relevant at all"],
}
