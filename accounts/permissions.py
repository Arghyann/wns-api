from rest_framework.permissions import BasePermission

from .models import Role


def role_permission(*roles):
    class _P(BasePermission):
        message = "Your role does not permit this action."

        def has_permission(self, request, view):
            u = request.user
            return bool(u and u.is_authenticated and u.is_active and u.role in roles)

    _P.__name__ = "Is" + "Or".join(r.title() for r in roles)
    return _P


IsAdmin = role_permission(Role.ADMIN)
IsStockOperator = role_permission(Role.ADMIN, Role.TECHNICIAN)
IsDashboardViewer = role_permission(Role.ADMIN, Role.AUDITOR)
