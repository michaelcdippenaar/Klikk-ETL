from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging

from django.db import IntegrityError, transaction, connection
from django.utils import timezone

logger = logging.getLogger(__name__)

from ..models import (
    DimCurrency,
    DimInstrument,
    DimMonth,
    FactHoldingsSnapshot,
    FactMonthlyShareValue,
    InvestecUploadedFile,
    ListedShareTransactions,
)
from ..parsers.holdings import parse_holdings_csv
from ..parsers.monthly_share_values import parse_monthly_share_values_csv
from ..parsers.transaction_history import parse_transaction_history_csv


def _year_month_str(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def get_dim_month(year: int, month: int) -> DimMonth:
    ym = _year_month_str(year, month)
    obj, _ = DimMonth.objects.get_or_create(year=year, month=month, defaults={"year_month": ym})
    if obj.year_month != ym:
        obj.year_month = ym
        obj.save(update_fields=["year_month"])
    return obj


def get_dim_currency(code: str) -> DimCurrency:
    code = (code or "").strip()
    if code == "":
        code = "ZAR"
    obj, _ = DimCurrency.objects.get_or_create(code=code)
    return obj


def get_dim_instrument(share_code: str, description: str, region: str = "", asset_type: str = "", industry: str = "") -> DimInstrument:
    share_code = (share_code or "").strip()
    description = (description or "").strip() or share_code or "Unknown"

    if share_code:
        obj, _ = DimInstrument.objects.get_or_create(
            share_code=share_code,
            defaults={
                "instrument_description": description,
                "region": region,
                "asset_type": asset_type,
                "industry": industry,
            },
        )
        # Best-effort backfill
        changed = False
        for field, val in (
            ("instrument_description", description),
            ("region", region),
            ("asset_type", asset_type),
            ("industry", industry),
        ):
            if val and getattr(obj, field) != val:
                setattr(obj, field, val)
                changed = True
        if changed:
            obj.save()
        return obj

    # No share code: keep a stable dimension row per description (fund/cash names).
    obj, _ = DimInstrument.objects.get_or_create(
        share_code="",
        instrument_description=description,
        defaults={"region": region, "asset_type": asset_type, "industry": industry},
    )
    return obj


@dataclass(frozen=True)
class ImportResult:
    rows_read: int
    rows_inserted: int
    rows_skipped: int


def compute_row_hash(raw_row: dict) -> str:
    payload = json.dumps(raw_row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def import_holdings(upload: InvestecUploadedFile) -> ImportResult:
    file_bytes = upload.file.read()
    if not file_bytes or len(file_bytes) == 0:
        raise ValueError("Uploaded file is empty")
    
    try:
        parsed = parse_holdings_csv(file_bytes=file_bytes, filename=upload.original_name or upload.file.name)
    except Exception as e:
        logger.error(f"Error parsing holdings CSV for {upload.original_name}: {e}", exc_info=True)
        raise ValueError(f"Failed to parse file: {e}")

    if len(parsed) == 0:
        logger.warning(f"No valid holdings rows found in file: {upload.original_name}")
        # Don't fail - return empty result
        return ImportResult(rows_read=0, rows_inserted=0, rows_skipped=0)

    inserted = 0
    skipped = 0
    errors = []
    with transaction.atomic():
        for idx, row in enumerate(parsed, start=1):
            try:
                month = get_dim_month(row.year, row.month)
                currency = get_dim_currency(row.currency)
                instrument = get_dim_instrument(
                    share_code=row.share_code,
                    description=row.instrument_description,
                    region=row.region,
                    asset_type=row.asset_type,
                    industry=row.industry,
                )
                row_hash = compute_row_hash(row.raw)
                try:
                    FactHoldingsSnapshot.objects.create(
                        uploaded_file=upload,
                        month=month,
                        instrument=instrument,
                        currency=currency,
                        quantity=row.quantity,
                        pending_qty=row.pending_qty,
                        demat_qty=row.demat_qty,
                        reference_unit_cost=row.reference_unit_cost,
                        reference_cost=row.reference_cost,
                        reference_price=row.reference_price,
                        reference_value=row.reference_value,
                        base_unit_cost=row.base_unit_cost,
                        base_cost=row.base_cost,
                        base_price=row.base_price,
                        base_value=row.base_value,
                        exchange_rate=row.exchange_rate,
                        profit_loss=row.profit_loss,
                        asset_class_pct=row.asset_class_pct,
                        portfolio_pct=row.portfolio_pct,
                        yield_pct=row.yield_pct,
                        annual_income=row.annual_income,
                        raw=row.raw,
                        row_hash=row_hash,
                    )
                    inserted += 1
                except IntegrityError:
                    skipped += 1
                except Exception as e:
                    error_msg = f"Row {idx} ({row.share_code or row.instrument_description}): {e}"
                    logger.warning(f"Error inserting holdings row: {error_msg}")
                    errors.append(error_msg)
                    skipped += 1
            except Exception as e:
                error_msg = f"Row {idx}: {e}"
                logger.warning(f"Error processing holdings row: {error_msg}")
                errors.append(error_msg)
                skipped += 1
    
    if errors:
        logger.info(f"Processed {upload.original_name}: {inserted} inserted, {skipped} skipped. Errors: {len(errors)}")
    
    # Only fail if no rows were successfully inserted AND we had rows to process
    if inserted == 0 and len(parsed) > 0:
        error_summary = "; ".join(errors[:5])  # Show first 5 errors
        if len(errors) > 5:
            error_summary += f" ... and {len(errors) - 5} more"
        raise ValueError(f"No rows could be inserted. Errors: {error_summary}")
    
    return ImportResult(rows_read=len(parsed), rows_inserted=inserted, rows_skipped=skipped)


def import_monthly_share_values(upload: InvestecUploadedFile) -> ImportResult:
    file_bytes = upload.file.read()
    if not file_bytes or len(file_bytes) == 0:
        raise ValueError("Uploaded file is empty")
    
    try:
        parsed = parse_monthly_share_values_csv(file_bytes=file_bytes)
    except Exception as e:
        logger.error(f"Error parsing monthly share values CSV for {upload.original_name}: {e}", exc_info=True)
        raise ValueError(f"Failed to parse file: {e}")
    
    if len(parsed) == 0:
        logger.warning(f"No valid monthly share value rows found in file: {upload.original_name}")
        # Don't fail - return empty result
        return ImportResult(rows_read=0, rows_inserted=0, rows_skipped=0)
    
    inserted = 0
    skipped = 0
    errors = []
    with transaction.atomic():
        for idx, row in enumerate(parsed, start=1):
            try:
                month = get_dim_month(row.year, row.month)
                currency = get_dim_currency(row.currency)
                instrument = get_dim_instrument(
                    share_code=row.share_code,
                    description=row.share_name,
                    asset_type="Fund" if not row.share_code else "Equity",
                )
                row_hash = compute_row_hash(row.raw)
                try:
                    FactMonthlyShareValue.objects.create(
                        uploaded_file=upload,
                        month=month,
                        instrument=instrument,
                        currency=currency,
                        total_quantity=row.total_quantity,
                        total_value=row.total_value,
                        share_name=row.share_name,
                        raw=row.raw,
                        row_hash=row_hash,
                    )
                    inserted += 1
                except IntegrityError:
                    skipped += 1
                except Exception as e:
                    error_msg = f"Row {idx} ({row.share_code or row.share_name}): {e}"
                    logger.warning(f"Error inserting monthly share value row: {error_msg}")
                    errors.append(error_msg)
                    skipped += 1
            except Exception as e:
                error_msg = f"Row {idx}: {e}"
                logger.warning(f"Error processing monthly share value row: {error_msg}")
                errors.append(error_msg)
                skipped += 1
    
    if errors:
        logger.info(f"Processed {upload.original_name}: {inserted} inserted, {skipped} skipped. Errors: {len(errors)}")
    
    # Only fail if no rows were successfully inserted AND we had rows to process
    if inserted == 0 and len(parsed) > 0:
        error_summary = "; ".join(errors[:5])  # Show first 5 errors
        if len(errors) > 5:
            error_summary += f" ... and {len(errors) - 5} more"
        raise ValueError(f"No rows could be inserted. Errors: {error_summary}")
    
    return ImportResult(rows_read=len(parsed), rows_inserted=inserted, rows_skipped=skipped)


def import_transaction_history(upload: InvestecUploadedFile) -> ImportResult:
    file_bytes = upload.file.read()
    if not file_bytes or len(file_bytes) == 0:
        raise ValueError("Uploaded file is empty")
    
    try:
        parsed = parse_transaction_history_csv(file_bytes=file_bytes)
    except Exception as e:
        logger.error(f"Error parsing transaction history CSV for {upload.original_name}: {e}", exc_info=True)
        raise ValueError(f"Failed to parse file: {e}")
    
    if len(parsed) == 0:
        logger.warning(f"No valid transaction rows found in file: {upload.original_name}")
        # Don't fail - return empty result
        return ImportResult(rows_read=0, rows_inserted=0, rows_skipped=0)
    
    inserted = 0
    skipped = 0
    errors = []
    with transaction.atomic():
        for idx, row in enumerate(parsed, start=1):
            try:
                instrument = None
                if row.share_code or row.share_name:
                    instrument = get_dim_instrument(
                        share_code=row.share_code,
                        description=row.share_name or row.share_code,
                        asset_type="Equity" if row.share_code else "",
                    )
                row_hash = ListedShareTransactions.compute_row_hash(row.raw)
                try:
                    ListedShareTransactions.objects.create(
                        uploaded_file=upload,
                        txn_date=row.txn_date,
                        instrument=instrument,
                        currency=None,
                        action=row.action,
                        description=row.description,
                        trade_qty=row.trade_qty,
                        trade_price_cents=row.trade_price_cents,
                        value=row.value,
                        raw=row.raw,
                        row_hash=row_hash,
                    )
                    inserted += 1
                except IntegrityError:
                    skipped += 1
                except Exception as e:
                    error_msg = f"Row {idx} ({row.txn_date} - {row.description[:50]}): {e}"
                    logger.warning(f"Error inserting transaction row: {error_msg}")
                    errors.append(error_msg)
                    skipped += 1
            except Exception as e:
                error_msg = f"Row {idx}: {e}"
                logger.warning(f"Error processing transaction row: {error_msg}")
                errors.append(error_msg)
                skipped += 1
    
    if errors:
        logger.info(f"Processed {upload.original_name}: {inserted} inserted, {skipped} skipped. Errors: {len(errors)}")
    
    # Only fail if no rows were successfully inserted AND we had rows to process
    if inserted == 0 and len(parsed) > 0:
        error_summary = "; ".join(errors[:5])  # Show first 5 errors
        if len(errors) > 5:
            error_summary += f" ... and {len(errors) - 5} more"
        raise ValueError(f"No rows could be inserted. Errors: {error_summary}")
    
    return ImportResult(rows_read=len(parsed), rows_inserted=inserted, rows_skipped=skipped)




def process_upload(upload: InvestecUploadedFile) -> ImportResult:
    """
    Process an uploaded file. Returns ImportResult but does NOT update upload status.
    Caller is responsible for updating the upload status after processing.
    """
    # Ensure file cursor at start
    if upload.file.closed:
        upload.file.open("rb")
    else:
        upload.file.seek(0)
    
    if upload.file_type == InvestecUploadedFile.FileType.HOLDINGS:
        return import_holdings(upload)
    if upload.file_type == InvestecUploadedFile.FileType.MONTHLY_SHARE_VALUES:
        return import_monthly_share_values(upload)
    if upload.file_type == InvestecUploadedFile.FileType.TRANSACTION_HISTORY:
        return import_transaction_history(upload)
    raise ValueError(f"Unsupported file_type: {upload.file_type}")


