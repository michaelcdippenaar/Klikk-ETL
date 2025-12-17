from __future__ import annotations

from django.core.management.base import BaseCommand

from investec.models import InvestecUploadedFile
from investec.services.importers import process_upload
from django.utils import timezone


class Command(BaseCommand):
    help = "Process pending uploaded files"

    def add_arguments(self, parser):
        parser.add_argument(
            "--upload-id",
            type=str,
            help="Process a specific upload by ID",
        )
        parser.add_argument(
            "--file-type",
            type=str,
            choices=["holdings", "monthly_share_values", "transaction_history"],
            help="Process only files of this type",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Limit number of files to process",
        )

    def handle(self, *args, **options):
        upload_id = options.get("upload_id")
        file_type = options.get("file_type")
        limit = options.get("limit")

        # Build query
        queryset = InvestecUploadedFile.objects.filter(status=InvestecUploadedFile.Status.PENDING)
        
        if upload_id:
            queryset = queryset.filter(id=upload_id)
        if file_type:
            queryset = queryset.filter(file_type=file_type)
        
        queryset = queryset.order_by("created_at")
        if limit:
            queryset = queryset[:limit]

        count = queryset.count()
        if count == 0:
            self.stdout.write(self.style.WARNING("No pending uploads found"))
            return

        self.stdout.write(f"Processing {count} pending upload(s)...")

        processed = 0
        failed = 0

        for upload in queryset:
            self.stdout.write(f"\nProcessing: {upload.original_name} (ID: {upload.id})")
            try:
                result = process_upload(upload)
                
                # Update status
                upload.status = InvestecUploadedFile.Status.PROCESSED
                upload.error = ""
                upload.rows_read = result.rows_read
                upload.rows_inserted = result.rows_inserted
                upload.rows_skipped = result.rows_skipped
                upload.processed_at = timezone.now()
                upload.save()
                
                self.stdout.write(
                    self.style.SUCCESS(
                        f"✓ Processed: {result.rows_inserted} inserted, "
                        f"{result.rows_skipped} skipped from {result.rows_read} rows"
                    )
                )
                processed += 1
            except Exception as e:
                upload.status = InvestecUploadedFile.Status.FAILED
                upload.error = str(e)[:10000]  # Truncate long errors
                upload.processed_at = timezone.now()
                upload.save()
                
                self.stdout.write(
                    self.style.ERROR(f"✗ Failed: {str(e)}")
                )
                failed += 1

        self.stdout.write(
            self.style.SUCCESS(f"\nCompleted: {processed} processed, {failed} failed")
        )

