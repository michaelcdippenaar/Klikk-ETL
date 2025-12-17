from __future__ import annotations

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class ParsedHoldingsRow:
    raw: dict
    instrument_description: str
    share_code: str
    region: str
    asset_type: str
    industry: str

    currency: str
    year: int
    month: int

    # Numeric fields (best effort)
    quantity: Decimal | None = None
    pending_qty: Decimal | None = None
    demat_qty: Decimal | None = None

    reference_unit_cost: Decimal | None = None
    reference_cost: Decimal | None = None
    reference_price: Decimal | None = None
    reference_value: Decimal | None = None

    base_unit_cost: Decimal | None = None
    base_cost: Decimal | None = None
    base_price: Decimal | None = None
    base_value: Decimal | None = None

    exchange_rate: Decimal | None = None
    profit_loss: Decimal | None = None

    asset_class_pct: Decimal | None = None
    portfolio_pct: Decimal | None = None
    yield_pct: Decimal | None = None
    annual_income: Decimal | None = None


_HOLDINGS_DATE_RE = re.compile(r"Holdings-(\d{8})")


def parse_snapshot_year_month_from_filename(filename: str) -> tuple[int, int]:
    """
    Holdings-YYYYMMDD... -> (YYYY, MM)
    """
    m = _HOLDINGS_DATE_RE.search(filename or "")
    if not m:
        today = dt.date.today()
        return today.year, today.month
    yyyymmdd = m.group(1)
    d = dt.datetime.strptime(yyyymmdd, "%Y%m%d").date()
    return d.year, d.month


def _parse_decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    s = str(value).strip().strip('"')
    if s == "":
        return None
    s = s.replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def parse_holdings_csv(file_bytes: bytes, filename: str, encoding: str = "utf-8-sig") -> list[ParsedHoldingsRow]:
    text = file_bytes.decode(encoding, errors="replace")
    reader = csv.DictReader(io.StringIO(text))

    year, month = parse_snapshot_year_month_from_filename(filename)

    parsed: list[ParsedHoldingsRow] = []
    current_region = ""
    current_asset_type = ""
    current_industry = ""

    for raw_row in reader:
        raw_row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k is not None}

        name = (raw_row.get("Name") or "").strip().strip('"')
        code = (raw_row.get("Code") or "").strip().strip('"')

        investment_category = (raw_row.get("Investment Category") or "").strip().strip('"')
        asset_type = (raw_row.get("Asset Type") or "").strip().strip('"')
        sector = (raw_row.get("Sector") or "").strip().strip('"')

        # Hierarchy/subtotals: these lines generally have blank code.
        if code == "":
            if name:
                # Example: Domestic Investments / Equity / Banks
                if investment_category:
                    current_region = investment_category
                elif name.lower().startswith("domestic"):
                    current_region = "Domestic"

                if asset_type:
                    current_asset_type = asset_type
                elif name.lower() in {"equity", "cash"}:
                    current_asset_type = name

                if sector:
                    current_industry = sector
                else:
                    current_industry = name
            continue

        # Instrument row
        region = investment_category or current_region
        industry = sector or current_industry
        asset_type_final = asset_type or current_asset_type

        currency = (raw_row.get("Base Currency") or raw_row.get("Reference Currency") or "").strip().strip('"')

        parsed.append(
            ParsedHoldingsRow(
                raw=raw_row,
                instrument_description=name,
                share_code=code,
                region=region,
                asset_type=asset_type_final,
                industry=industry,
                currency=currency,
                year=year,
                month=month,
                quantity=_parse_decimal(raw_row.get("Quantity")),
                pending_qty=_parse_decimal(raw_row.get("Pending Qty")),
                demat_qty=_parse_decimal(raw_row.get("Demat Qty")),
                reference_unit_cost=_parse_decimal(raw_row.get("Reference Unit Cost")),
                reference_cost=_parse_decimal(raw_row.get("Reference Cost")),
                reference_price=_parse_decimal(raw_row.get("Reference Price")),
                reference_value=_parse_decimal(raw_row.get("Reference Value")),
                base_unit_cost=_parse_decimal(raw_row.get("Base Unit Cost")),
                base_cost=_parse_decimal(raw_row.get("Base Cost")),
                base_price=_parse_decimal(raw_row.get("Base Price")),
                base_value=_parse_decimal(raw_row.get("Base Value")),
                exchange_rate=_parse_decimal(raw_row.get("Exchange Rate")),
                profit_loss=_parse_decimal(raw_row.get("Profit/Loss")),
                asset_class_pct=_parse_decimal(raw_row.get("Asset Class %")),
                portfolio_pct=_parse_decimal(raw_row.get("Portfolio %")),
                yield_pct=_parse_decimal(raw_row.get("Yield %")),
                annual_income=_parse_decimal(raw_row.get("Annual Income")),
            )
        )

    return parsed


