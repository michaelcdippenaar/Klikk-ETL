from django.urls import path

from .views_web import ConsoleIndexView, ConsoleUploadView, ConsoleProcessView

urlpatterns = [
    path("console/", ConsoleIndexView.as_view(), name="investec-console"),
    path("console/upload/<str:file_type>/", ConsoleUploadView.as_view(), name="investec-console-upload"),
    path("console/process/<uuid:upload_id>/", ConsoleProcessView.as_view(), name="investec-console-process"),
]


