from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class ParsedMonthlyShareValueRow:
    raw: dict
    year: int
    month: int
    share_name: str
    currency: str
    total_quantity: Decimal | None
    total_value: Decimal | None
    share_code: str


def _parse_int(value: str | None) -> int:
    return int(str(value).strip())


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


def parse_monthly_share_values_csv(file_bytes: bytes, encoding: str = "utf-8-sig") -> list[ParsedMonthlyShareValueRow]:
    text = file_bytes.decode(encoding, errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    out: list[ParsedMonthlyShareValueRow] = []
    for raw_row in reader:
        raw_row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k is not None}
        out.append(
            ParsedMonthlyShareValueRow(
                raw=raw_row,
                year=_parse_int(raw_row.get("Year")),
                month=_parse_int(raw_row.get("Month")),
                share_name=(raw_row.get("ShareName") or "").strip(),
                currency=(raw_row.get("Currency") or "").strip(),
                total_quantity=_parse_decimal(raw_row.get("TotalQuantity")),
                total_value=_parse_decimal(raw_row.get("TotalValue")),
                share_code=(raw_row.get("ShareCode") or "").strip(),
            )
        )
    return out


