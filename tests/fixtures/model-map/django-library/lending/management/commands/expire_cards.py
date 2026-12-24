from django.core.management.base import BaseCommand
from django.utils import timezone

from lending.models import MemberCard


class Command(BaseCommand):
    help = "List library cards that have expired."

    def handle(self, *args, **options):
        for card in MemberCard.objects.filter(expires_on__lt=timezone.localdate()):
            self.stdout.write(card.number)
