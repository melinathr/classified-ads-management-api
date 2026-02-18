from rest_framework import permissions


class IsAdOwner(permissions.BasePermission):
    """فقط صاحب آگهی می‌تونه ویرایش/حذف کنه"""
    
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.creator == request.user or request.user.role == 'admin'


class IsProvider(permissions.BasePermission):
    """فقط پیمانکار"""
    
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'provider'


class CanAddComment(permissions.BasePermission):
    """چک می‌کنه که کاربر بتونه نظر بده"""
    
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.is_authenticated