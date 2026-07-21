"""
Thin wrapper around the monday.com GraphQL API (v2).

Docs: https://developer.monday.com/api-reference/reference/

Everything the agent needs from monday.com goes through this file:
 - reading items from a board (paginated)
 - (used only by import_data.py) creating boards/columns/items

Design note: the agent NEVER reads from the source CSVs at query time.
It only ever calls fetch_board_items() below, which hits monday.com live.
The CSVs are only used once, by import_data.py, to populate the boards.
"""

import os
import time
import requests

MONDAY_API_URL = "https://api.monday.com/v2"


class MondayClient:
    def __init__(self, api_token: str | None = None):
        self.api_token = api_token or os.environ.get("MONDAY_API_TOKEN")
        if not self.api_token:
            raise ValueError(
                "No monday.com API token found. Set MONDAY_API_TOKEN in your "
                "environment or .env file."
            )
        self.headers = {
            "Authorization": self.api_token,
            "Content-Type": "application/json",
            "API-Version": "2024-10",
        }

    def _post(self, query: str, variables: dict | None = None, retries: int = 6):
        """POST a GraphQL query, with robust retry/backoff on rate limits.
        monday.com's free/basic plans have a fairly low complexity budget,
        so bursts of mutations (creating many columns/items back-to-back)
        commonly get rate limited - this backs off aggressively rather
        than failing fast."""
        payload = {"query": query, "variables": variables or {}}
        last_err = None
        for attempt in range(retries):
            wait = min(2 ** attempt, 30)
            try:
                resp = requests.post(
                    MONDAY_API_URL, json=payload, headers=self.headers, timeout=30
                )
            except requests.RequestException as e:
                last_err = str(e)
                time.sleep(wait)
                continue

            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after else wait)
                last_err = "rate limited (429)"
                continue

            if not resp.text.strip():
                # empty body - typically also a rate-limit/throttle symptom
                last_err = f"empty response body (status {resp.status_code})"
                time.sleep(wait)
                continue

            try:
                data = resp.json()
            except ValueError:
                last_err = f"non-JSON response (status {resp.status_code}): {resp.text[:300]}"
                time.sleep(wait)
                continue

            if "errors" in data:
                msg = str(data["errors"])
                last_err = data["errors"]
                if "ComplexityException" in msg or "rate limit" in msg.lower() or "Retry" in msg:
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"monday.com API error: {data['errors']}")

            return data["data"]
        raise RuntimeError(f"monday.com API failed after {retries} retries: {last_err}")

    # ------------------------------------------------------------------
    # READ (this is what the agent uses at query time)
    # ------------------------------------------------------------------

    def fetch_board_items(self, board_id: str) -> list[dict]:
        """
        Fetch ALL items on a board, fully paginated, returned as a list of
        plain dicts: {"id": ..., "name": ..., "<column_id>": "<text value>", ...}

        Uses column `text` (human-readable rendering) rather than raw `value`
        (JSON-encoded), since text is what downstream cleaning/LLM reasoning
        wants. Column titles are attached too, so keys are readable.
        """
        items = []
        cursor = None
        query = """
        query ($boardId: ID!, $cursor: String) {
          boards(ids: [$boardId]) {
            columns { id title }
            items_page(limit: 100, cursor: $cursor) {
              cursor
              items {
                id
                name
                column_values {
                  id
                  text
                }
              }
            }
          }
        }
        """
        col_titles = {}
        while True:
            data = self._post(query, {"boardId": board_id, "cursor": cursor})
            boards = data.get("boards") or []
            if not boards:
                raise RuntimeError(f"Board {board_id} not found or not accessible.")
            board = boards[0]
            if not col_titles:
                col_titles = {c["id"]: c["title"] for c in board["columns"]}

            page = board["items_page"]
            for item in page["items"]:
                row = {"_item_id": item["id"], "Deal Name / Row Name": item["name"]}
                for cv in item["column_values"]:
                    title = col_titles.get(cv["id"], cv["id"])
                    row[title] = cv["text"]
                items.append(row)

            cursor = page.get("cursor")
            if not cursor:
                break
        return items

    def get_board_id_by_name(self, board_name: str) -> str | None:
        query = """
        query {
          boards(limit: 200) { id name }
        }
        """
        data = self._post(query)
        for b in data.get("boards", []):
            if b["name"] == board_name:
                return b["id"]
        return None

    # ------------------------------------------------------------------
    # WRITE (only used by import_data.py, once, to set up the boards)
    # ------------------------------------------------------------------

    def create_board(self, name: str, kind: str = "public") -> str:
        query = """
        mutation ($name: String!, $kind: BoardKind!) {
          create_board(board_name: $name, board_kind: $kind) { id }
        }
        """
        data = self._post(query, {"name": name, "kind": kind})
        return data["create_board"]["id"]

    def create_column(self, board_id: str, title: str, col_type: str) -> str:
        query = """
        mutation ($boardId: ID!, $title: String!, $colType: ColumnType!) {
          create_column(board_id: $boardId, title: $title, column_type: $colType) { id }
        }
        """
        data = self._post(
            query, {"boardId": board_id, "title": title, "colType": col_type}
        )
        return data["create_column"]["id"]

    def create_item(self, board_id: str, item_name: str, column_values: dict) -> str:
        import json
        query = """
        mutation ($boardId: ID!, $itemName: String!, $columnValues: JSON!) {
          create_item(
            board_id: $boardId,
            item_name: $itemName,
            column_values: $columnValues,
            create_labels_if_missing: true
          ) { id }
        }
        """
        data = self._post(
            query,
            {
                "boardId": board_id,
                "itemName": item_name,
                "columnValues": json.dumps(column_values),
            },
        )
        return data["create_item"]["id"]
