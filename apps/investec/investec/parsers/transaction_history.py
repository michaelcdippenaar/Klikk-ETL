from __future__ import annotations

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class ParsedTransactionRow:
    raw: dict
    txn_date: dt.date
    share_code: str
    share_name: str
    action: str
    trade_qty: Decimal | None
    trade_price_cents: Decimal | None
    value: Decimal | None
    description: str


def _parse_date(value: str) -> dt.date | None:
    """
    Parse date in various formats. Investec exports use M/D/YYYY format (e.g., 12/8/2025 = December 8, 2025).
    
    Supported formats (in priority order):
    - M/D/YYYY (e.g., 12/8/2025, 1/5/2024) - US format used by Investec
    - M/D/YY (e.g., 12/8/25)
    - YYYY-MM-DD (e.g., 2025-12-08)
    - D/M/YYYY (e.g., 8/12/2025) - fallback for European format
    """
    if not value or not value.strip():
        return None
    s = value.strip()
    # Try M/D/YYYY format first (Investec standard: 12/8/2025 = December 8, 2025)
    # This handles both single-digit and double-digit months/days
    for fmt in ["%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"]:
        try:
            parsed = dt.datetime.strptime(s, fmt).date()
            # Verify it's a reasonable date (not too far in past/future)
            if parsed.year >= 2000 and parsed.year <= 2100:
                return parsed
        except ValueError:
            continue
    return None


def _parse_decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None
    s = s.replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


_DIV_RE = re.compile(r"\bDIV\.", re.IGNORECASE)
_SPEC_DIV_RE = re.compile(r"\bSPEC\.DIV\.", re.IGNORECASE)
_FOREIGN_DIV_RE = re.compile(r"\bFOREIGN\s+DIV", re.IGNORECASE)
_BUY_RE = re.compile(r"^\s*buy\b", re.IGNORECASE)
_SELL_RE = re.compile(r"^\s*sell\b", re.IGNORECASE)
_INTEREST_RE = re.compile(r"\binterest\b", re.IGNORECASE)
_FEE_RE = re.compile(r"\bfee\b|\bvat\b|admin\b|broker\b|stt\b|tax\b", re.IGNORECASE)
_TRANSFER_RE = re.compile(r"\btrf\b|\btransfer\b|\binter a/c\b", re.IGNORECASE)


def derive_action_from_description(description: str) -> str:
    d = (description or "").strip()
    if _SPEC_DIV_RE.search(d):
        return "SpecialDividend"
    if _FOREIGN_DIV_RE.search(d):
        return "ForeignDividend"
    if _DIV_RE.search(d):
        return "Dividend"
    if _BUY_RE.search(d):
        return "Buy"
    if _SELL_RE.search(d):
        return "Sell"
    if _INTEREST_RE.search(d):
        return "Interest"
    if _TRANSFER_RE.search(d):
        return "Transfer"
    if _FEE_RE.search(d):
        return "Fee"
    return "Other"


def parse_transaction_history_csv(file_bytes: bytes, encoding: str = "utf-8-sig") -> list[ParsedTransactionRow]:
    text = file_bytes.decode(encoding, errors="replace")
    lines = text.splitlines()
    
    # Find the header row (contains "Date,Account Number,Description,Share code,Quantity,Value")
    header_idx = None
    for i, line in enumerate(lines):
        if "Date" in line and "Description" in line and ("Share code" in line or "Share Code" in line):
            header_idx = i
            break
    
    if header_idx is None:
        raise ValueError(
            "Could not find header row with required columns: 'Date', 'Description', 'Share code'. "
            "Please ensure your CSV file contains these columns in the header row."
        )
    
    # Read CSV starting from the header row
    reader = csv.DictReader(io.StringIO("\n".join(lines[header_idx:])))
    out: list[ParsedTransactionRow] = []
    
    for raw_row in reader:
        # Normalize column names (strip whitespace, handle case variations)
        raw_row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k is not None}
        
        # Skip empty rows
        date_str = raw_row.get("Date", "").strip()
        if not date_str:
            continue
        
        txn_date = _parse_date(date_str)
        if txn_date is None:
            # Log warning but continue processing (skip invalid date rows)
            # This allows the file to be processed even if some rows have bad dates
            continue
        
        # Map column names (CSV uses "Share code" with space, "Quantity" not "TradeQty")
        # Note: "Share code" column often contains account types (I.CSH, T.CSH), not actual share codes
        share_code_col = (raw_row.get("Share code") or raw_row.get("Share Code") or raw_row.get("ShareCode") or "").strip()
        description = (raw_row.get("Description") or "").strip()
        
        # Extract share code from description (e.g., "DIV. 1549 BOXER" -> "BOXER", "DIV. 743 CAPITEC" -> "CAPITEC")
        # Patterns: "DIV. <qty> <CODE>", "SPEC.DIV. <qty> <CODE>", "FOREIGN DIV. <qty> <CODE>", etc.
        share_code = ""
        share_name = ""
        if description:
            # Try to extract share code from patterns like:
            # "DIV. 1549 BOXER" -> BOXER
            # "DIV. 743 CAPITEC" -> CAPITEC
            # "FOREIGN DIV. 3061 BATS" -> BATS
            parts = description.split()
            for i, part in enumerate(parts):
                # Look for patterns where a number is followed by an uppercase alphabetic code
                if part.replace(".", "").isdigit() and i + 1 < len(parts):
                    next_part = parts[i + 1].strip().upper()
                    # Check if it looks like a share code (2-6 uppercase letters, possibly with dots)
                    if next_part.replace(".", "").isalpha() and 2 <= len(next_part.replace(".", "")) <= 6:
                        share_code = next_part.replace(".", "")
                        share_name = next_part
                        break
            
            # Fallback: if no pattern match, use the "Share code" column if it's not an account type
            if not share_code and share_code_col and share_code_col not in ["I.CSH", "T.CSH", "I.CSH.", "T.CSH."]:
                share_code = share_code_col.replace(".", "")
                share_name = share_code_col
        
        action = derive_action_from_description(description)
        
        # Map Quantity -> trade_qty, Value -> value
        quantity = _parse_decimal(raw_row.get("Quantity") or raw_row.get("TradeQty"))
        value = _parse_decimal(raw_row.get("Value"))
        
        out.append(
            ParsedTransactionRow(
                raw=raw_row,
                txn_date=txn_date,
                share_code=share_code,
                share_name=share_name,
                action=action,
                trade_qty=quantity,
                trade_price_cents=None,  # Not in this CSV format
                value=value,
                description=description,
            )
        )
    return out


