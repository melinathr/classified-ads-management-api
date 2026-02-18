from rest_framework import status, generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.generics import CreateAPIView
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.db.models import Avg, Count, Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter, SearchFilter
from .models import Permission, Role
from .serializers import (
    UserRegistrationSerializer, 
    UserSerializer, 
    CustomTokenObtainPairSerializer,
    ChangeRoleSerializer,
    ContractorProfileSerializer,
    CustomerProfileSerializer,
    UserPublicSerializer,
    ContractorListSerializer,  
    PermissionSerializer,
    RoleSerializer,
    UserWithPermissionsSerializer,
    AssignRoleSerializer,
    AssignPermissionSerializer,
)
from .permissions import IsAdminOrSupport, IsAdmin
from .filters import ContractorFilter

User = get_user_model()


class RegisterView(CreateAPIView):
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        refresh = RefreshToken.for_user(user)
        return Response({
            'message': 'ثبت‌نام با موفقیت انجام شد',
            'user': UserSerializer(user).data,
            'refresh': str(refresh),
            'access': str(refresh.access_token),
        }, status=status.HTTP_201_CREATED)


class CustomLoginView(TokenObtainPairView):
    """لاگین با username/email/phone_number"""
    serializer_class = CustomTokenObtainPairSerializer


class UserProfileView(APIView):
    """پروفایل کاربر جاری"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)

    def put(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ContractorProfileView(APIView):
    """پروفایل عمومی پیمانکار با آمار و نظرات"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, contractor_id):
        contractor = get_object_or_404(User, id=contractor_id, role='provider')
        
        # اطلاعات پایه و آمار
        profile_serializer = ContractorProfileSerializer(contractor)
        
        # آگهی‌های انجام شده
        from ads.models import Ad, Comment
        from ads.serializers import AdSerializer, CommentSerializer
        
        completed_ads = Ad.objects.filter(
            contractor=contractor, 
            status='done'
        ).order_by('-work_confirmed_at')[:10]  # 10 تای اخیر
        
        # نظرات به ترتیب زمان
        comments = Comment.objects.filter(
            contractor=contractor
        ).order_by('-created_at')
        
        return Response({
            'profile': profile_serializer.data,
            'completed_ads': AdSerializer(completed_ads, many=True).data,
            'ratings': CommentSerializer(comments, many=True).data,
        })


class CustomerProfileView(APIView):
    """پروفایل عمومی مشتری با آگهی‌های ساخته شده"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, customer_id):
        customer = get_object_or_404(User, id=customer_id)
        
        # اطلاعات پایه و آمار
        profile_serializer = CustomerProfileSerializer(customer)
        
        # آگهی‌های ساخته شده (به جز لغو شده‌ها، مگر اینکه خودش باشه)
        from ads.models import Ad
        from ads.serializers import AdSerializer
        from django.db.models import Q
        
        if request.user == customer or request.user.role in ['admin', 'support']:
            # خودش یا ادمین/پشتیبان همه آگهی‌ها رو می‌بینن
            ads = Ad.objects.filter(creator=customer).order_by('-created_at')
        else:
            # بقیه فقط آگهی‌های غیر لغو شده رو می‌بینن
            ads = Ad.objects.filter(
                creator=customer
            ).exclude(status='cancelled').order_by('-created_at')
        
        return Response({
            'profile': profile_serializer.data,
            'ads': AdSerializer(ads, many=True).data,
        })


class UserListView(generics.ListAPIView):
    """لیست کاربران - فقط ادمین و پشتیبان"""
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated, IsAdminOrSupport]


class ChangeUserRoleView(APIView):
    """تغییر نقش کاربر - فقط ادمین و پشتیبان"""
    permission_classes = [IsAuthenticated, IsAdminOrSupport]
    
    def post(self, request):
        serializer = ChangeRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user_id = serializer.validated_data['user_id']
        new_role = serializer.validated_data['new_role']
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'کاربر یافت نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # پشتیبان نمی‌تونه کسی رو ادمین کنه
        if request.user.role == 'support' and new_role == 'admin':
            return Response(
                {'error': 'فقط مدیر سامانه می‌تواند نقش ادمین تخصیص دهد'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        old_role = user.role
        user.role = new_role
        user.save()
        
        return Response({
            'message': f'نقش کاربر از {old_role} به {new_role} تغییر کرد',
            'user': UserSerializer(user).data
        })




class ProviderListView(generics.ListAPIView):
    """
    لیست پیمانکارها با فیلتر و مرتب‌سازی پیشرفته
    
    فیلترها:
    - min_rating: حداقل میانگین امتیاز (1-5)
    - min_comments: حداقل تعداد نظرات
    - min_completed_jobs: حداقل تعداد کارهای انجام شده
    - search: جستجو در نام و نام کاربری
    
    مرتب‌سازی (با ordering):
    - average_rating: بر اساس میانگین امتیاز
    - total_ratings: بر اساس تعداد نظرات
    - completed_jobs: بر اساس تعداد کارهای انجام شده
    - -average_rating: نزولی (بالاترین امتیاز اول)
    - -total_ratings: نزولی (بیشترین نظر اول)
    
    مثال:
    GET /api/accounts/providers/?min_rating=4&min_comments=5&ordering=-average_rating,-total_ratings
    """
    serializer_class = ContractorListSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_class = ContractorFilter
    ordering_fields = ['average_rating', 'total_ratings', 'completed_jobs', 'date_joined']
    ordering = ['-average_rating', '-total_ratings']  # مرتب‌سازی پیش‌فرض
    search_fields = ['username', 'first_name', 'last_name']
    
    def get_queryset(self):
        from ads.models import Comment, Ad
        
        # با annotate آمارها رو یکجا محاسبه می‌کنیم (بهینه‌سازی query)
        queryset = User.objects.filter(role='provider').annotate(
            avg_rating=Avg('received_comments__rating'),
            comment_count=Count('received_comments', distinct=True),
            completed_count=Count(
                'assigned_ads',
                filter=Q(assigned_ads__status='done'),
                distinct=True
            ),
            ongoing_count=Count(
                'assigned_ads',
                filter=Q(assigned_ads__status__in=['assigned', 'pending_confirmation']),
                distinct=True
            )
        )
        
        return queryset


class TopContractorsView(generics.ListAPIView):
    """
    لیست برترین پیمانکارها
    - بالاترین امتیاز
    - بیشترین تعداد نظرات
    - محدود به 10 نفر
    """
    serializer_class = ContractorListSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        from ads.models import Comment, Ad
        from django.db.models import Avg, Count, Q
        
        return User.objects.filter(
            role='provider'
        ).annotate(
            avg_rating=Avg('received_comments__rating'),
            comment_count=Count('received_comments', distinct=True),
            completed_count=Count(
                'assigned_ads',
                filter=Q(assigned_ads__status='done'),
                distinct=True
            )
        ).filter(
            comment_count__gte=1  # حداقل یک نظر داشته باشن
        ).order_by(
            '-avg_rating',
            '-comment_count',
            '-completed_count'
        )[:10]


class ContractorStatsComparisonView(APIView):
    """مقایسه آمار چند پیمانکار"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        contractor_ids = request.data.get('contractor_ids', [])
        
        if not contractor_ids or len(contractor_ids) > 5:
            return Response(
                {'error': 'لطفاً بین 1 تا 5 پیمانکار انتخاب کنید'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        from ads.models import Comment, Ad
        
        contractors = User.objects.filter(
            id__in=contractor_ids,
            role='provider'
        ).annotate(
            avg_rating=Avg('received_comments__rating'),
            comment_count=Count('received_comments', distinct=True),
            completed_count=Count(
                'assigned_ads',
                filter=Q(assigned_ads__status='done'),
                distinct=True
            )
        )
        
        return Response(ContractorListSerializer(contractors, many=True).data)
    
class PermissionListCreateView(generics.ListCreateAPIView):
    """لیست و ساخت دسترسی‌ها - فقط ادمین"""
    queryset = Permission.objects.all()
    serializer_class = PermissionSerializer
    permission_classes = [IsAuthenticated, IsAdmin]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ['category', 'is_active']
    search_fields = ['code', 'name', 'description']
    ordering_fields = ['category', 'name', 'created_at']
    ordering = ['category', 'name']


class PermissionDetailView(generics.RetrieveUpdateDestroyAPIView):
    """جزئیات، ویرایش و حذف دسترسی - فقط ادمین"""
    queryset = Permission.objects.all()
    serializer_class = PermissionSerializer
    permission_classes = [IsAuthenticated, IsAdmin]


# ==================== مدیریت نقش‌ها ====================

class RoleListCreateView(generics.ListCreateAPIView):
    """لیست و ساخت نقش‌ها - فقط ادمین"""
    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [IsAuthenticated, IsAdmin]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_fields = ['is_active', 'is_system_role']
    search_fields = ['name', 'display_name', 'description']


class RoleDetailView(generics.RetrieveUpdateDestroyAPIView):
    """جزئیات، ویرایش و حذف نقش - فقط ادمین"""
    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [IsAuthenticated, IsAdmin]
    
    def destroy(self, request, *args, **kwargs):
        """نقش‌های سیستمی قابل حذف نیستن"""
        role = self.get_object()
        
        if role.is_system_role:
            return Response(
                {'error': 'نقش‌های سیستمی قابل حذف نیستند'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        return super().destroy(request, *args, **kwargs)


class RolePermissionsView(APIView):
    """مدیریت دسترسی‌های یک نقش - فقط ادمین"""
    permission_classes = [IsAuthenticated, IsAdmin]
    
    def get(self, request, pk):
        """دریافت دسترسی‌های یک نقش"""
        role = get_object_or_404(Role, pk=pk)
        serializer = RoleSerializer(role)
        return Response(serializer.data)
    
    def post(self, request, pk):
        """اضافه کردن دسترسی به نقش"""
        role = get_object_or_404(Role, pk=pk)
        
        permission_ids = request.data.get('permission_ids', [])
        
        if not permission_ids:
            return Response(
                {'error': 'لیست دسترسی‌ها خالی است'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        permissions = Permission.objects.filter(id__in=permission_ids, is_active=True)
        role.permissions.add(*permissions)
        
        return Response({
            'message': f'{permissions.count()} دسترسی به نقش اضافه شد',
            'role': RoleSerializer(role).data
        })
    
    def delete(self, request, pk):
        """حذف دسترسی از نقش"""
        role = get_object_or_404(Role, pk=pk)
        
        permission_ids = request.data.get('permission_ids', [])
        
        if not permission_ids:
            return Response(
                {'error': 'لیست دسترسی‌ها خالی است'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        permissions = Permission.objects.filter(id__in=permission_ids)
        role.permissions.remove(*permissions)
        
        return Response({
            'message': f'{permissions.count()} دسترسی از نقش حذف شد',
            'role': RoleSerializer(role).data
        })


# ==================== مدیریت دسترسی‌های کاربران ====================

class UserPermissionsView(APIView):
    """مشاهده همه دسترسی‌های یک کاربر"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, user_id=None):
        """
        اگه user_id نباشه، دسترسی‌های خود کاربر رو نشون می‌ده
        اگه user_id باشه، فقط ادمین می‌تونه ببینه
        """
        if user_id:
            # فقط ادمین می‌تونه دسترسی‌های کاربران دیگه رو ببینه
            if not (request.user.is_superuser or request.user.role == 'admin'):
                return Response(
                    {'error': 'شما اجازه مشاهده دسترسی‌های کاربران دیگر را ندارید'},
                    status=status.HTTP_403_FORBIDDEN
                )
            user = get_object_or_404(User, id=user_id)
        else:
            user = request.user
        
        serializer = UserWithPermissionsSerializer(user)
        return Response(serializer.data)


class AssignRoleToUserView(APIView):
    """تخصیص نقش به کاربر - فقط ادمین"""
    permission_classes = [IsAuthenticated, IsAdmin]
    
    def post(self, request):
        serializer = AssignRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = User.objects.get(id=serializer.validated_data['user_id'])
        role_name = serializer.validated_data['role_name']
        
        success = user.add_role(role_name)
        
        if success:
            return Response({
                'message': f'نقش "{role_name}" به کاربر "{user.username}" اختصاص یافت',
                'user': UserWithPermissionsSerializer(user).data
            })
        else:
            return Response(
                {'error': 'خطا در تخصیص نقش'},
                status=status.HTTP_400_BAD_REQUEST
            )


class RemoveRoleFromUserView(APIView):
    """حذف نقش از کاربر - فقط ادمین"""
    permission_classes = [IsAuthenticated, IsAdmin]
    
    def post(self, request):
        serializer = AssignRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = User.objects.get(id=serializer.validated_data['user_id'])
        role_name = serializer.validated_data['role_name']
        
        success = user.remove_role(role_name)
        
        if success:
            return Response({
                'message': f'نقش "{role_name}" از کاربر "{user.username}" حذف شد',
                'user': UserWithPermissionsSerializer(user).data
            })
        else:
            return Response(
                {'error': 'خطا در حذف نقش'},
                status=status.HTTP_400_BAD_REQUEST
            )


class AssignPermissionToUserView(APIView):
    """تخصیص دسترسی مستقیم به کاربر - فقط ادمین"""
    permission_classes = [IsAuthenticated, IsAdmin]
    
    def post(self, request):
        serializer = AssignPermissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = User.objects.get(id=serializer.validated_data['user_id'])
        permission_code = serializer.validated_data['permission_code']
        
        success = user.add_permission(permission_code)
        
        if success:
            return Response({
                'message': f'دسترسی "{permission_code}" به کاربر "{user.username}" اختصاص یافت',
                'user': UserWithPermissionsSerializer(user).data
            })
        else:
            return Response(
                {'error': 'خطا در تخصیص دسترسی'},
                status=status.HTTP_400_BAD_REQUEST
            )


class RemovePermissionFromUserView(APIView):
    """حذف دسترسی مستقیم از کاربر - فقط ادمین"""
    permission_classes = [IsAuthenticated, IsAdmin]
    
    def post(self, request):
        serializer = AssignPermissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = User.objects.get(id=serializer.validated_data['user_id'])
        permission_code = serializer.validated_data['permission_code']
        
        success = user.remove_permission(permission_code)
        
        if success:
            return Response({
                'message': f'دسترسی "{permission_code}" از کاربر "{user.username}" حذف شد',
                'user': UserWithPermissionsSerializer(user).data
            })
        else:
            return Response(
                {'error': 'خطا در حذف دسترسی'},
                status=status.HTTP_400_BAD_REQUEST
            )


class CheckUserPermissionView(APIView):
    """چک کردن اینکه آیا کاربر یک دسترسی خاص رو داره یا نه"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        permission_code = request.data.get('permission_code')
        user_id = request.data.get('user_id')
        
        if not permission_code:
            return Response(
                {'error': 'کد دسترسی الزامی است'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # اگه user_id نباشه، کاربر جاری رو چک می‌کنه
        if user_id:
            if not (request.user.is_superuser or request.user.role == 'admin'):
                return Response(
                    {'error': 'شما اجازه چک کردن دسترسی‌های کاربران دیگر را ندارید'},
                    status=status.HTTP_403_FORBIDDEN
                )
            user = get_object_or_404(User, id=user_id)
        else:
            user = request.user
        
        has_permission = user.has_permission(permission_code)
        
        return Response({
            'user_id': user.id,
            'username': user.username,
            'permission_code': permission_code,
            'has_permission': has_permission
        })