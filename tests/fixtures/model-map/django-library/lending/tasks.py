from decimal import Decimal

from celery import shared_task
from django.core.mail import send_mail
from django.utils import timezone

from .models import Fine, Loan


@shared_task
def assess_overdue_fines():
    today = timezone.localdate()
    for loan in Loan.objects.filter(returned_at__isnull=True, due_on__lt=today):
        amount = Decimal("0.25") * (today - loan.due_on).days
        Fine.objects.update_or_create(loan=loan, paid=False, defaults={"amount": amount})


@shared_task
def send_due_reminder(loan_id):
    loan = Loan.objects.select_related("member").get(pk=loan_id)
    if loan.returned_at is None:
        send_mail("Book due soon", f"Due on {loan.due_on}", None, [loan.member.email])
