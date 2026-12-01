"""Idempotent demo data. Reads EVAL_* env vars; never deletes existing data."""
import os
import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Role, User
from warehouse.grid import STORAGE_CAPACITY
from warehouse.models import OccupancySnapshot, Pallet, Shuttle
from warehouse.services import record_today_snapshot

ACCOUNTS = [
    ("ADMIN", "demo_admin", Role.ADMIN),
    ("AUDITOR", "demo_auditor", Role.AUDITOR),
    ("TECHNICIAN", "demo_technician", Role.TECHNICIAN),
]
SAMPLE = [
    ("PAL-1001", "5901234123457", "Copper wire spool", 40, "B2"),
    ("PAL-1002", "4006381333931", "Steel brackets", 250, "C3"),
    ("PAL-1003", "9780201379624", "Packing tape", 600, "E5"),
    ("PAL-1004", "5012345678900", "Lithium cells", 120, "D1"),
]


class Command(BaseCommand):
    help = "Create/update demo users from EVAL_* env vars, shuttle, sample pallets and 7-day history."

    def handle(self, *args, **opts):
        for key, default_name, role in ACCOUNTS:
            username = os.environ.get(f"EVAL_{key}_USERNAME") or default_name
            password = os.environ.get(f"EVAL_{key}_PASSWORD")
            if not password:
                raise CommandError(f"EVAL_{key}_PASSWORD is not set.")
            user, created = User.objects.get_or_create(username=username, defaults={"role": role})
            user.role, user.is_active = role, True
            user.set_password(password)
            user.save()
            self.stdout.write(f"{'created' if created else 'updated'} {role} account '{username}'")

        Shuttle.objects.get_or_create(identifier="SHUTTLE-01",
                                      defaults={"status": Shuttle.Status.IDLE, "battery_percent": 87})

        # Sample stock only on a warehouse that has never held pallets (keeps real data safe).
        if not Pallet.objects.exists():
            tech = User.objects.filter(role=Role.TECHNICIAN).first()
            for num, bc, item, qty, loc in SAMPLE:
                Pallet.objects.create(pallet_number=num, barcode=bc, item_name=item, quantity=qty,
                                      location=loc, loaded_by=tech)

        # Synthetic history for the 6 days before today (deterministic); today is live.
        rng = random.Random(42)
        today = timezone.now().date()
        occ = 6
        for back in range(6, 0, -1):
            occ = max(0, min(STORAGE_CAPACITY, occ + rng.randint(-2, 3)))
            OccupancySnapshot.objects.get_or_create(
                date=today - timedelta(days=back),
                defaults={"occupied": occ, "free": STORAGE_CAPACITY - occ})
        record_today_snapshot()
        self.stdout.write("seed_demo complete")
