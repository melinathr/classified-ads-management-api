from django.core.management.base import BaseCommand
from accounts.models import Permission, Role


class Command(BaseCommand):
    help = 'ایجاد دسترسی‌ها و نقش‌های پایه سیستم'

    def handle(self, *args, **kwargs):
        self.stdout.write('در حال ایجاد دسترسی‌ها...')
        
        # دسترسی‌های آگهی
        ad_permissions = [
            ('can_view_ads', 'مشاهده آگهی‌ها', 'ad'),
            ('can_create_ad', 'ایجاد آگهی', 'ad'),
            ('can_edit_own_ad', 'ویرایش آگهی خود', 'ad'),
            ('can_edit_any_ad', 'ویرایش هر آگهی', 'ad'),
            ('can_delete_own_ad', 'حذف آگهی خود', 'ad'),
            ('can_delete_any_ad', 'حذف هر آگهی', 'ad'),
            ('can_cancel_ad', 'لغو آگهی', 'ad'),
            ('can_assign_contractor', 'تخصیص پیمانکار', 'ad'),
        ]
        
        # دسترسی‌های درخواست کار
        proposal_permissions = [
            ('can_view_proposals', 'مشاهده درخواست‌ها', 'proposal'),
            ('can_create_proposal', 'ثبت درخواست کار', 'proposal'),
            ('can_cancel_own_proposal', 'لغو درخواست خود', 'proposal'),
            ('can_accept_proposal', 'پذیرش درخواست', 'proposal'),
            ('can_reject_proposal', 'رد درخواست', 'proposal'),
        ]
        
        # دسترسی‌های نظرات
        comment_permissions = [
            ('can_view_comments', 'مشاهده نظرات', 'comment'),
            ('can_add_comment', 'ثبت نظر', 'comment'),
            ('can_edit_own_comment', 'ویرایش نظر خود', 'comment'),
            ('can_delete_any_comment', 'حذف هر نظر', 'comment'),
        ]
        
        # دسترسی‌های تیکت
        ticket_permissions = [
            ('can_view_own_tickets', 'مشاهده تیکت‌های خود', 'ticket'),
            ('can_view_all_tickets', 'مشاهده همه تیکت‌ها', 'ticket'),
            ('can_create_ticket', 'ایجاد تیکت', 'ticket'),
            ('can_respond_to_ticket', 'پاسخ به تیکت', 'ticket'),
            ('can_close_ticket', 'بستن تیکت', 'ticket'),
            ('can_delete_ticket', 'حذف تیکت', 'ticket'),
        ]
        
        # دسترسی‌های کاربران
        user_permissions = [
            ('can_view_users', 'مشاهده لیست کاربران', 'user'),
            ('can_manage_roles', 'مدیریت نقش‌ها', 'user'),
            ('can_manage_permissions', 'مدیریت دسترسی‌ها', 'user'),
            ('can_change_user_role', 'تغییر نقش کاربران', 'user'),
            ('support_access', 'دسترسی پشتیبان', 'user'),
            ('admin_access', 'دسترسی مدیر', 'user'),
            ('provider_access', 'دسترسی پیمانکار', 'user'),
        ]
        
        all_permissions = (
            ad_permissions + 
            proposal_permissions + 
            comment_permissions + 
            ticket_permissions + 
            user_permissions
        )
        
        # ایجاد دسترسی‌ها
        created_count = 0
        for code, name, category in all_permissions:
            permission, created = Permission.objects.get_or_create(
                code=code,
                defaults={
                    'name': name,
                    'category': category,
                    'is_active': True
                }
            )
            if created:
                created_count += 1
                self.stdout.write(f'  ✓ {name}')
        
        self.stdout.write(self.style.SUCCESS(f'\n{created_count} دسترسی جدید ایجاد شد'))
        
        # ایجاد نقش‌های پایه
        self.stdout.write('\nدر حال ایجاد نقش‌های پایه...')
        
        # نقش مشتری
        customer_role, created = Role.objects.get_or_create(
            name='customer',
            defaults={
                'display_name': 'مشتری',
                'description': 'کاربر عادی که می‌تواند آگهی ثبت کند',
                'is_system_role': True
            }
        )
        if created:
            customer_permissions = Permission.objects.filter(code__in=[
                'can_view_ads', 'can_create_ad', 'can_edit_own_ad',
                'can_delete_own_ad', 'can_cancel_ad', 'can_assign_contractor',
                'can_accept_proposal', 'can_reject_proposal',
                'can_view_comments', 'can_add_comment',
                'can_view_own_tickets', 'can_create_ticket',
            ])
            customer_role.permissions.set(customer_permissions)
            self.stdout.write('  ✓ نقش مشتری')
        
        # نقش پیمانکار
        provider_role, created = Role.objects.get_or_create(
            name='provider',
            defaults={
                'display_name': 'پیمانکار',
                'description': 'ارائه‌دهنده خدمات',
                'is_system_role': True
            }
        )
        if created:
            provider_permissions = Permission.objects.filter(code__in=[
                'can_view_ads', 'can_view_proposals',
                'can_create_proposal', 'can_cancel_own_proposal',
                'can_view_comments',
                'can_view_own_tickets', 'can_create_ticket',
                'provider_access',
            ])
            provider_role.permissions.set(provider_permissions)
            self.stdout.write('  ✓ نقش پیمانکار')
        
        # نقش پشتیبان
        support_role, created = Role.objects.get_or_create(
            name='support',
            defaults={
                'display_name': 'پشتیبان',
                'description': 'پشتیبانی سیستم',
                'is_system_role': True
            }
        )
        if created:
            support_permissions = Permission.objects.filter(code__in=[
                'can_view_ads', 'can_view_all_tickets',
                'can_respond_to_ticket', 'can_close_ticket',
                'can_view_users', 'support_access',
            ])
            support_role.permissions.set(support_permissions)
            self.stdout.write('  ✓ نقش پشتیبان')
        
        # نقش مدیر
        admin_role, created = Role.objects.get_or_create(
            name='admin',
            defaults={
                'display_name': 'مدیر سیستم',
                'description': 'دسترسی کامل به سیستم',
                'is_system_role': True
            }
        )
        if created:
            # مدیر همه دسترسی‌ها رو داره
            admin_role.permissions.set(Permission.objects.all())
            self.stdout.write('  ✓ نقش مدیر')
        
        self.stdout.write(self.style.SUCCESS('\n✅ راه‌اندازی با موفقیت انجام شد!'))