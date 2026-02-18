from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """مدیر سفارشی برای User"""
    
    def create_user(self, username, email, password=None, **extra_fields):
        if not email:
            raise ValueError('ایمیل الزامی است')
        
        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'admin')
        
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        
        return self.create_user(username, email, password, **extra_fields)


class Permission(models.Model):
    """مدل برای تعریف دسترسی‌ها"""
    
    PERMISSION_CATEGORIES = (
        ('ad', 'آگهی'),
        ('proposal', 'درخواست کار'),
        ('comment', 'نظرات'),
        ('ticket', 'تیکت'),
        ('user', 'کاربران'),
    )
    
    code = models.CharField(
        max_length=100, 
        unique=True,
        help_text='کد یکتا برای دسترسی (مثل: can_create_ad)'
    )
    name = models.CharField(max_length=200, help_text='نام فارسی دسترسی')
    description = models.TextField(blank=True, help_text='توضیحات')
    category = models.CharField(
        max_length=50, 
        choices=PERMISSION_CATEGORIES,
        help_text='دسته‌بندی'
    )
    is_active = models.BooleanField(default=True, help_text='فعال/غیرفعال')
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['category', 'name']
        verbose_name = 'دسترسی'
        verbose_name_plural = 'دسترسی‌ها'
    
    def __str__(self):
        return f"{self.name} ({self.code})"


class Role(models.Model):
    """مدل برای تعریف نقش‌ها"""
    
    name = models.CharField(max_length=100, unique=True, help_text='نام نقش')
    display_name = models.CharField(max_length=200, help_text='نام نمایشی')
    description = models.TextField(blank=True, help_text='توضیحات')
    permissions = models.ManyToManyField(
        Permission,
        related_name='roles',
        blank=True,
        help_text='دسترسی‌های این نقش'
    )
    is_system_role = models.BooleanField(
        default=False,
        help_text='نقش سیستمی (قابل حذف نیست)'
    )
    is_active = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['name']
        verbose_name = 'نقش'
        verbose_name_plural = 'نقش‌ها'
    
    def __str__(self):
        return self.display_name


class User(AbstractUser):
    ROLE_CHOICES = (
        ('user', 'کاربر عادی'),
        ('provider', 'ارائه دهنده خدمات'),
        ('support', 'پشتیبان'),
        ('admin', 'مدیر سامانه'),
    )

    role = models.CharField(
        max_length=20, 
        choices=ROLE_CHOICES, 
        default='user',
        help_text='نقش پایه (برای سازگاری با کد قبلی)'
    )
    phone_number = models.CharField(max_length=15, blank=True, unique=True, null=True)
    email = models.EmailField(unique=True)
    
    # ارتباط با سیستم نقش‌های پویا
    custom_roles = models.ManyToManyField(
        Role,
        related_name='users',
        blank=True,
        help_text='نقش‌های سفارشی'
    )
    
    # دسترسی‌های اختصاصی برای این کاربر (بدون نیاز به نقش)
    custom_permissions = models.ManyToManyField(
        Permission,
        related_name='users',
        blank=True,
        help_text='دسترسی‌های اختصاصی این کاربر'
    )
    
    objects = UserManager()
    
    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['email']

    def __str__(self):
        return self.username
    
    def has_permission(self, permission_code):
        """چک می‌کنه که آیا کاربر این دسترسی رو داره یا نه"""
        # ادمین همه دسترسی‌ها رو داره
        if self.is_superuser or self.role == 'admin':
            return True
        
        # چک کردن دسترسی‌های اختصاصی
        if self.custom_permissions.filter(code=permission_code, is_active=True).exists():
            return True
        
        # چک کردن دسترسی‌های نقش‌ها
        for custom_role in self.custom_roles.filter(is_active=True):
            if custom_role.permissions.filter(code=permission_code, is_active=True).exists():
                return True
        
        return False
    
    def get_all_permissions(self):
        """لیست همه دسترسی‌های کاربر"""
        if self.is_superuser or self.role == 'admin':
            return Permission.objects.filter(is_active=True)
        
        # دسترسی‌های اختصاصی
        permissions = set(self.custom_permissions.filter(is_active=True))
        
        # دسترسی‌های نقش‌ها
        for custom_role in self.custom_roles.filter(is_active=True):
            permissions.update(custom_role.permissions.filter(is_active=True))
        
        return list(permissions)
    
    def add_permission(self, permission_code):
        """اضافه کردن یک دسترسی به کاربر"""
        try:
            permission = Permission.objects.get(code=permission_code, is_active=True)
            self.custom_permissions.add(permission)
            return True
        except Permission.DoesNotExist:
            return False
    
    def remove_permission(self, permission_code):
        """حذف یک دسترسی از کاربر"""
        try:
            permission = Permission.objects.get(code=permission_code)
            self.custom_permissions.remove(permission)
            return True
        except Permission.DoesNotExist:
            return False
    
    def add_role(self, role_name):
        """اضافه کردن یک نقش به کاربر"""
        try:
            role = Role.objects.get(name=role_name, is_active=True)
            self.custom_roles.add(role)
            return True
        except Role.DoesNotExist:
            return False
    
    def remove_role(self, role_name):
        """حذف یک نقش از کاربر"""
        try:
            role = Role.objects.get(name=role_name)
            self.custom_roles.remove(role)
            return True
        except Role.DoesNotExist:
            return False