from rest_framework import permissions


class HasPermission(permissions.BasePermission):
    """
    Permission Class پویا که بر اساس کد دسترسی چک می‌کنه
    
    استفاده:
    permission_classes = [IsAuthenticated, HasPermission]
    permission_required = 'can_create_ad'
    """
    
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        
        # اگه view دسترسی مشخصی نیاز داره
        permission_required = getattr(view, 'permission_required', None)
        
        if permission_required:
            return request.user.has_permission(permission_required)
        
        return True
    
    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False
        
        # برای عملیات خواندن
        if request.method in permissions.SAFE_METHODS:
            permission_required = getattr(view, 'permission_required_read', None)
        else:
            permission_required = getattr(view, 'permission_required_write', None)
        
        if permission_required:
            return request.user.has_permission(permission_required)
        
        return True


class IsAdmin(permissions.BasePermission):
    """فقط ادمین"""
    
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.role == 'admin' or 
            request.user.is_superuser or
            request.user.has_permission('admin_access')
        )


class IsAdminOrSupport(permissions.BasePermission):
    """فقط ادمین یا پشتیبان"""
    
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.role in ['admin', 'support'] or
            request.user.is_superuser or
            request.user.has_permission('support_access') or
            request.user.has_permission('admin_access')
        )


class IsProvider(permissions.BasePermission):
    """فقط پیمانکار"""
    
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.role == 'provider' or
            request.user.has_permission('provider_access')
        )