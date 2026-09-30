from rest_framework import permissions



class IsJobParticipant(permissions.BasePermission):
    """
    Object-level check for a single Job: only the requesting customer or
    the assigned mechanic (if any) can view it. Unlike IsStaffReviewer
    (a blanket has_permission check), this needs has_object_permission
    since "who's allowed" depends on the specific job, not the user's role.
    """
    
    def has_object_permission(self, request, view, obj):
        # Staff can view any job (needed for admin assign/detail screens)
        if request.user.is_staff:
            return True
        if obj.customer_id == request.user.id:
            return True
        mechanic_profile = getattr(request.user, "mechanic_profile", None)
        return mechanic_profile is not None and obj.mechanic_id == mechanic_profile.id

