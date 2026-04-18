from django.urls import path

from . import views

urlpatterns = [
    path("upload", views.upload_document, name="doc_upload"),
    path("<uuid:doc_id>", views.get_document, name="doc_detail"),
    path("<uuid:doc_id>/extract", views.extract_document_view, name="doc_extract"),
    path("<uuid:doc_id>/fields/<uuid:field_id>/review", views.review_field, name="doc_field_review"),
]
