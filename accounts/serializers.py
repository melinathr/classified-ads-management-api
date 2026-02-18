from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.db.models import Avg, Count
from .models import Permission, Role


User = get_user_model()


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password2 = serializers.CharField(write_only=True, label='تکرار رمز عبور')

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'password', 'password2', 'phone_number', 'first_name', 'last_name']
        read_only_fields = ['id']

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({"password": "رمز عبور و تکرار آن مطابقت ندارند."})
        return attrs
    
    def validate_phone_number(self, value):
        """اگه شماره تماس وارد شده، چک کنیم که یونیک باشه"""
        if value and User.objects.filter(phone_number=value).exists():
            raise serializers.ValidationError("این شماره تماس قبلاً ثبت شده است")
        return value

    def create(self, validated_data):
        validated_data.pop('password2')
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            phone_number=validated_data.get('phone_number', ''),
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', ''),
            role='user'
        )
        return user


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'phone_number', 'role', 'first_name', 'last_name']
        read_only_fields = ['id', 'role']


class UserPublicSerializer(serializers.ModelSerializer):
    """سریالایزر عمومی - بدون اطلاعات حساس"""
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'role', 'role_display']
        read_only_fields = fields


class ContractorProfileSerializer(serializers.ModelSerializer):
    """پروفایل کامل پیمانکار با آمار"""
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    stats = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id', 
            'username', 
            'first_name', 
            'last_name', 
            'email',
            'phone_number',
            'role', 
            'role_display',
            'date_joined',
            'stats'
        ]
        read_only_fields = fields
    
    def get_stats(self, obj):
        """آمار پیمانکار"""
        from ads.models import Ad, Comment
        
        # تعداد کارهای انجام شده
        completed_jobs = Ad.objects.filter(contractor=obj, status='done').count()
        
        # کارهای در حال انجام
        ongoing_jobs = Ad.objects.filter(
            contractor=obj, 
            status__in=['assigned', 'pending_confirmation']
        ).count()
        
        # آمار نظرات
        comments_stats = Comment.objects.filter(contractor=obj).aggregate(
            average_rating=Avg('rating'),
            total_comments=Count('id')
        )
        
        return {
            'completed_jobs': completed_jobs,
            'ongoing_jobs': ongoing_jobs,
            'average_rating': round(comments_stats['average_rating'], 2) if comments_stats['average_rating'] else 0,
            'total_ratings': comments_stats['total_comments'],
        }


class CustomerProfileSerializer(serializers.ModelSerializer):
    """پروفایل کامل مشتری با آمار"""
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    stats = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id', 
            'username', 
            'first_name', 
            'last_name', 
            'email',
            'phone_number',
            'role', 
            'role_display',
            'date_joined',
            'stats'
        ]
        read_only_fields = fields
    
    def get_stats(self, obj):
        """آمار مشتری"""
        from ads.models import Ad
        
        # تعداد آگهی‌های ساخته شده
        total_ads = Ad.objects.filter(creator=obj).count()
        
        # آگهی‌های باز
        open_ads = Ad.objects.filter(creator=obj, status='open').count()
        
        # آگهی‌های در حال انجام
        ongoing_ads = Ad.objects.filter(
            creator=obj, 
            status__in=['assigned', 'pending_confirmation']
        ).count()
        
        # آگهی‌های انجام شده
        completed_ads = Ad.objects.filter(creator=obj, status='done').count()
        
        return {
            'total_ads': total_ads,
            'open_ads': open_ads,
            'ongoing_ads': ongoing_ads,
            'completed_ads': completed_ads,
        }


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """سریالایزر سفارشی برای لاگین با username/email/phone"""
    
    username_field = 'login'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['login'] = serializers.CharField(label='نام کاربری/ایمیل/شماره تماس')
        self.fields.pop('username', None)
    
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['email'] = user.email
        token['role'] = user.role
        return token


class ChangeRoleSerializer(serializers.Serializer):
    """سریالایزر برای تغییر نقش کاربر توسط ادمین"""
    user_id = serializers.IntegerField()
    new_role = serializers.ChoiceField(choices=['user', 'provider', 'support', 'admin'])
    
    def validate_user_id(self, value):
        try:
            User.objects.get(id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError('کاربر یافت نشد')
        return value
    
# Serializer جدید برای لیست پیمانکارها با امکان مرتب‌سازی
class ContractorListSerializer(serializers.ModelSerializer):
    """سریالایزر برای لیست پیمانکارها با آمار کامل"""
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    full_name = serializers.SerializerMethodField()
    average_rating = serializers.SerializerMethodField()
    total_ratings = serializers.SerializerMethodField()
    completed_jobs = serializers.SerializerMethodField()
    ongoing_jobs = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'full_name',
            'role',
            'role_display',
            'average_rating',
            'total_ratings',
            'completed_jobs',
            'ongoing_jobs',
        ]
        read_only_fields = fields
    
    def get_full_name(self, obj):
        if obj.first_name or obj.last_name:
            return f"{obj.first_name} {obj.last_name}".strip()
        return obj.username
    
    def get_average_rating(self, obj):
        """میانگین امتیاز - از annotate استفاده می‌کنیم برای بهینه‌سازی"""
        if hasattr(obj, 'avg_rating') and obj.avg_rating:
            return round(obj.avg_rating, 2)
        
        from ads.models import Comment
        from django.db.models import Avg
        result = Comment.objects.filter(contractor=obj).aggregate(avg=Avg('rating'))
        return round(result['avg'], 2) if result['avg'] else 0
    
    def get_total_ratings(self, obj):
        """تعداد نظرات - از annotate استفاده می‌کنیم"""
        if hasattr(obj, 'comment_count'):
            return obj.comment_count
        
        from ads.models import Comment
        return Comment.objects.filter(contractor=obj).count()
    
    def get_completed_jobs(self, obj):
        """تعداد کارهای انجام شده - از annotate استفاده می‌کنیم"""
        if hasattr(obj, 'completed_count'):
            return obj.completed_count
        
        from ads.models import Ad
        return Ad.objects.filter(contractor=obj, status='done').count()
    
    def get_ongoing_jobs(self, obj):
        """کارهای در حال انجام"""
        if hasattr(obj, 'ongoing_count'):
            return obj.ongoing_count
        
        from ads.models import Ad
        return Ad.objects.filter(
            contractor=obj,
            status__in=['assigned', 'pending_confirmation']
        ).count()
        

class PermissionSerializer(serializers.ModelSerializer):
    """سریالایزر برای دسترسی‌ها"""
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    
    class Meta:
        model = Permission
        fields = [
            'id',
            'code',
            'name',
            'description',
            'category',
            'category_display',
            'is_active',
            'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class RoleSerializer(serializers.ModelSerializer):
    """سریالایزر برای نقش‌ها"""
    permissions = PermissionSerializer(many=True, read_only=True)
    permission_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        write_only=True,
        queryset=Permission.objects.all(),
        source='permissions'
    )
    users_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Role
        fields = [
            'id',
            'name',
            'display_name',
            'description',
            'permissions',
            'permission_ids',
            'is_system_role',
            'is_active',
            'users_count',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'is_system_role', 'created_at', 'updated_at']
    
    def get_users_count(self, obj):
        return obj.users.count()
    
    def validate_name(self, value):
        """چک کنیم که نام نقش یونیک باشه"""
        if self.instance:  # update
            if Role.objects.exclude(id=self.instance.id).filter(name=value).exists():
                raise serializers.ValidationError('این نام قبلاً استفاده شده است')
        else:  # create
            if Role.objects.filter(name=value).exists():
                raise serializers.ValidationError('این نام قبلاً استفاده شده است')
        return value


class UserWithPermissionsSerializer(serializers.ModelSerializer):
    """سریالایزر کاربر با دسترسی‌ها و نقش‌ها"""
    custom_roles = RoleSerializer(many=True, read_only=True)
    custom_permissions = PermissionSerializer(many=True, read_only=True)
    all_permissions = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'phone_number',
            'role',
            'custom_roles',
            'custom_permissions',
            'all_permissions',
            'is_active',
            'date_joined'
        ]
        read_only_fields = ['id', 'date_joined']
    
    def get_all_permissions(self, obj):
        """همه دسترسی‌های کاربر"""
        return PermissionSerializer(obj.get_all_permissions(), many=True).data


class AssignRoleSerializer(serializers.Serializer):
    """سریالایزر برای تخصیص نقش به کاربر"""
    user_id = serializers.IntegerField()
    role_name = serializers.CharField()
    
    def validate_user_id(self, value):
        try:
            User.objects.get(id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError('کاربر یافت نشد')
        return value
    
    def validate_role_name(self, value):
        try:
            Role.objects.get(name=value, is_active=True)
        except Role.DoesNotExist:
            raise serializers.ValidationError('نقش یافت نشد')
        return value


class AssignPermissionSerializer(serializers.Serializer):
    """سریالایزر برای تخصیص دسترسی به کاربر"""
    user_id = serializers.IntegerField()
    permission_code = serializers.CharField()
    
    def validate_user_id(self, value):
        try:
            User.objects.get(id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError('کاربر یافت نشد')
        return value
    
    def validate_permission_code(self, value):
        try:
            Permission.objects.get(code=value, is_active=True)
        except Permission.DoesNotExist:
            raise serializers.ValidationError('دسترسی یافت نشد')
        return value