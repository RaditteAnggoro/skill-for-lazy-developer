from django.urls import path, re_path

from . import views

urlpatterns = [
    path("books/", views.BookListView.as_view()),
    path("books/<int:pk>/", views.BookDetailView.as_view()),
    re_path(r"^genres/(?P<slug>[-\w]+)/books/$", views.books_by_genre),
]
