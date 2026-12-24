import json
from datetime import timedelta

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views import View
from django.views.decorators.http import require_GET, require_POST
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Loan, Member
from .reports import copies_per_genre
from .tasks import send_due_reminder


class LoanView(View):
    def get(self, request):
        open_loans = Loan.objects.filter(returned_at__isnull=True)
        return JsonResponse(list(open_loans.values("id", "due_on")), safe=False)

    def post(self, request):
        data = json.loads(request.body)
        loan = Loan.objects.create(
            copy_id=data["copy_id"],
            member_id=data["member_id"],
            due_on=timezone.localdate() + timedelta(days=21),
        )
        send_due_reminder.apply_async(args=[loan.pk], countdown=19 * 86400)
        return JsonResponse({"id": loan.pk}, status=201)


@require_POST
def return_loan(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    loan.returned_at = timezone.now()
    loan.save(update_fields=["returned_at", "updated_at"])
    return JsonResponse({"returned": True})


@api_view(["GET"])
def member_loans(request, member_id):
    member = get_object_or_404(Member, pk=member_id)
    return Response(list(member.loans.values("id", "due_on", "returned_at")))


@require_GET
def shelf_report(request):
    return JsonResponse(copies_per_genre(), safe=False)
