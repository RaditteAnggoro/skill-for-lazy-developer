from django.db import models

from library.base import TimeStampedModel


class Member(TimeStampedModel):
    full_name = models.CharField(max_length=200)
    email = models.EmailField(unique=True)


class MemberCard(models.Model):
    member = models.OneToOneField(
        Member, on_delete=models.CASCADE, related_name="card", db_column="holder_id"
    )
    number = models.CharField(max_length=20, unique=True)
    expires_on = models.DateField()


class Loan(TimeStampedModel):
    copy = models.ForeignKey("catalog.BookCopy", on_delete=models.PROTECT)
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="loans")
    due_on = models.DateField()
    returned_at = models.DateTimeField(null=True, blank=True)


class Fine(TimeStampedModel):
    # Fines are kept after old loans are purged, hence no database constraint.
    loan = models.ForeignKey(
        Loan, on_delete=models.DO_NOTHING, db_constraint=False, db_column="loan_ref"
    )
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    paid = models.BooleanField(default=False)

    class Meta:
        db_table = "fines"


class ReadingList(models.Model):
    owner = models.ForeignKey(Member, on_delete=models.CASCADE)
    title = models.CharField(max_length=100)
    books = models.ManyToManyField("catalog.Book", through="ReadingListEntry")


class ReadingListEntry(models.Model):
    reading_list = models.ForeignKey(ReadingList, on_delete=models.CASCADE)
    book = models.ForeignKey("catalog.Book", on_delete=models.CASCADE)
    position = models.PositiveIntegerField(default=0)
