from django.urls import path

from .views_api import (
    HealthView,
    HoldingsUploadApiView,
    MonthlyShareValuesUploadApiView,
    TransactionHistoryUploadApiView,
    ProcessUploadApiView,
    ProcessUploadsApiView,
)

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("uploads/holdings/", HoldingsUploadApiView.as_view(), name="upload-holdings"),
    path("uploads/monthly-share-values/", MonthlyShareValuesUploadApiView.as_view(), name="upload-monthly-share-values"),
    path("uploads/transaction-history/", TransactionHistoryUploadApiView.as_view(), name="upload-transaction-history"),
    path("process/", ProcessUploadApiView.as_view(), name="process-upload"),
    path("process-batch/", ProcessUploadsApiView.as_view(), name="process-uploads"),
]


