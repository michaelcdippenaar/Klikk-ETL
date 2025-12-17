from __future__ import annotations

from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InvestecUploadedFile


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})


class _BaseUploadView(APIView):
    """Base view for file uploads. Just stores the file, doesn't process it."""
    parser_classes = [MultiPartParser]
    file_type: str

    def post(self, request):
        upload_file = request.FILES.get("file")
        if upload_file is None:
            return Response(
                {
                    "error": "Missing required field: 'file'",
                    "message": "Please provide a file in the 'file' multipart form field",
                },
                status=400,
            )

        filename = getattr(upload_file, "name", "")
        if not filename.lower().endswith((".csv", ".xlsx", ".xls")):
            return Response(
                {
                    "error": "Invalid file type",
                    "message": f"File must be CSV or Excel (.csv, .xlsx, .xls)",
                },
                status=400,
            )

        # Just store the file - processing happens separately
        uploaded = InvestecUploadedFile.objects.create(
            file_type=self.file_type,
            original_name=filename,
            file=upload_file,
            status=InvestecUploadedFile.Status.PENDING,
        )

        return Response(
            {
                "success": True,
                "upload_id": str(uploaded.id),
                "file_type": uploaded.file_type,
                "original_name": uploaded.original_name,
                "status": uploaded.status,
                "message": f"File uploaded successfully. Use 'python manage.py process_uploads' to process it.",
            },
            status=201,
        )


class HoldingsUploadApiView(_BaseUploadView):
    file_type = InvestecUploadedFile.FileType.HOLDINGS


class MonthlyShareValuesUploadApiView(_BaseUploadView):
    file_type = InvestecUploadedFile.FileType.MONTHLY_SHARE_VALUES


class TransactionHistoryUploadApiView(_BaseUploadView):
    file_type = InvestecUploadedFile.FileType.TRANSACTION_HISTORY


class ProcessUploadApiView(APIView):
    """API endpoint to process a single file by upload_id."""
    
    def post(self, request):
        from investec.services.importers import process_upload
        from django.utils import timezone
        
        upload_id = request.data.get("upload_id")
        if not upload_id:
            return Response(
                {"error": "Missing required field: 'upload_id'"},
                status=400,
            )
        
        try:
            upload = InvestecUploadedFile.objects.get(id=upload_id)
        except InvestecUploadedFile.DoesNotExist:
            return Response(
                {"error": f"Upload with id '{upload_id}' not found"},
                status=404,
            )
        
        if upload.status == InvestecUploadedFile.Status.PROCESSED:
            return Response(
                {"message": "File already processed", "upload_id": str(upload.id)},
                status=200,
            )
        
        try:
            result = process_upload(upload)
            upload.status = InvestecUploadedFile.Status.PROCESSED
            upload.error = ""
            upload.rows_read = result.rows_read
            upload.rows_inserted = result.rows_inserted
            upload.rows_skipped = result.rows_skipped
            upload.processed_at = timezone.now()
            upload.save()
            
            return Response({
                "success": True,
                "upload_id": str(upload.id),
                "status": "processed",
                "rows_read": result.rows_read,
                "rows_inserted": result.rows_inserted,
                "rows_skipped": result.rows_skipped,
            })
        except Exception as e:
            upload.status = InvestecUploadedFile.Status.FAILED
            upload.error = str(e)[:10000]
            upload.processed_at = timezone.now()
            upload.save()
            
            return Response({
                "success": False,
                "upload_id": str(upload.id),
                "status": "failed",
                "error": str(e),
            }, status=500)


class ProcessUploadsApiView(APIView):
    """Optional API endpoint to trigger processing of pending uploads."""
    
    def post(self, request):
        from investec.services.importers import process_upload
        from django.utils import timezone
        
        upload_id = request.data.get("upload_id")
        file_type = request.data.get("file_type")
        limit = request.data.get("limit", 10)
        
        queryset = InvestecUploadedFile.objects.filter(status=InvestecUploadedFile.Status.PENDING)
        if upload_id:
            queryset = queryset.filter(id=upload_id)
        if file_type:
            queryset = queryset.filter(file_type=file_type)
        
        queryset = queryset.order_by("created_at")[:limit]
        
        results = []
        for upload in queryset:
            try:
                result = process_upload(upload)
                upload.status = InvestecUploadedFile.Status.PROCESSED
                upload.error = ""
                upload.rows_read = result.rows_read
                upload.rows_inserted = result.rows_inserted
                upload.rows_skipped = result.rows_skipped
                upload.processed_at = timezone.now()
                upload.save()
                results.append({
                    "upload_id": str(upload.id),
                    "status": "processed",
                    "rows_inserted": result.rows_inserted,
                    "rows_skipped": result.rows_skipped,
                })
            except Exception as e:
                upload.status = InvestecUploadedFile.Status.FAILED
                upload.error = str(e)[:10000]
                upload.processed_at = timezone.now()
                upload.save()
                results.append({
                    "upload_id": str(upload.id),
                    "status": "failed",
                    "error": str(e),
                })
        
        return Response({
            "processed": len(results),
            "results": results,
        })


