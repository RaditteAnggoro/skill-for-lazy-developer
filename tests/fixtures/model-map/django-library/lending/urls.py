from django.urls import path, re_path

from . import views

urlpatterns = [
    path("loans/", views.LoanView.as_view()),
    path("loans/<int:pk>/return/", views.return_loan),
    path("members/<int:member_id>/loans/", views.member_loans),
    re_path(r"^reports/shelves/$", views.shelf_report),
]
