from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from .grid import STORAGE_CAPACITY
from .models import OccupancySnapshot, OperationLog, Pallet


class Conflict(APIException):
    status_code = 409
    default_detail = "Conflict."
    default_code = "conflict"


def _today():
    return timezone.now().date()


def record_today_snapshot():
    occupied = Pallet.objects.filter(status=Pallet.Status.STORED).count()
    OccupancySnapshot.objects.update_or_create(
        date=_today(), defaults={"occupied": occupied, "free": STORAGE_CAPACITY - occupied})


@transaction.atomic
def load_pallet(user, data):
    """Palletize at A1, then shuttle to `location`. Raises 400/409 on invalid state."""
    loc = data["location"]
    stored = Pallet.objects.select_for_update().filter(status=Pallet.Status.STORED)
    if stored.filter(location=loc).exists():
        raise Conflict({"detail": f"Location {loc} is already occupied.", "field": "location"})
    errs = {}
    if stored.filter(pallet_number__iexact=data["pallet_number"]).exists():
        errs["pallet_number"] = ["A stored pallet already has this number."]
    if stored.filter(barcode=data["barcode"]).exists():
        errs["barcode"] = ["A stored pallet already has this barcode."]
    if errs:
        raise Conflict({"detail": "Pallet already in warehouse.", "errors": errs})
    try:
        with transaction.atomic():  # savepoint: DB constraints are the final guard vs races
            pallet = Pallet.objects.create(loaded_by=user, **data)
    except IntegrityError:
        raise Conflict({"detail": "Another operation changed this location or pallet. Refresh and retry."})
    OperationLog.objects.create(action="load", pallet=pallet, pallet_number=pallet.pallet_number,
                                location=loc, user=user, username=user.username)
    record_today_snapshot()
    return pallet


@transaction.atomic
def unload_pallet(user, location):
    pallet = (Pallet.objects.select_for_update()
              .filter(status=Pallet.Status.STORED, location=location).first())
    if pallet is None:
        raise Conflict({"detail": f"Location {location} is empty; nothing to unload."})
    pallet.last_location = pallet.location
    pallet.location = None
    pallet.status = Pallet.Status.REMOVED
    pallet.unloaded_at = timezone.now()
    pallet.unloaded_by = user
    pallet.save()
    OperationLog.objects.create(action="unload", pallet=pallet, pallet_number=pallet.pallet_number,
                                location=pallet.last_location, user=user, username=user.username)
    record_today_snapshot()
    return pallet


def history(days=7):
    """Last `days` daily points ending today. Missing past days are not invented."""
    record_today_snapshot()
    start = _today() - timedelta(days=days - 1)
    return list(OccupancySnapshot.objects.filter(date__gte=start))
