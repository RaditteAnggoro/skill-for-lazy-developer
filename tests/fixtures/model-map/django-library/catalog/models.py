from django.db import models

from library.base import TimeStampedModel


class Author(TimeStampedModel):
    name = models.CharField(max_length=200)

    class Meta:
        db_table = "authors"


class Genre(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    shelf_code = models.CharField(max_length=8)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children"
    )


class Book(TimeStampedModel):
    title = models.CharField(max_length=300)
    isbn = models.CharField(max_length=13, unique=True, db_column="isbn13")
    genre = models.ForeignKey(Genre, on_delete=models.PROTECT, related_name="books")
    authors = models.ManyToManyField(Author, related_name="books")


class BookCopy(TimeStampedModel):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="copies")
    barcode = models.CharField(max_length=32, unique=True, db_column="barcode_no")
    shelf_code = models.CharField(max_length=8)
    withdrawn = models.BooleanField(default=False)

    class Meta:
        db_table = "book_copies"
