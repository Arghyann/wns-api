from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsDashboardViewer, IsStockOperator

from . import services
from .grid import ALL_LOCATIONS, STORAGE_CAPACITY, TRANSFER_POINT
from .models import OperationLog, Pallet, Shuttle
from .serializers import (LoadSerializer, OperationLogSerializer, PalletSerializer,
                          ShuttleSerializer, SnapshotSerializer, UnloadSerializer)


def _stored():
    return Pallet.objects.filter(status=Pallet.Status.STORED)


def _map_payload():
    by_loc = {p.location: p for p in _stored().select_related("loaded_by")}
    cells = []
    for loc in ALL_LOCATIONS:
        if loc == TRANSFER_POINT:
            cells.append({"location": loc, "type": "transfer", "occupied": False, "pallet": None})
            continue
        p = by_loc.get(loc)
        cells.append({"location": loc, "type": "storage", "occupied": p is not None,
                      "pallet": PalletSerializer(p).data if p else None})
    occ = len(by_loc)
    return {"columns": "ABCDE", "rows": 5, "transfer_point": TRANSFER_POINT,
            "capacity": STORAGE_CAPACITY, "occupied": occ, "free": STORAGE_CAPACITY - occ,
            "cells": cells}


class MapView(APIView):
    def get(self, request):
        return Response(_map_payload())


class LoadView(APIView):
    permission_classes = [IsStockOperator]

    def post(self, request):
        s = LoadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        pallet = services.load_pallet(request.user, s.validated_data)
        return Response({"pallet": PalletSerializer(pallet).data, "map": _map_payload()},
                        status=status.HTTP_201_CREATED)


class UnloadView(APIView):
    permission_classes = [IsStockOperator]

    def post(self, request):
        s = UnloadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        pallet = services.unload_pallet(request.user, s.validated_data["location"])
        return Response({"pallet": PalletSerializer(pallet).data, "map": _map_payload()})


class PalletListView(APIView):
    def get(self, request):
        st = request.query_params.get("status", "stored")
        if st not in ("stored", "removed", "all"):
            return Response({"detail": "status must be stored, removed or all."}, status=400)
        qs = Pallet.objects.select_related("loaded_by", "unloaded_by")
        if st != "all":
            qs = qs.filter(status=st)
        q = request.query_params.get("search", "").strip()
        if q:
            qs = qs.filter(Q(pallet_number__icontains=q) | Q(barcode__icontains=q)
                           | Q(item_name__icontains=q) | Q(location__iexact=q))
        return Response(PalletSerializer(qs[:500], many=True).data)


class PalletDetailView(APIView):
    def get(self, request, pk):
        p = get_object_or_404(Pallet.objects.select_related("loaded_by", "unloaded_by"), pk=pk)
        return Response(PalletSerializer(p).data)


class ShuttleView(APIView):
    def get(self, request):
        shuttle = Shuttle.objects.order_by("id").first()
        if shuttle is None:
            return Response({"detail": "No shuttle configured."}, status=404)
        return Response(ShuttleSerializer(shuttle).data)


class DashboardView(APIView):
    permission_classes = [IsDashboardViewer]

    def get(self, request):
        stored = _stored()
        occ = stored.count()
        return Response({
            "capacity": STORAGE_CAPACITY, "occupied": occ, "free": STORAGE_CAPACITY - occ,
            "utilization_percent": round(100 * occ / STORAGE_CAPACITY, 1),
            "total_units": sum(stored.values_list("quantity", flat=True)),
            "history": SnapshotSerializer(services.history(7), many=True).data,
            "recent_operations": OperationLogSerializer(OperationLog.objects.all()[:15], many=True).data,
        })
