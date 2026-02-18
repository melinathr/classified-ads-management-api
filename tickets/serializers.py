from rest_framework import serializers
from .models import Ticket


class TicketSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source='user.username', read_only=True)
    user_full_name = serializers.SerializerMethodField()
    ad_title = serializers.CharField(source='ad.title', read_only=True, allow_null=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    responder_username = serializers.CharField(source='responder.username', read_only=True, allow_null=True)
    can_respond = serializers.BooleanField(read_only=True)
    can_close = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = Ticket
        fields = [
            'id',
            'user',
            'user_username',
            'user_full_name',
            'ad',
            'ad_title',
            'title',
            'message',
            'response',
            'status',
            'status_display',
            'responder',
            'responder_username',
            'responded_at',
            'created_at',
            'updated_at',
            'can_respond',
            'can_close',
        ]
        read_only_fields = [
            'id', 'user', 'created_at', 'updated_at', 
            'responder', 'responded_at'
        ]
    
    def get_user_full_name(self, obj):
        if obj.user.first_name or obj.user.last_name:
            return f"{obj.user.first_name} {obj.user.last_name}".strip()
        return obj.user.username


class CreateTicketSerializer(serializers.ModelSerializer):
    """سریالایزر برای ساخت تیکت جدید"""
    
    class Meta:
        model = Ticket
        fields = ['title', 'message', 'ad']
    
    def validate_ad(self, value):
        """اگه آگهی وارد شده، چک کنیم که کاربر به آن دسترسی داره"""
        if value:
            user = self.context['request'].user
            # کاربر باید صاحب آگهی یا پیمانکار آن باشه
            if value.creator != user and value.contractor != user:
                raise serializers.ValidationError(
                    'شما فقط می‌توانید برای آگهی‌های خود تیکت ثبت کنید'
                )
        return value


class RespondToTicketSerializer(serializers.Serializer):
    """سریالایزر برای پاسخ به تیکت"""
    response = serializers.CharField(
        required=True,
        help_text='متن پاسخ',
        style={'base_template': 'textarea.html'}
    )
    status = serializers.ChoiceField(
        choices=['in_progress', 'closed'],
        required=False,
        default='in_progress',
        help_text='وضعیت تیکت بعد از پاسخ'
    )
    
    def validate_response(self, value):
        if not value or len(value.strip()) < 10:
            raise serializers.ValidationError('پاسخ باید حداقل 10 کاراکتر باشد')
        return value


class TicketStatsSerializer(serializers.Serializer):
    """آمار تیکت‌ها"""
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    in_progress = serializers.IntegerField()
    closed = serializers.IntegerField()
    average_response_time = serializers.FloatField(allow_null=True)