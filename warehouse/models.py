from django.conf import settings
from django.db import models
from django.db.models import Q


class Pallet(models.Model):
    class Status(models.TextChoices):
        STORED = "stored", "Stored"
        REMOVED = "removed", "Removed"

    pallet_number = models.CharField(max_length=40)
    barcode = models.CharField(max_length=64)
    item_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    location = models.CharField(max_length=3, null=True, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.STORED)
    loaded_at = models.DateTimeField(auto_now_add=True)
    loaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                  related_name="+")
    unloaded_at = models.DateTimeField(null=True, blank=True)
    unloaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")
    # Location last held; kept after unload for history (location itself is cleared).
    last_location = models.CharField(max_length=3, null=True, blank=True)

    class Meta:
        ordering = ["-loaded_at"]
        constraints = [
            # DB-level guarantees, so concurrent requests cannot double-book.
            models.UniqueConstraint(fields=["location"], condition=Q(status="stored"),
                                    name="one_stored_pallet_per_location"),
            models.UniqueConstraint(fields=["pallet_number"], condition=Q(status="stored"),
                                    name="unique_stored_pallet_number"),
            models.UniqueConstraint(fields=["barcode"], condition=Q(status="stored"),
                                    name="unique_stored_barcode"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="pallet_quantity_positive"),
            models.CheckConstraint(
                condition=(Q(status="stored", location__isnull=False)
                           | Q(status="removed", location__isnull=True)),
                name="pallet_location_matches_status"),
        ]

    def __str__(self):
        return f"{self.pallet_number} @ {self.location or 'removed'}"


class Shuttle(models.Model):
    class Status(models.TextChoices):
        IDLE = "idle", "Idle"
        BUSY = "busy", "Busy"
        CHARGING = "charging", "Charging"
        OFFLINE = "offline", "Offline"

    identifier = models.CharField(max_length=40, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.IDLE)
    battery_percent = models.PositiveSmallIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(battery_percent__lte=100),
                                              name="battery_max_100")]


class OccupancySnapshot(models.Model):
    """One row per UTC day: occupied storage locations at the end of that day.
    Today's row is kept current by load/unload; earlier rows are final."""
    date = models.DateField(unique=True)
    occupied = models.PositiveSmallIntegerField()
    free = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["date"]


class OperationLog(models.Model):
    class Action(models.TextChoices):
        LOAD = "load", "Load"
        UNLOAD = "unload", "Unload"

    action = models.CharField(max_length=8, choices=Action.choices)
    pallet = models.ForeignKey(Pallet, null=True, on_delete=models.SET_NULL, related_name="logs")
    pallet_number = models.CharField(max_length=40)
    location = models.CharField(max_length=3)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                             related_name="+")
    username = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
