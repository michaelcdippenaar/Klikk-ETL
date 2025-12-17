from django.contrib import admin

from .models import (
    DimCurrency,
    DimInstrument,
    DimMonth,
    FactHoldingsSnapshot,
    FactMonthlyShareValue,
    InvestecUploadedFile,
    ListedShareTransactions,
)


@admin.register(InvestecUploadedFile)
class InvestecUploadedFileAdmin(admin.ModelAdmin):
    list_display = ("id", "file_type", "original_name", "status", "rows_read", "rows_inserted", "created_at", "processed_at")
    list_filter = ("file_type", "status")
    search_fields = ("original_name",)


@admin.register(DimMonth)
class DimMonthAdmin(admin.ModelAdmin):
    list_display = ("year_month", "year", "month")
    search_fields = ("year_month",)


@admin.register(DimCurrency)
class DimCurrencyAdmin(admin.ModelAdmin):
    list_display = ("code",)
    search_fields = ("code",)


@admin.register(DimInstrument)
class DimInstrumentAdmin(admin.ModelAdmin):
    list_display = ("share_code", "instrument_description", "region", "asset_type", "industry")
    search_fields = ("share_code", "instrument_description", "industry")
    list_filter = ("region", "asset_type", "industry")


@admin.register(FactHoldingsSnapshot)
class FactHoldingsSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "month", "instrument", "currency", "quantity", "base_value", "profit_loss", "created_at")
    list_filter = ("currency",)
    search_fields = ("instrument__share_code", "instrument__instrument_description", "uploaded_file__original_name")


@admin.register(FactMonthlyShareValue)
class FactMonthlyShareValueAdmin(admin.ModelAdmin):
    list_display = ("id", "month", "instrument", "currency", "total_quantity", "total_value", "created_at")
    search_fields = ("instrument__share_code", "share_name", "uploaded_file__original_name")
    list_filter = ("currency",)


@admin.register(ListedShareTransactions)
class ListedShareTransactionsAdmin(admin.ModelAdmin):
    list_display = ("id", "txn_date", "action", "instrument", "value", "created_at")
    list_filter = ("action",)
    search_fields = ("description", "instrument__share_code", "uploaded_file__original_name")


