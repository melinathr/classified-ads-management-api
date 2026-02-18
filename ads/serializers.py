from rest_framework import serializers
from .models import Ad, Comment, AdProposal
from django.contrib.auth import get_user_model
from datetime import datetime, timedelta
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field, OpenApiExample
from drf_spectacular.types import OpenApiTypes

User = get_user_model()



class AdSerializer(serializers.ModelSerializer):
    creator_username = serializers.CharField(source='creator.username', read_only=True)
    creator_name = serializers.SerializerMethodField()
    contractor_username = serializers.CharField(source='contractor.username', read_only=True)
    contractor_name = serializers.SerializerMethodField()
    can_assign_contractor = serializers.BooleanField(read_only=True)
    can_mark_as_done_by_contractor = serializers.BooleanField(read_only=True)
    can_confirm_completion = serializers.BooleanField(read_only=True)
    can_cancel = serializers.BooleanField(read_only=True)
    can_submit_proposal = serializers.BooleanField(read_only=True)
    proposals_count = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = Ad
        fields = [
            'id',
            'title',
            'description',
            'category',
            'status',
            'status_display',
            'created_at',
            'updated_at',
            'creator',
            'creator_username',
            'creator_name',
            'contractor',
            'contractor_username',
            'contractor_name',
            'execution_time',
            'execution_location',
            'work_completed_at',
            'work_confirmed_at',
            'can_assign_contractor',
            'can_mark_as_done_by_contractor',
            'can_confirm_completion',
            'can_cancel',
            'can_submit_proposal',
            'proposals_count',
        ]
        read_only_fields = [
            'id', 'created_at', 'updated_at', 'creator', 'creator_username',
            'work_completed_at', 'work_confirmed_at'
        ]
    
    def get_creator_name(self, obj):
        if obj.creator.first_name or obj.creator.last_name:
            return f"{obj.creator.first_name} {obj.creator.last_name}".strip()
        return obj.creator.username
    
    def get_contractor_name(self, obj):
        if not obj.contractor:
            return None
        if obj.contractor.first_name or obj.contractor.last_name:
            return f"{obj.contractor.first_name} {obj.contractor.last_name}".strip()
        return obj.contractor.username
    
    def get_proposals_count(self, obj):
        return obj.proposals.filter(status='pending').count()


class AdProposalSerializer(serializers.ModelSerializer):
    contractor_username = serializers.CharField(source='contractor.username', read_only=True)
    contractor_phone = serializers.CharField(source='contractor.phone_number', read_only=True)
    contractor_email = serializers.CharField(source='contractor.email', read_only=True)
    ad_title = serializers.CharField(source='ad.title', read_only=True)
    can_cancel = serializers.BooleanField(read_only=True)
    can_accept = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = AdProposal
        fields = [
            'id',
            'ad',
            'ad_title',
            'contractor',
            'contractor_username',
            'contractor_phone',
            'contractor_email',
            'message',
            'proposed_price',
            'proposed_time',
            'status',
            'created_at',
            'updated_at',
            'can_cancel',
            'can_accept',
        ]
        read_only_fields = ['id', 'contractor', 'status', 'created_at', 'updated_at']


class CreateAdProposalSerializer(serializers.ModelSerializer):
    """سریالایزر برای ساخت درخواست جدید"""
    
    class Meta:
        model = AdProposal
        fields = ['ad', 'message', 'proposed_price', 'proposed_time']
    
    def validate_ad(self, value):
        """چک کنیم که آگهی باز باشه"""
        if not value.can_submit_proposal():
            raise serializers.ValidationError('فقط می‌توانید برای آگهی‌های باز درخواست ثبت کنید')
        return value
    
    def validate(self, attrs):
        """چک کنیم که پیمانکار قبلاً درخواست نداده باشه"""
        ad = attrs.get('ad')
        contractor = self.context['request'].user
        
        if AdProposal.objects.filter(ad=ad, contractor=contractor).exists():
            raise serializers.ValidationError('شما قبلاً برای این آگهی درخواست ثبت کرده‌اید')
        
        return attrs


class AssignContractorSerializer(serializers.Serializer):
    """سریالایزر برای تخصیص پیمانکار"""
    contractor_id = serializers.IntegerField()
    execution_time = serializers.DateTimeField(required=False, allow_null=True)
    execution_location = serializers.CharField(required=False, allow_blank=True)
    
    def validate_contractor_id(self, value):
        try:
            user = User.objects.get(id=value, role='provider')
        except User.DoesNotExist:
            raise serializers.ValidationError('پیمانکار یافت نشد')
        return value
    
class CommentSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source='user.username', read_only=True)
    contractor_username = serializers.CharField(source='contractor.username', read_only=True)
    ad_title = serializers.CharField(source='ad.title', read_only=True)
    
    class Meta:
        model = Comment
        fields = [
            'id',
            'user',
            'user_username',
            'ad',
            'ad_title',
            'contractor',
            'contractor_username',
            'text',
            'rating',
            'created_at'
        ]
        read_only_fields = ['id', 'created_at', 'user', 'user_username']
    
    def validate_rating(self, value):
        """چک کنیم که امتیاز بین 1 تا 5 باشه"""
        if value < 1 or value > 5:
            raise serializers.ValidationError('امتیاز باید بین 1 تا 5 باشد')
        return value
    


class SetScheduleSerializer(serializers.Serializer):
    """سریالایزر برای تنظیم زمان‌بندی اجرا"""
    execution_time = serializers.DateTimeField(
        required=True,
        help_text='زمان شروع انجام کار (YYYY-MM-DD HH:MM:SS)'
    )
    duration_minutes = serializers.IntegerField(
        required=True,
        min_value=15,
        max_value=1440,  # حداکثر 24 ساعت
        help_text='مدت زمان انجام کار (به دقیقه)'
    )
    execution_location = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        help_text='آدرس محل اجرا'
    )
    
    def validate_execution_time(self, value):
        """چک کنیم که زمان در گذشته نباشه"""
        if value < timezone.now():
            raise serializers.ValidationError('زمان انجام کار نمی‌تواند در گذشته باشد')
        return value
    
    
    class Meta:
        examples = [
            OpenApiExample(
                'مثال 1: تنظیم زمان‌بندی صبح',
                value={
                    'execution_time': '2025-12-30 09:00:00',
                    'duration_minutes': 120,
                    'execution_location': 'تهران، خیابان ولیعصر، پلاک 100'
                },
                description='تنظیم کار برای ساعت 9 صبح به مدت 2 ساعت'
            ),
            OpenApiExample(
                'مثال 2: تنظیم زمان‌بندی عصر',
                value={
                    'execution_time': '2025-12-30 15:30:00',
                    'duration_minutes': 90,
                    'execution_location': 'تهران، خیابان انقلاب'
                },
                description='تنظیم کار برای ساعت 3:30 عصر به مدت 1.5 ساعت'
            ),
        ]


class DailyScheduleItemSerializer(serializers.ModelSerializer):
    """سریالایزر برای نمایش یک آیتم در برنامه روزانه"""
    creator_name = serializers.SerializerMethodField()
    start_time = serializers.DateTimeField(source='execution_time')
    end_time = serializers.DateTimeField(source='execution_end_time')
    duration_display = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = Ad
        fields = [
            'id',
            'title',
            'description',
            'category',
            'status',
            'status_display',
            'creator',
            'creator_name',
            'start_time',
            'end_time',
            'duration_display',
            'execution_location',
            'execution_duration',
        ]
    
    def get_creator_name(self, obj):
        if obj.creator.first_name or obj.creator.last_name:
            return f"{obj.creator.first_name} {obj.creator.last_name}".strip()
        return obj.creator.username
    
    def get_duration_display(self, obj):
        """نمایش مدت زمان به صورت خوانا"""
        if not obj.execution_duration:
            return None
        
        hours = obj.execution_duration // 60
        minutes = obj.execution_duration % 60
        
        if hours > 0 and minutes > 0:
            return f"{hours} ساعت و {minutes} دقیقه"
        elif hours > 0:
            return f"{hours} ساعت"
        else:
            return f"{minutes} دقیقه"


class WeeklyScheduleSerializer(serializers.Serializer):
    """سریالایزر برای برنامه هفتگی"""
    date = serializers.DateField()
    day_name = serializers.CharField()
    total_tasks = serializers.IntegerField()
    total_duration = serializers.IntegerField()  # به دقیقه
    tasks = DailyScheduleItemSerializer(many=True)