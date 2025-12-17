from __future__ import annotations

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable


@dataclass(frozen=True)
class ParsedInvestecRow:
    raw: dict
    account_id: str = ""
    txn_date: dt.date | None = None
    description: str = ""
    reference: str = ""
    amount: Decimal | None = None
    balance: Decimal | None = None
    currency: str = ""


_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
)


def _parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    s = value.strip()
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _parse_decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    s = value.strip()
    if s == "":
        return None

    # Handle common thousands separators and currency symbols.
    s = s.replace(",", "")
    s = s.replace(" ", "")
    s = s.replace("R", "")  # ZAR symbol often used
    s = s.replace("$", "")
    s = s.replace("£", "")
    s = s.replace("€", "")

    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _pick(d: dict, keys: Iterable[str]) -> str:
    for k in keys:
        if k in d and d[k] is not None and str(d[k]).strip() != "":
            return str(d[k]).strip()
    return ""


def parse_investec_csv(file_bytes: bytes, encoding: str = "utf-8-sig") -> list[ParsedInvestecRow]:
    """
    Parses Investec CSV exports with best-effort normalization.

    Because Investec CSV formats vary, this parser:
    - reads a DictReader
    - stores every row as `raw`
    - heuristically maps known column name variants into normalized fields
    """
    text = file_bytes.decode(encoding, errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    rows: list[ParsedInvestecRow] = []

    for raw_row in reader:
        raw_row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k is not None}

        date_s = _pick(raw_row, ("Date", "Transaction Date", "Posting Date", "Value Date"))
        desc = _pick(raw_row, ("Description", "Narrative", "Details", "Transaction Description"))
        ref = _pick(raw_row, ("Reference", "Beneficiary Reference", "Bank Reference"))
        currency = _pick(raw_row, ("Currency", "CCY"))
        if currency and not _CURRENCY_RE.match(currency):
            currency = ""

        amount_s = _pick(raw_row, ("Amount", "Transaction Amount", "Debit", "Credit"))
        balance_s = _pick(raw_row, ("Balance", "Running Balance"))
        account_id = _pick(raw_row, ("Account", "Account Number", "Account No", "Account ID"))

        parsed = ParsedInvestecRow(
            raw=raw_row,
            account_id=account_id,
            txn_date=_parse_date(date_s),
            description=desc,
            reference=ref,
            amount=_parse_decimal(amount_s),
            balance=_parse_decimal(balance_s),
            currency=currency,
        )
        rows.append(parsed)

    return rows


