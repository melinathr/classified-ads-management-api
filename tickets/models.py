from django.conf import settings
from django.db import models
from ads.models import Ad

User = settings.AUTH_USER_MODEL


class Ticket(models.Model):
    STATUS_CHOICES = (
        ('open', 'باز'),
        ('in_progress', 'در حال بررسی'),
        ('closed', 'بسته'),
    )

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='tickets'
    )

    ad = models.ForeignKey(
        Ad,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tickets',
        help_text='آگهی مرتبط (اختیاری)'
    )

    title = models.CharField(max_length=200, help_text='عنوان تیکت')
    message = models.TextField(help_text='پیام کاربر')
    response = models.TextField(blank=True, help_text='پاسخ پشتیبان')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open')
    
    # فیلد جدید برای پشتیبانی که به تیکت پاسخ داده
    responder = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='responded_tickets',
        help_text='پشتیبانی که پاسخ داده'
    )
    
    responded_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='زمان پاسخ'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Ticket #{self.id} - {self.title}'
    
    def can_respond(self):
        """آیا می‌شه به این تیکت پاسخ داد؟"""
        return self.status in ['open', 'in_progress']
    
    def can_close(self):
        """آیا می‌شه این تیکت رو بست؟"""
        return self.status != 'closed'