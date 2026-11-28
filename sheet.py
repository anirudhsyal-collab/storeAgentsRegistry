"""Your own stock and prices, per shop, from a sheet (Excel or CSV).

No public source has a shop's stock, its lowest price or its sales terms, so runs simulate them. When you know
them, you fill a row for that shop; blank cells keep what the run would use anyway. Rows are keyed by the shop's
Google place id, so they survive a re-scan.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from typing import Any, Optional

from models import MerchantKnowledgeBase

COLUMNS = ["shop_id", "shop_name", "address", "product", "price_inr", "lowest_price_inr", "units_in_stock",
           "sealed_box", "gst_invoice", "official_warranty", "mandatory_addons"]
HELP = ("Fill only what you know. A blank cell keeps the simulated value. Prices in rupees, whole numbers. "
        "Terms: yes or no. Leave product blank to apply the row to whatever your agent shops for.")
TERMS = ["sealed_box", "gst_invoice", "official_warranty", "mandatory_addons"]
MAX_BYTES = 2_000_000
MAX_UNPACKED = 20_000_000   # an Excel file is a zip; this bounds what it may expand to
MAX_ROWS = 2000
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
FAMILY = {"google": "pixel", "apple": "iphone", "samsung": "galaxy"}


def _toks(text: str) -> list[str]:
    return [FAMILY.get(t, t) for t in re.findall(r"[a-z0-9]+", (text or "").lower())]


def same_product(a: str, b: str) -> bool:
    return _toks(a) == _toks(b)


# ---------------------------------------------------------------- the template

def _safe(v: Any) -> Any:
    """Shop names and addresses come from Google listings, which anyone can write: never let one run as a formula."""
    return "'" + v if isinstance(v, str) and v.startswith(FORMULA_START) else v


def template_rows(merchants: list[MerchantKnowledgeBase], given: dict, product: str) -> list[list[Any]]:
    rows = []
    for m in sorted(merchants, key=lambda m: m.name.lower()):
        g = given.get(m.place_id) or {}
        t = g.get("terms") or {}
        rows.append([_safe(m.place_id), _safe(m.name), _safe(m.address), _safe(g.get("product", product)), g.get("price_inr"),
                     g.get("lowest_price_inr"), g.get("units_in_stock")]
                    + [("yes" if t[k] else "no") if k in t else None for k in TERMS])
    return rows


def to_csv(rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow(["" if v is None else v for v in r])
    return buf.getvalue().encode("utf-8-sig")  # the BOM lets Excel open ₹ and names correctly


def to_xlsx(rows: list[list[Any]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Shops"
    ws.append(COLUMNS)
    for c in ws[1]:
        c.font = Font(bold=True)
    grey = PatternFill("solid", fgColor="EEEEEE")
    for r in rows:
        ws.append(r)
        for c in ws[ws.max_row]:
            if isinstance(c.value, str):
                c.data_type = "s"  # text, never a formula
    for row in ws.iter_rows(min_row=2, max_col=3):
        for c in row:
            c.fill = grey  # who the row is for: keep as is
    for col, w in zip("ABCDEFGHIJK", (30, 34, 48, 22, 12, 16, 15, 12, 12, 17, 18)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "D2"
    info = wb.create_sheet("How to fill")
    info.append([HELP])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- reading it back

def read_table(data: bytes, filename: str) -> list[dict[str, Any]]:
    if len(data) > MAX_BYTES:
        raise ValueError("The file is over 2 MB; a sheet for one street is far smaller.")
    if filename.lower().endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        import zipfile
        from openpyxl import load_workbook
        try:
            unpacked = sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist())
        except zipfile.BadZipFile:
            raise ValueError("This Excel file could not be opened.")
        if unpacked > MAX_UNPACKED:
            raise ValueError("This Excel file is too large once opened; a sheet for one street is far smaller.")
        try:
            ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
        except Exception:
            raise ValueError("This Excel file could not be opened.")
        it = ws.iter_rows(values_only=True, max_col=len(COLUMNS) + 5)
    else:
        it = csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    head = [str(h or "").strip().lower() for h in next(it, [])]
    out = []
    for r in it:
        if len(out) >= MAX_ROWS:
            raise ValueError(f"This sheet has more than {MAX_ROWS:,} rows; a sheet for one street is far smaller.")
        out.append(dict(zip(head, r)))
    return out


def _int(v) -> Optional[int]:
    if v is None or str(v).strip() == "":
        return None
    s = re.sub(r"[₹,\s]|rs\.?|inr", "", str(v).strip().lower())
    n = float(s)  # raises ValueError on words
    if n < 0 or n != int(n):
        raise ValueError
    return int(n)


def _yes(v) -> Optional[bool]:
    if v is None or str(v).strip() == "":
        return None
    s = str(v).strip().lower()
    if s in ("yes", "y", "true", "1"):
        return True
    if s in ("no", "n", "false", "0"):
        return False
    raise ValueError


def parse(data: bytes, filename: str, merchants: list[MerchantKnowledgeBase]) -> dict[str, Any]:
    """What the sheet says, shop by shop, and every row it could not use with the reason. Saves nothing."""
    if not data:
        raise ValueError("The file is empty.")
    table = read_table(data, filename)
    if "shop_id" not in (table[0].keys() if table else []):
        raise ValueError("This isn't our sheet: it has no shop_id column. Download the sheet and fill that one.")
    by_id = {m.place_id: m for m in merchants}
    rows, skipped, blank = {}, [], 0
    for i, r in enumerate(table, start=2):
        sid = str(r.get("shop_id") or "").strip().lstrip("'")
        name = str(r.get("shop_name") or sid or f"row {i}").lstrip("'")
        if not sid:
            if any(str(v or "").strip() for v in r.values()):
                skipped.append({"row": i, "name": name, "reason": "no shop_id"})
            continue
        m = by_id.get(sid)
        if not m:
            skipped.append({"row": i, "name": name, "reason": "this shop is not on the scanned street"})
            continue
        try:
            price, low, units = _int(r.get("price_inr")), _int(r.get("lowest_price_inr")), _int(r.get("units_in_stock"))
        except ValueError:
            skipped.append({"row": i, "name": m.name, "reason": "a price or stock cell is not a whole number"})
            continue
        try:
            terms = {k: _yes(r.get(k)) for k in TERMS}
        except ValueError:
            skipped.append({"row": i, "name": m.name, "reason": "a terms cell is not yes or no"})
            continue
        terms = {k: v for k, v in terms.items() if v is not None}
        if price is not None and low is not None and low > price:
            skipped.append({"row": i, "name": m.name, "reason": f"lowest price ₹{low:,} is above the price ₹{price:,}"})
            continue
        if price is None and low is None and units is None and not terms:
            blank += 1
            continue
        if sid in rows:
            skipped.append({"row": i, "name": m.name, "reason": "this shop appears twice; the first row is used"})
            continue
        row = {"name": m.name, "product": str(r.get("product") or "").strip().lstrip("'")}
        for k, v in (("price_inr", price), ("lowest_price_inr", low), ("units_in_stock", units)):
            if v is not None:
                row[k] = v
        if terms:
            row["terms"] = terms
        rows[sid] = row
    return {"rows": rows, "skipped": skipped, "blank": blank,
            "counts": {k: sum(1 for r in rows.values() if k in r) for k in ("price_inr", "lowest_price_inr", "units_in_stock", "terms")}}


# ---------------------------------------------------------------- using it

def row_for(given: dict, m: MerchantKnowledgeBase, product: str) -> Optional[dict]:
    """The sheet row that applies to this shop for this product: a blank product applies to any."""
    g = (given or {}).get(m.place_id or "")
    if not g:
        return None
    if g.get("product") and product and not same_product(g["product"], product):
        return None
    return g


def stamp(at: Optional[str] = None) -> str:
    return at or datetime.now(timezone.utc).isoformat(timespec="seconds")
