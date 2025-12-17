from __future__ import annotations

from django.db import IntegrityError, transaction
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InvestecTransaction
from .parsers.investec import parse_investec_csv


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})


class InvestecUploadView(APIView):
    """
    Upload Investec CSV and import rows into Postgres.

    POST multipart/form-data with:
      - file: CSV
    """

    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"error": "Missing multipart field: file"}, status=400)

        file_bytes = upload.read()
        parsed_rows = parse_investec_csv(file_bytes=file_bytes)

        inserted = 0
        skipped = 0
        errors: list[dict] = []

        with transaction.atomic():
            for idx, row in enumerate(parsed_rows):
                row_hash = InvestecTransaction.compute_row_hash(row.raw)
                try:
                    InvestecTransaction.objects.create(
                        source="investec",
                        account_id=row.account_id,
                        txn_date=row.txn_date,
                        description=row.description,
                        reference=row.reference,
                        amount=row.amount,
                        balance=row.balance,
                        currency=row.currency,
                        raw=row.raw,
                        row_hash=row_hash,
                    )
                    inserted += 1
                except IntegrityError:
                    skipped += 1
                except Exception as exc:  # keep import resilient
                    errors.append({"row": idx, "error": str(exc)})

        return Response(
            {
                "filename": getattr(upload, "name", ""),
                "rows_read": len(parsed_rows),
                "inserted": inserted,
                "skipped_duplicates": skipped,
                "errors": errors,
            }
        )


