from rest_framework import permissions


class IsTicketOwnerOrSupport(permissions.BasePermission):
    """صاحب تیکت، پشتیبان یا ادمین می‌تونن تیکت رو ببینن"""
    
    def has_object_permission(self, request, view, obj):
        # پشتیبان و ادمین همه تیکت‌ها رو می‌بینن
        if request.user.role in ['support', 'admin']:
            return True
        
        # کاربر عادی فقط تیکت خودش رو می‌بینه
        return obj.user == request.user


class IsSupportOrAdmin(permissions.BasePermission):
    """فقط پشتیبان یا ادمین می‌تونن به تیکت پاسخ بدن"""
    
    def has_permission(self, request, view):
        # خواندن برای همه (البته object permission چک می‌کنه)
        if request.method in permissions.SAFE_METHODS:
            return True
        
        # ویرایش فقط برای پشتیبان و ادمین
        return request.user.role in ['support', 'admin']


class IsAdmin(permissions.BasePermission):
    """فقط ادمین"""
    
    def has_permission(self, request, view):
        return request.user.role == 'admin'