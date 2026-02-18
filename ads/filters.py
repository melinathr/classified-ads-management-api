import django_filters
from .models import Comment


class CommentFilter(django_filters.FilterSet):
    """فیلتر برای نظرات"""
    
    # فیلتر دقیق بر اساس امتیاز
    rating = django_filters.NumberFilter(
        field_name='rating',
        label='امتیاز دقیق (1-5)'
    )
    
    # فیلتر بر اساس حداقل امتیاز
    min_rating = django_filters.NumberFilter(
        field_name='rating',
        lookup_expr='gte',
        label='حداقل امتیاز'
    )
    
    # فیلتر بر اساس حداکثر امتیاز
    max_rating = django_filters.NumberFilter(
        field_name='rating',
        lookup_expr='lte',
        label='حداکثر امتیاز'
    )
    
    # فیلتر بر اساس پیمانکار
    contractor = django_filters.NumberFilter(
        field_name='contractor__id',
        label='شناسه پیمانکار'
    )
    
    # فیلتر بر اساس آگهی
    ad = django_filters.NumberFilter(
        field_name='ad__id',
        label='شناسه آگهی'
    )
    
    # فیلتر بر اساس کاربر نظردهنده
    user = django_filters.NumberFilter(
        field_name='user__id',
        label='شناسه کاربر نظردهنده'
    )
    
    # جستجو در متن نظر
    search = django_filters.CharFilter(
        field_name='text',
        lookup_expr='icontains',
        label='جستجو در متن نظر'
    )
    
    # فیلتر بر اساس بازه زمانی
    from_date = django_filters.DateTimeFilter(
        field_name='created_at',
        lookup_expr='gte',
        label='از تاریخ'
    )
    
    to_date = django_filters.DateTimeFilter(
        field_name='created_at',
        lookup_expr='lte',
        label='تا تاریخ'
    )
    
    class Meta:
        model = Comment
        fields = [
            'rating', 
            'min_rating', 
            'max_rating', 
            'contractor', 
            'ad', 
            'user',
            'search',
            'from_date',
            'to_date'
        ]