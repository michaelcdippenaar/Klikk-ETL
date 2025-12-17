from __future__ import annotations

import os
import tempfile
from decimal import Decimal
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from investec.models import InvestecUploadedFile, ListedShareTransactions


TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="investec_test_media_")


@override_settings(
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    },
    MEDIA_ROOT=TEST_MEDIA_ROOT,
)
class TransactionHistoryUploadAndProcessTests(TestCase):
    def setUp(self) -> None:
        self.client = APIClient()

    def _load_csv_bytes(self) -> tuple[str, bytes]:
        """
        Use a repo fixture by default.

        Optionally, to run against a full export locally, set:
          INVESTEC_TXN_HISTORY_CSV=C:\\Users\\MC\\Downloads\\TransactionHistory-Financial Transactions-20221101-20251214.csv
        """
        env_path = os.getenv("INVESTEC_TXN_HISTORY_CSV")
        if env_path and Path(env_path).exists():
            p = Path(env_path)
            return p.name, p.read_bytes()

        fixture_path = Path(__file__).parent / "fixtures" / "transaction_history_sample.csv"
        return fixture_path.name, fixture_path.read_bytes()

    def test_upload_then_process_transaction_history(self) -> None:
        filename, file_bytes = self._load_csv_bytes()

        # 1) Upload: should store file and create a PENDING upload row
        upload_resp = self.client.post(
            "/api/v1/investec/uploads/transaction-history/",
            data={
                "file": SimpleUploadedFile(
                    filename,
                    file_bytes,
                    content_type="text/csv",
                )
            },
            format="multipart",
        )
        self.assertEqual(upload_resp.status_code, 201, upload_resp.content)
        upload_id = upload_resp.data["upload_id"]

        upload = InvestecUploadedFile.objects.get(id=upload_id)
        self.assertEqual(upload.status, InvestecUploadedFile.Status.PENDING)
        self.assertEqual(upload.file_type, InvestecUploadedFile.FileType.TRANSACTION_HISTORY)

        # 2) Process: should parse rows and insert facts
        process_resp = self.client.post(
            "/api/v1/investec/process/",
            data={"upload_id": upload_id},
            format="json",
        )
        self.assertEqual(process_resp.status_code, 200, process_resp.content)
        self.assertTrue(process_resp.data.get("success"))

        upload.refresh_from_db()
        self.assertEqual(upload.status, InvestecUploadedFile.Status.PROCESSED)
        self.assertGreater(upload.rows_inserted, 0)

        txns = list(ListedShareTransactions.objects.filter(uploaded_file=upload).order_by("txn_date", "id"))
        self.assertGreater(len(txns), 0)

        # 3) Assertions on deterministic normalization rules (based on parser behavior)
        # - Action derived from description
        # - Description preserved for auditability
        # - Monetary signs preserved

        # Dividend row: "DIV. 1549 BOXER" -> action Dividend, share_code extracted from description
        div = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="DIV. 1549 BOXER")
        self.assertEqual(div.action, "Dividend")
        self.assertEqual(div.txn_date.year, 2025)
        self.assertEqual(div.txn_date.month, 12)
        self.assertEqual(div.txn_date.day, 8)
        self.assertEqual(div.value, Decimal("701.70"))
        self.assertIn("DIV. 1549 BOXER", div.description)
        self.assertIsNotNone(div.instrument)
        self.assertEqual(div.instrument.share_code, "BOXER")

        # Foreign dividend: action ForeignDividend, share_code extracted from description
        fdiv = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="FOREIGN DIV.")
        self.assertEqual(fdiv.action, "ForeignDividend")
        self.assertEqual(fdiv.instrument.share_code, "BATS")
        self.assertEqual(fdiv.value, Decimal("43223.67"))

        # Special dividend: action SpecialDividend
        sdiv = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="SPEC.DIV.")
        self.assertEqual(sdiv.action, "SpecialDividend")
        self.assertEqual(sdiv.instrument.share_code, "OUTSURE")
        self.assertEqual(sdiv.value, Decimal("406.80"))

        # Interest: action Interest; no instrument derived
        interest = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="GROSS INTEREST")
        self.assertEqual(interest.action, "Interest")
        self.assertIsNone(interest.instrument)
        self.assertEqual(interest.value, Decimal("1417.90"))

        # Fee: action Fee
        fee = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="BROKER TRUSTEES FEE")
        self.assertEqual(fee.action, "Fee")
        self.assertIsNone(fee.instrument)
        self.assertEqual(fee.value, Decimal("-124.75"))

        # Transfer: action Transfer; sign preserved (negative)
        trf = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="TRF INCOME TO TRADING")
        self.assertEqual(trf.action, "Transfer")
        self.assertEqual(trf.value, Decimal("-22296.73"))

        # Other: unknown description -> action Other
        other = ListedShareTransactions.objects.get(uploaded_file=upload, description__icontains="INVESTEC BANK LTD")
        self.assertEqual(other.action, "Other")
        self.assertEqual(other.value, Decimal("-621202.18"))

        # 4) Re-processing should not duplicate (endpoint returns "already processed")
        process_resp_2 = self.client.post(
            "/api/v1/investec/process/",
            data={"upload_id": upload_id},
            format="json",
        )
        self.assertEqual(process_resp_2.status_code, 200, process_resp_2.content)
        self.assertIn("already", str(process_resp_2.data.get("message", "")).lower())


