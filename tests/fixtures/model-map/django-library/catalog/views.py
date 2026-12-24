import json

from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.decorators.http import require_GET

from .models import Book, Genre


class BookListView(View):
    def get(self, request):
        books = Book.objects.order_by("title").values("id", "title")
        return JsonResponse(list(books), safe=False)

    def post(self, request):
        data = json.loads(request.body)
        book = Book.objects.create(
            title=data["title"], isbn=data["isbn"], genre_id=data["genre_id"]
        )
        return JsonResponse({"id": book.pk}, status=201)


class BookDetailView(View):
    def get(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        return JsonResponse({"id": book.pk, "title": book.title})

    def delete(self, request, pk):
        get_object_or_404(Book, pk=pk).delete()
        return HttpResponse(status=204)


@require_GET
def books_by_genre(request, slug):
    genre = get_object_or_404(Genre, slug=slug)
    return JsonResponse(list(genre.books.values("id", "title")), safe=False)
