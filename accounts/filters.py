import django_filters
from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q

User = get_user_model()


class ContractorFilter(django_filters.FilterSet):
    """فیلتر برای پیمانکارها"""
    
    # فیلتر بر اساس حداقل میانگین امتیاز
    min_rating = django_filters.NumberFilter(
        method='filter_min_rating',
        label='حداقل میانگین امتیاز (1-5)'
    )
    
    # فیلتر بر اساس حداقل تعداد نظرات
    min_comments = django_filters.NumberFilter(
        method='filter_min_comments',
        label='حداقل تعداد نظرات'
    )
    
    # فیلتر بر اساس حداقل تعداد کارهای انجام شده
    min_completed_jobs = django_filters.NumberFilter(
        method='filter_min_completed_jobs',
        label='حداقل تعداد کارهای انجام شده'
    )
    
    # جستجو در نام و نام کاربری
    search = django_filters.CharFilter(
        method='filter_search',
        label='جستجو در نام یا نام کاربری'
    )
    
    class Meta:
        model = User
        fields = ['min_rating', 'min_comments', 'min_completed_jobs', 'search']
    
    def filter_min_rating(self, queryset, name, value):
        """فیلتر پیمانکارهایی که میانگین امتیازشون بیشتر یا مساوی value هست"""
        from ads.models import Comment
        
        # پیدا کردن IDهای پیمانکارهایی که شرط رو دارن
        contractors_with_rating = Comment.objects.filter(
            contractor__role='provider'
        ).values('contractor').annotate(
            avg_rating=Avg('rating')
        ).filter(
            avg_rating__gte=value
        ).values_list('contractor', flat=True)
        
        return queryset.filter(id__in=contractors_with_rating)
    
    def filter_min_comments(self, queryset, name, value):
        """فیلتر پیمانکارهایی که حداقل value تا نظر دارن"""
        from ads.models import Comment
        
        contractors_with_comments = Comment.objects.filter(
            contractor__role='provider'
        ).values('contractor').annotate(
            comment_count=Count('id')
        ).filter(
            comment_count__gte=value
        ).values_list('contractor', flat=True)
        
        return queryset.filter(id__in=contractors_with_comments)
    
    def filter_min_completed_jobs(self, queryset, name, value):
        """فیلتر پیمانکارهایی که حداقل value کار انجام دادن"""
        from ads.models import Ad
        
        contractors_with_jobs = Ad.objects.filter(
            contractor__role='provider',
            status='done'
        ).values('contractor').annotate(
            job_count=Count('id')
        ).filter(
            job_count__gte=value
        ).values_list('contractor', flat=True)
        
        return queryset.filter(id__in=contractors_with_jobs)
    
    def filter_search(self, queryset, name, value):
        """جستجو در نام، نام خانوادگی و نام کاربری"""
        return queryset.filter(
            Q(username__icontains=value) |
            Q(first_name__icontains=value) |
            Q(last_name__icontains=value)
        )