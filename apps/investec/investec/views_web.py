from __future__ import annotations

from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views import View

from .models import InvestecUploadedFile


class ConsoleIndexView(View):
    def get(self, request):
        # Get filter from query params
        file_type_filter = request.GET.get("type", "")
        
        # Build queryset - filter before slicing
        uploads = InvestecUploadedFile.objects.all()
        if file_type_filter:
            uploads = uploads.filter(file_type=file_type_filter)
        uploads = uploads.order_by("-created_at")[:200]
        
        return render(
            request,
            "investec/console_index.html",
            {
                "uploads": uploads,
                "file_types": [
                    (InvestecUploadedFile.FileType.HOLDINGS, "Holdings"),
                    (InvestecUploadedFile.FileType.MONTHLY_SHARE_VALUES, "Monthly Share Values"),
                    (InvestecUploadedFile.FileType.TRANSACTION_HISTORY, "Transaction History"),
                ],
                "current_filter": file_type_filter,
            },
        )


class ConsoleUploadView(View):
    """Upload files via web console. Files are stored with PENDING status and must be processed separately."""
    
    def post(self, request, file_type: str):
        if file_type not in {
            InvestecUploadedFile.FileType.HOLDINGS,
            InvestecUploadedFile.FileType.MONTHLY_SHARE_VALUES,
            InvestecUploadedFile.FileType.TRANSACTION_HISTORY,
        }:
            raise Http404()

        upload_file = request.FILES.get("file")
        if upload_file is None:
            return redirect("investec-console")

        # Just store the file - processing happens separately
        InvestecUploadedFile.objects.create(
            file_type=file_type,
            original_name=getattr(upload_file, "name", ""),
            file=upload_file,
            status=InvestecUploadedFile.Status.PENDING,
        )

        return redirect("investec-console")


class ConsoleProcessView(View):
    """Process a single file via web console."""
    
    def post(self, request, upload_id: str):
        try:
            upload = InvestecUploadedFile.objects.get(id=upload_id)
        except InvestecUploadedFile.DoesNotExist:
            return JsonResponse({"success": False, "error": "Upload not found"}, status=404)
        
        if upload.status == InvestecUploadedFile.Status.PROCESSED:
            return JsonResponse({"success": True, "message": "Already processed"})
        
        try:
            from .services.importers import process_upload
            from django.utils import timezone
            
            result = process_upload(upload)
            upload.status = InvestecUploadedFile.Status.PROCESSED
            upload.error = ""
            upload.rows_read = result.rows_read
            upload.rows_inserted = result.rows_inserted
            upload.rows_skipped = result.rows_skipped
            upload.processed_at = timezone.now()
            upload.save()
            
            return JsonResponse({
                "success": True,
                "rows_read": result.rows_read,
                "rows_inserted": result.rows_inserted,
                "rows_skipped": result.rows_skipped,
            })
        except Exception as e:
            upload.status = InvestecUploadedFile.Status.FAILED
            upload.error = str(e)[:10000]
            upload.processed_at = timezone.now()
            upload.save()
            
            return JsonResponse({
                "success": False,
                "error": str(e),
            }, status=500)


