from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    RegisterView, 
    CustomLoginView,
    UserProfileView, 
    UserListView,
    ChangeUserRoleView,
    ProviderListView,
    TopContractorsView,
    ContractorStatsComparisonView,
    ContractorProfileView,
    CustomerProfileView,
    # دسترسی‌ها و نقش‌ها
    PermissionListCreateView,
    PermissionDetailView,
    RoleListCreateView,
    RoleDetailView,
    RolePermissionsView,
    UserPermissionsView,
    AssignRoleToUserView,
    RemoveRoleFromUserView,
    AssignPermissionToUserView,
    RemovePermissionFromUserView,
    CheckUserPermissionView,
)

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', CustomLoginView.as_view(), name='login'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('profile/', UserProfileView.as_view(), name='profile'),
    path('users/', UserListView.as_view(), name='user-list'),
    
    # پیمانکارها
    path('providers/', ProviderListView.as_view(), name='provider-list'),
    path('providers/top/', TopContractorsView.as_view(), name='top-contractors'),
    path('providers/compare/', ContractorStatsComparisonView.as_view(), name='compare-contractors'),
    
    path('change-role/', ChangeUserRoleView.as_view(), name='change-role'),
    
    # پروفایل‌های عمومی
    path('contractors/<int:contractor_id>/profile/', ContractorProfileView.as_view(), name='contractor-profile'),
    path('customers/<int:customer_id>/profile/', CustomerProfileView.as_view(), name='customer-profile'),
    
    # ==================== سیستم دسترسی پویا ====================
    
    # مدیریت دسترسی‌ها
    path('permissions/', PermissionListCreateView.as_view(), name='permission-list-create'),
    path('permissions/<int:pk>/', PermissionDetailView.as_view(), name='permission-detail'),
    
    # مدیریت نقش‌ها
    path('roles/', RoleListCreateView.as_view(), name='role-list-create'),
    path('roles/<int:pk>/', RoleDetailView.as_view(), name='role-detail'),
    path('roles/<int:pk>/permissions/', RolePermissionsView.as_view(), name='role-permissions'),
    
    # مدیریت دسترسی‌های کاربران
    path('my-permissions/', UserPermissionsView.as_view(), name='my-permissions'),
    path('users/<int:user_id>/permissions/', UserPermissionsView.as_view(), name='user-permissions'),
    path('users/assign-role/', AssignRoleToUserView.as_view(), name='assign-role'),
    path('users/remove-role/', RemoveRoleFromUserView.as_view(), name='remove-role'),
    path('users/assign-permission/', AssignPermissionToUserView.as_view(), name='assign-permission'),
    path('users/remove-permission/', RemovePermissionFromUserView.as_view(), name='remove-permission'),
    path('users/check-permission/', CheckUserPermissionView.as_view(), name='check-permission'),
]