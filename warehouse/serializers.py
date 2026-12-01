from rest_framework import serializers

from .grid import TRANSFER_POINT, normalize_location, STORAGE_LOCATIONS
from .models import OccupancySnapshot, OperationLog, Pallet, Shuttle


class PalletSerializer(serializers.ModelSerializer):
    loaded_by = serializers.CharField(source="loaded_by.username", default=None, read_only=True)
    unloaded_by = serializers.CharField(source="unloaded_by.username", default=None, read_only=True)

    class Meta:
        model = Pallet
        fields = ["id", "pallet_number", "barcode", "item_name", "quantity", "location",
                  "last_location", "status", "loaded_at", "loaded_by", "unloaded_at", "unloaded_by"]


class LoadSerializer(serializers.Serializer):
    pallet_number = serializers.CharField(max_length=40)
    barcode = serializers.CharField(max_length=64)
    item_name = serializers.CharField(max_length=120)
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    location = serializers.CharField(max_length=10)

    def validate_pallet_number(self, v):
        return v.strip()

    def validate_barcode(self, v):
        v = v.strip()
        if any(ch.isspace() for ch in v):
            raise serializers.ValidationError("Barcode must not contain whitespace.")
        return v

    def validate_item_name(self, v):
        return v.strip()

    def validate_location(self, v):
        loc = normalize_location(v)
        if loc is None:
            raise serializers.ValidationError("Location must be a grid cell from A1 to E5.")
        if loc == TRANSFER_POINT:
            raise serializers.ValidationError("A1 is the transfer point; choose a storage location.")
        return loc


class UnloadSerializer(serializers.Serializer):
    location = serializers.CharField(max_length=10)

    def validate_location(self, v):
        loc = normalize_location(v)
        if loc is None:
            raise serializers.ValidationError("Location must be a grid cell from A1 to E5.")
        if loc == TRANSFER_POINT:
            raise serializers.ValidationError("A1 is the transfer point and holds no stock.")
        return loc


class ShuttleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shuttle
        fields = ["identifier", "status", "battery_percent", "updated_at"]


class SnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = OccupancySnapshot
        fields = ["date", "occupied", "free"]


class OperationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = OperationLog
        fields = ["id", "action", "pallet_number", "location", "username", "created_at"]
