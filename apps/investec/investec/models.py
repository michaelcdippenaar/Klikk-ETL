from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from django.db import models


class InvestecUploadedFile(models.Model):
    """
    Tracks every file that was uploaded via the API/console so it can't be missed.
    """

    class FileType(models.TextChoices):
        HOLDINGS = "holdings", "Holdings"
        MONTHLY_SHARE_VALUES = "monthly_share_values", "Monthly Share Values"
        TRANSACTION_HISTORY = "transaction_history", "Transaction History"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    file_type = models.CharField(max_length=64, choices=FileType.choices)
    original_name = models.CharField(max_length=512, blank=True, default="")
    file = models.FileField(upload_to="uploads/investec/")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(blank=True, default="")

    rows_read = models.IntegerField(default=0)
    rows_inserted = models.IntegerField(default=0)
    rows_skipped = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.file_type}:{self.original_name or self.id}"


class DimMonth(models.Model):
    year = models.IntegerField()
    month = models.IntegerField()
    year_month = models.CharField(max_length=7)  # YYYY-MM

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["year", "month"], name="uq_dimmonth_year_month"),
            models.UniqueConstraint(fields=["year_month"], name="uq_dimmonth_yearmonth"),
        ]

    def __str__(self) -> str:
        return self.year_month


class DimCurrency(models.Model):
    code = models.CharField(max_length=8, unique=True)

    def __str__(self) -> str:
        return self.code


class DimInstrument(models.Model):
    """
    Instrument dimension.
    For JSE-listed shares, ShareCode (e.g. ABG) should match.
    """

    instrument_description = models.CharField(max_length=512)
    share_code = models.CharField(max_length=32, blank=True, default="", db_index=True)

    region = models.CharField(max_length=64, blank=True, default="")  # e.g. Domestic
    asset_type = models.CharField(max_length=64, blank=True, default="")  # e.g. Equity/Cash/Fund
    industry = models.CharField(max_length=128, blank=True, default="")  # e.g. Banks

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["share_code"],
                condition=~models.Q(share_code=""),
                name="uq_diminstrument_sharecode_nonblank",
            )
        ]

    def __str__(self) -> str:
        return f"{self.share_code} {self.instrument_description}".strip()


class FactHoldingsSnapshot(models.Model):
    """
    Fact table for holdings snapshots at month grain.
    """

    uploaded_file = models.ForeignKey(InvestecUploadedFile, on_delete=models.PROTECT, related_name="holdings_facts")
    month = models.ForeignKey(DimMonth, on_delete=models.PROTECT)
    instrument = models.ForeignKey(DimInstrument, on_delete=models.PROTECT)
    currency = models.ForeignKey(DimCurrency, on_delete=models.PROTECT)

    # Requested: include everything B-L (for your holdings export), plus Annual Income, %, Profit/Loss, etc.
    quantity = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    pending_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    demat_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)

    reference_unit_cost = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    reference_cost = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    reference_price = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    reference_value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)

    base_unit_cost = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    base_cost = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    base_price = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    base_value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)

    exchange_rate = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    profit_loss = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)

    asset_class_pct = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    portfolio_pct = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    yield_pct = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    annual_income = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)

    raw = models.JSONField(default=dict)
    row_hash = models.CharField(max_length=64, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["month", "instrument", "currency", "row_hash"], name="uq_holdings_dedupe")
        ]
        indexes = [
            models.Index(fields=["month"]),
            models.Index(fields=["instrument"]),
        ]


class FactMonthlyShareValue(models.Model):
    """
    Fact table for monthly share values (from Monthly_Share_Values_Final_FIXED_v2.csv or derived holdings).
    """

    uploaded_file = models.ForeignKey(InvestecUploadedFile, on_delete=models.PROTECT, related_name="monthly_value_facts")
    month = models.ForeignKey(DimMonth, on_delete=models.PROTECT)
    instrument = models.ForeignKey(DimInstrument, on_delete=models.PROTECT)
    currency = models.ForeignKey(DimCurrency, on_delete=models.PROTECT)

    total_quantity = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    total_value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    share_name = models.CharField(max_length=512, blank=True, default="")

    raw = models.JSONField(default=dict)
    row_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["month", "instrument", "currency", "row_hash"], name="uq_monthly_values_dedupe")
        ]
        indexes = [
            models.Index(fields=["month"]),
            models.Index(fields=["instrument"]),
        ]


class ListedShareTransactions(models.Model):
    """
    Fact table for listed share transactions (from TransactionHistory_Parsed_WithRefinedActions.csv).
    Action must be derived from Description.
    """

    uploaded_file = models.ForeignKey(InvestecUploadedFile, on_delete=models.PROTECT, related_name="transaction_facts")
    txn_date = models.DateField()

    instrument = models.ForeignKey(DimInstrument, on_delete=models.PROTECT, null=True, blank=True)
    currency = models.ForeignKey(DimCurrency, on_delete=models.PROTECT, null=True, blank=True)

    action = models.CharField(max_length=64)
    description = models.TextField(blank=True, default="")

    trade_qty = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    trade_price_cents = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)

    raw = models.JSONField(default=dict)
    row_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["txn_date"]),
            models.Index(fields=["action", "txn_date"]),
        ]

    @staticmethod
    def compute_row_hash(raw_row: dict) -> str:
        """
        Stable hash for dedupe. We hash the full raw row, with sorted keys.
        """
        payload = json.dumps(raw_row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


