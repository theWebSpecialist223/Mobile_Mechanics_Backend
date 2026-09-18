from rest_framework import permissions

class IsStaffReviewer(permissions.BasePermission):
    """
    Only staff accounts (Django's built-in is_staff flag) can view the
    review queue or action a decision on an application. Regular users —
    customers or applicants themselves — must never hit these endpoints.
    """
    
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_staff)