from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from datetime import datetime, timedelta

User = settings.AUTH_USER_MODEL


class Ad(models.Model):
    STATUS_CHOICES = (
        ('open', 'باز'),
        ('assigned', 'تخصیص شده'),
        ('pending_confirmation', 'در انتظار تایید'),
        ('done', 'انجام شده'),
        ('cancelled', 'لغو شده'),
    )

    title = models.CharField(max_length=200)
    description = models.TextField()
    category = models.CharField(max_length=100)
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default='open')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    creator = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_ads'
    )

    contractor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_ads'
    )

    # زمان و مکان اجرا
    execution_time = models.DateTimeField(
        null=True, 
        blank=True,
        help_text='زمان شروع انجام کار'
    )
    execution_end_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text='زمان پایان انجام کار'
    )
    execution_duration = models.IntegerField(
        null=True,
        blank=True,
        help_text='مدت زمان انجام کار (به دقیقه)'
    )
    execution_location = models.CharField(max_length=255, null=True, blank=True)
    
    # فیلدهای ردیابی
    work_completed_at = models.DateTimeField(null=True, blank=True)
    work_confirmed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.title

    def can_assign_contractor(self):
        """آیا می‌شه پیمانکار تخصیص داد؟"""
        return self.status == 'open'

    def can_mark_as_done_by_contractor(self):
        """آیا پیمانکار می‌تونه اعلام کنه کار تموم شده؟"""
        return self.status == 'assigned'
    
    def can_confirm_completion(self):
        """آیا مشتری می‌تونه تایید کنه که کار تموم شده؟"""
        return self.status == 'pending_confirmation'

    def can_cancel(self):
        """آیا می‌شه لغو کرد؟"""
        return self.status in ['open', 'assigned', 'pending_confirmation']
    
    def can_submit_proposal(self):
        """آیا می‌شه درخواست اخذ کار ثبت کرد؟"""
        return self.status == 'open'
    
    def can_set_schedule(self):
        """آیا می‌شه زمان‌بندی تنظیم کرد؟"""
        return self.status in ['assigned', 'pending_confirmation'] and self.contractor is not None
    
    def check_time_conflict(self, start_time, end_time, exclude_self=True):
        """
        چک می‌کنه که آیا زمان پیشنهادی با آگهی‌های دیگه پیمانکار تداخل داره یا نه
        """
        if not self.contractor:
            return False, None
        
        # آگهی‌های تخصیص داده شده به این پیمانکار که زمان‌بندی دارن
        contractor_ads = Ad.objects.filter(
            contractor=self.contractor,
            status__in=['assigned', 'pending_confirmation'],
            execution_time__isnull=False,
            execution_end_time__isnull=False
        )
        
        if exclude_self:
            contractor_ads = contractor_ads.exclude(id=self.id)
        
        # چک کردن تداخل
        for ad in contractor_ads:
            # تداخل زمانی: اگه start جدید قبل از end قدیمی باشه و end جدید بعد از start قدیمی باشه
            if (start_time < ad.execution_end_time and end_time > ad.execution_time):
                return True, ad
        
        return False, None
    
    def set_execution_schedule(self, start_time, duration_minutes):
        """
        تنظیم زمان‌بندی اجرا
        """
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        # چک تداخل
        has_conflict, conflicting_ad = self.check_time_conflict(start_time, end_time)
        
        if has_conflict:
            raise ValidationError(
                f'این زمان با آگهی "{conflicting_ad.title}" تداخل دارد. '
                f'(زمان: {conflicting_ad.execution_time.strftime("%H:%M")} - '
                f'{conflicting_ad.execution_end_time.strftime("%H:%M")})'
            )
        
        self.execution_time = start_time
        self.execution_end_time = end_time
        self.execution_duration = duration_minutes
        self.save()
        
        return True


class AdProposal(models.Model):
    """درخواست اخذ کار توسط پیمانکار"""
    
    STATUS_CHOICES = (
        ('pending', 'در انتظار'),
        ('accepted', 'پذیرفته شده'),
        ('rejected', 'رد شده'),
        ('cancelled', 'لغو شده'),
    )
    
    ad = models.ForeignKey(
        Ad,
        on_delete=models.CASCADE,
        related_name='proposals'
    )
    
    contractor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='proposals'
    )
    
    message = models.TextField(help_text='پیام پیمانکار به مشتری')
    proposed_price = models.DecimalField(
        max_digits=10, 
        decimal_places=0,
        null=True,
        blank=True,
        help_text='قیمت پیشنهادی (اختیاری)'
    )
    proposed_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text='زمان پیشنهادی برای انجام کار (اختیاری)'
    )
    
    status = models.CharField(
        max_length=20, 
        choices=STATUS_CHOICES, 
        default='pending'
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['ad', 'contractor']
        ordering = ['-created_at']
    
    def __str__(self):
        return f'Proposal by {self.contractor.username} for {self.ad.title}'
    
    def can_cancel(self):
        """آیا پیمانکار می‌تونه درخواستش رو لغو کنه؟"""
        return self.status == 'pending'
    
    def can_accept(self):
        """آیا مشتری می‌تونه این درخواست رو قبول کنه؟"""
        return self.status == 'pending' and self.ad.status == 'open'


class Comment(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='comments'
    )
    ad = models.ForeignKey(
        Ad,
        on_delete=models.CASCADE,
        related_name='comments'
    )
    contractor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='received_comments'
    )

    text = models.TextField()
    rating = models.PositiveSmallIntegerField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'ad', 'contractor']

    def __str__(self):
        return f'Comment by {self.user} on {self.ad}'