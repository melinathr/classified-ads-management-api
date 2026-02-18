from rest_framework import generics, status, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.db.models import Avg, Count
from .models import Ad, Comment, AdProposal
from datetime import datetime, timedelta, time
from django.utils import timezone
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiExample
from drf_spectacular.types import OpenApiTypes

from .serializers import (
    AdSerializer, 
    CommentSerializer, 
    AssignContractorSerializer,
    AdProposalSerializer,
    CreateAdProposalSerializer,
    SetScheduleSerializer,  # این خط رو اضافه کن
    DailyScheduleItemSerializer,
)
from .permissions import IsAdOwner, CanAddComment, IsProvider
from .filters import CommentFilter

User = get_user_model()


class AdListCreateView(generics.ListCreateAPIView):
    """لیست آگهی‌ها و ساخت آگهی جدید"""
    serializer_class = AdSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    
    def get_queryset(self):
        user = self.request.user
        
        # اگر کاربر لاگین نکرده، فقط آگهی‌های باز و تخصیص شده رو نشون بده
        if not user.is_authenticated:
            return Ad.objects.filter(status__in=['open', 'assigned']).order_by('-created_at')
        
        # ادمین و پشتیبان همه آگهی‌ها رو می‌بینن
        if user.role in ['admin', 'support']:
            return Ad.objects.all().order_by('-created_at')
        
        from django.db.models import Q
        
        return Ad.objects.filter(
            Q(status__in=['open', 'assigned', 'pending_confirmation', 'done']) |
            Q(status='cancelled', creator=user) |
            Q(status='cancelled', contractor=user)
        ).order_by('-created_at')
    
    def perform_create(self, serializer):
        """هنگام ساخت آگهی، creator رو ست می‌کنیم و وضعیت باز می‌شه"""
        serializer.save(creator=self.request.user, status='open')


class MyAdsListView(generics.ListAPIView):
    """لیست آگهی‌های خودم - همه وضعیت‌ها رو نشون می‌ده"""
    serializer_class = AdSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        # صاحب آگهی همه آگهی‌های خودش رو می‌بینه (حتی لغو شده‌ها)
        return Ad.objects.filter(creator=self.request.user).order_by('-created_at')



class OpenAdsListView(generics.ListAPIView):
    """لیست آگهی‌های باز (برای پیمانکارها)"""
    serializer_class = AdSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        # فقط آگهی‌های باز رو نشون بده
        return Ad.objects.filter(status='open').order_by('-created_at')


class AdDetailView(generics.RetrieveUpdateDestroyAPIView):
    """جزئیات، ویرایش و حذف آگهی"""
    queryset = Ad.objects.all()
    serializer_class = AdSerializer
    permission_classes = [IsAuthenticated, IsAdOwner]
    
    def get_permissions(self):
        """برای GET نیاز به IsAdOwner نیست"""
        if self.request.method == 'GET':
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsAdOwner()]
    
    def update(self, request, *args, **kwargs):
        """فقط فیلدهای خاص قابل ویرایش هستن"""
        instance = self.get_object()
        
        # نمی‌شه آگهی لغو شده یا انجام شده رو ویرایش کرد
        if instance.status in ['done', 'cancelled']:
            return Response(
                {'error': f'نمی‌توانید آگهی {instance.get_status_display()} را ویرایش کنید'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # فقط فیلدهای مشخص قابل ویرایش
        allowed_fields = ['title', 'description', 'category', 'execution_time', 'execution_location']
        filtered_data = {k: v for k, v in request.data.items() if k in allowed_fields}
        
        serializer = self.get_serializer(instance, data=filtered_data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        
        return Response(serializer.data)


class AssignedAdsListView(generics.ListAPIView):
    """لیست آگهی‌هایی که به من (پیمانکار) تخصیص داده شده"""
    serializer_class = AdSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        # فقط پیمانکارها می‌تونن ببینن
        if self.request.user.role != 'provider':
            return Ad.objects.none()
        return Ad.objects.filter(contractor=self.request.user).order_by('-created_at')




class AssignContractorView(APIView):
    """تخصیص پیمانکار به آگهی - تغییر وضعیت از 'باز' به 'تخصیص شده'"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response({'error': 'آگهی پیدا نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # فقط صاحب آگهی می‌تونه پیمانکار تخصیص بده
        if ad.creator != request.user and request.user.role != 'admin':
            return Response(
                {'error': 'شما اجازه تخصیص پیمانکار را ندارید'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک کنیم که آگهی باز باشه
        if not ad.can_assign_contractor():
            return Response(
                {'error': f'نمی‌توان به آگهی {ad.get_status_display()} پیمانکار تخصیص داد. فقط آگهی‌های باز قابل تخصیص هستند.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = AssignContractorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        contractor_id = serializer.validated_data['contractor_id']
        
        try:
            contractor = User.objects.get(id=contractor_id, role='provider')
        except User.DoesNotExist:
            return Response({'error': 'پیمانکار یافت نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # تخصیص پیمانکار و تغییر وضعیت
        ad.contractor = contractor
        ad.status = 'assigned'
        ad.execution_time = serializer.validated_data.get('execution_time')
        ad.execution_location = serializer.validated_data.get('execution_location')
        ad.save()
        
        return Response(AdSerializer(ad).data)


class MarkAsDoneView(APIView):
    """علامت‌گذاری آگهی به عنوان انجام شده - فقط پیمانکار"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response({'error': 'آگهی پیدا نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # فقط پیمانکار می‌تونه کار رو به عنوان انجام شده علامت بزنه
        if ad.contractor != request.user:
            return Response(
                {'error': 'فقط پیمانکار تخصیص داده شده می‌تواند آگهی را به عنوان انجام شده علامت بزند'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک کنیم که وضعیت تخصیص شده باشه
        if not ad.can_mark_as_done():
            return Response(
                {'error': f'نمی‌توان آگهی {ad.get_status_display()} را به عنوان انجام شده علامت زد'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        ad.status = 'done'
        ad.save()
        
        return Response(AdSerializer(ad).data)


class CancelAdView(APIView):
    """لغو آگهی - فقط صاحب آگهی یا ادمین"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response({'error': 'آگهی پیدا نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # فقط صاحب آگهی یا ادمین می‌تونه لغو کنه
        if ad.creator != request.user and request.user.role != 'admin':
            return Response(
                {'error': 'شما اجازه لغو این آگهی را ندارید'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک کنیم که قابل لغو باشه (قبل از done)
        if not ad.can_cancel():
            return Response(
                {'error': f'نمی‌توان آگهی {ad.get_status_display()} را لغو کرد'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # دلیل لغو (اختیاری)
        cancellation_reason = request.data.get('reason', '')
        
        ad.status = 'cancelled'
        ad.save()
        
        # اگر پیمانکار تخصیص داده شده بود، به اون اطلاع بده (می‌تونی notification سیستم اضافه کنی)
        message = 'آگهی با موفقیت لغو شد'
        if ad.contractor:
            message += '. پیمانکار از لغو آگهی مطلع خواهد شد.'
        
        return Response({
            'message': message,
            'reason': cancellation_reason,
            'ad': AdSerializer(ad).data
        })


class CommentListCreateView(generics.ListCreateAPIView):
    """نظرات یک آگهی و ثبت نظر جدید"""
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated, CanAddComment]
    
    def get_queryset(self):
        ad_pk = self.kwargs.get('ad_pk')
        return Comment.objects.filter(ad_id=ad_pk).order_by('-created_at')
    
    def perform_create(self, serializer):
        ad_pk = self.kwargs.get('ad_pk')
        try:
            ad = Ad.objects.get(pk=ad_pk)
        except Ad.DoesNotExist:
            raise serializers.ValidationError('آگهی پیدا نشد')
        
        # چک کنیم که آگهی انجام شده باشه
        if ad.status != 'done':
            raise serializers.ValidationError('فقط می‌توانید برای آگهی‌های انجام شده نظر ثبت کنید')
        
        # چک کنیم که صاحب آگهی باشه
        if ad.creator != self.request.user:
            raise serializers.ValidationError('فقط صاحب آگهی می‌تواند نظر ثبت کند')
        
        # چک کنیم که پیمانکار وجود داشته باشه
        if not ad.contractor:
            raise serializers.ValidationError('این آگهی پیمانکار ندارد')
        
        # چک کنیم که قبلاً نظر نداده باشه
        if Comment.objects.filter(user=self.request.user, ad=ad, contractor=ad.contractor).exists():
            raise serializers.ValidationError('شما قبلاً برای این آگهی نظر ثبت کرده‌اید')
        
        serializer.save(user=self.request.user, ad=ad, contractor=ad.contractor)
        
class CommentPagination(PageNumberPagination):
    """Pagination سفارشی برای نظرات"""
    page_size = 10  # تعداد نظرات در هر صفحه
    page_size_query_param = 'page_size'  # کاربر می‌تونه تعداد رو تغییر بده
    max_page_size = 100  # حداکثر تعداد در هر صفحه


  
class AllCommentsListView(generics.ListAPIView):
    """
    لیست همه نظرات با فیلتر و Pagination
    
    فیلترها:
    - rating: امتیاز دقیق (1-5)
    - min_rating: حداقل امتیاز
    - max_rating: حداکثر امتیاز
    - contractor: شناسه پیمانکار
    - ad: شناسه آگهی
    - user: شناسه کاربر نظردهنده
    - search: جستجو در متن نظر
    - from_date: از تاریخ (YYYY-MM-DD)
    - to_date: تا تاریخ (YYYY-MM-DD)
    
    مرتب‌سازی:
    - created_at: تاریخ ثبت
    - rating: امتیاز
    - -created_at: جدیدترین اول (پیش‌فرض)
    - -rating: بالاترین امتیاز اول
    
    Pagination:
    - page: شماره صفحه
    - page_size: تعداد نتایج در هر صفحه (پیش‌فرض: 10، حداکثر: 100)
    
    مثال:
    GET /api/ads/comments/?min_rating=4&contractor=5&ordering=-created_at&page=1&page_size=20
    """
    queryset = Comment.objects.all()
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CommentPagination
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = CommentFilter
    ordering_fields = ['created_at', 'rating']
    ordering = ['-created_at']  # پیش‌فرض: جدیدترین اول


class ContractorCommentsListView(generics.ListAPIView):
    """
    لیست نظرات یک پیمانکار با فیلتر و Pagination
    
    فیلترها:
    - rating: امتیاز دقیق (1-5)
    - min_rating: حداقل امتیاز
    - max_rating: حداکثر امتیاز
    - search: جستجو در متن نظر
    
    مثال:
    GET /api/ads/contractors/5/comments/?min_rating=4&ordering=-rating
    """
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CommentPagination
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = CommentFilter
    ordering_fields = ['created_at', 'rating']
    ordering = ['-created_at']
    
    def get_queryset(self):
        contractor_id = self.kwargs.get('contractor_id')
        return Comment.objects.filter(contractor_id=contractor_id).order_by('-created_at')


class ContractorCommentsByRatingView(APIView):
    """
    نظرات یک پیمانکار گروه‌بندی شده بر اساس امتیاز
    
    Response:
    {
        "contractor": {...},
        "total_comments": 50,
        "average_rating": 4.2,
        "rating_distribution": {
            "5": {"count": 25, "percentage": 50.0},
            "4": {"count": 15, "percentage": 30.0},
            "3": {"count": 7, "percentage": 14.0},
            "2": {"count": 2, "percentage": 4.0},
            "1": {"count": 1, "percentage": 2.0}
        },
        "comments_by_rating": {
            "5": [...],  // لیست نظرات 5 ستاره
            "4": [...],
            ...
        }
    }
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request, contractor_id):
        try:
            contractor = User.objects.get(id=contractor_id, role='provider')
        except User.DoesNotExist:
            return Response(
                {'error': 'پیمانکار یافت نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        comments = Comment.objects.filter(contractor=contractor)
        total_comments = comments.count()
        
        if total_comments == 0:
            return Response({
                'contractor': {
                    'id': contractor.id,
                    'username': contractor.username,
                },
                'total_comments': 0,
                'average_rating': 0,
                'rating_distribution': {},
                'comments_by_rating': {}
            })
        
        # محاسبه میانگین
        avg_rating = comments.aggregate(avg=Avg('rating'))['avg']
        
        # توزیع امتیازات
        rating_distribution = {}
        comments_by_rating = {}
        
        for rating in range(5, 0, -1):  # از 5 تا 1
            rating_comments = comments.filter(rating=rating)
            count = rating_comments.count()
            percentage = (count / total_comments * 100) if total_comments > 0 else 0
            
            rating_distribution[str(rating)] = {
                'count': count,
                'percentage': round(percentage, 1)
            }
            
            # فقط 5 نظر اول از هر امتیاز رو برمی‌گردونیم (برای جلوگیری از حجم زیاد)
            comments_by_rating[str(rating)] = CommentSerializer(
                rating_comments[:5],
                many=True
            ).data
        
        return Response({
            'contractor': {
                'id': contractor.id,
                'username': contractor.username,
                'full_name': f"{contractor.first_name} {contractor.last_name}".strip() or contractor.username,
            },
            'total_comments': total_comments,
            'average_rating': round(avg_rating, 2),
            'rating_distribution': rating_distribution,
            'comments_by_rating': comments_by_rating,
        })


class ContractorRatingSummaryView(APIView):
    """خلاصه امتیازات یک پیمانکار"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, contractor_id):
        try:
            contractor = User.objects.get(id=contractor_id, role='provider')
        except User.DoesNotExist:
            return Response(
                {'error': 'پیمانکار یافت نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        comments = Comment.objects.filter(contractor=contractor)
        total = comments.count()
        
        if total == 0:
            return Response({
                'contractor_id': contractor_id,
                'total_comments': 0,
                'average_rating': 0,
                'ratings': {str(i): 0 for i in range(1, 6)}
            })
        
        # شمارش هر امتیاز
        ratings = {}
        for i in range(1, 6):
            ratings[str(i)] = comments.filter(rating=i).count()
        
        avg = comments.aggregate(avg=Avg('rating'))['avg']
        
        return Response({
            'contractor_id': contractor_id,
            'contractor_name': contractor.username,
            'total_comments': total,
            'average_rating': round(avg, 2),
            'ratings': ratings
        })     


class ContractorRatingsView(generics.ListAPIView):
    """لیست نظرات یک پیمانکار - برای دیدن امتیازات و نظرات"""
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        contractor_id = self.kwargs.get('contractor_id')
        return Comment.objects.filter(contractor_id=contractor_id).order_by('-created_at')


class ContractorStatsView(APIView):
    """آمار یک پیمانکار - میانگین امتیاز و تعداد نظرات"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, contractor_id):
        try:
            contractor = User.objects.get(id=contractor_id, role='provider')
        except User.DoesNotExist:
            return Response({'error': 'پیمانکار یافت نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        from django.db.models import Avg, Count
        
        stats = Comment.objects.filter(contractor=contractor).aggregate(
            average_rating=Avg('rating'),
            total_comments=Count('id')
        )
        
        completed_jobs = Ad.objects.filter(contractor=contractor, status='done').count()
        assigned_jobs = Ad.objects.filter(contractor=contractor, status='assigned').count()
        
        return Response({
            'contractor': {
                'id': contractor.id,
                'username': contractor.username,
                'email': contractor.email,
                'phone_number': contractor.phone_number,
            },
            'average_rating': round(stats['average_rating'], 2) if stats['average_rating'] else 0,
            'total_comments': stats['total_comments'],
            'completed_jobs': completed_jobs,
            'assigned_jobs': assigned_jobs,
        })


class AdProposalListCreateView(generics.ListCreateAPIView):
    """لیست و ساخت درخواست اخذ کار"""
    permission_classes = [IsAuthenticated]
    
    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CreateAdProposalSerializer
        return AdProposalSerializer
    
    def get_queryset(self):
        user = self.request.user
        
        # پیمانکار فقط درخواست‌های خودش رو می‌بینه
        if user.role == 'provider':
            return AdProposal.objects.filter(contractor=user)
        
        # مشتری فقط درخواست‌های آگهی‌های خودش رو می‌بینه
        return AdProposal.objects.filter(ad__creator=user)
    
    def perform_create(self, serializer):
        """پیمانکار درخواست می‌ده"""
        if self.request.user.role != 'provider':
            raise serializers.ValidationError('فقط پیمانکاران می‌توانند درخواست اخذ کار ثبت کنند')
        
        serializer.save(contractor=self.request.user, status='pending')


class AdProposalDetailView(generics.RetrieveAPIView):
    """جزئیات درخواست"""
    queryset = AdProposal.objects.all()
    serializer_class = AdProposalSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        
        # پیمانکار فقط درخواست‌های خودش رو می‌بینه
        if user.role == 'provider':
            return AdProposal.objects.filter(contractor=user)
        
        # مشتری فقط درخواست‌های آگهی‌های خودش رو می‌بینه
        return AdProposal.objects.filter(ad__creator=user)


class AdProposalsByAdView(generics.ListAPIView):
    """لیست درخواست‌های یک آگهی خاص - فقط صاحب آگهی"""
    serializer_class = AdProposalSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        ad_pk = self.kwargs.get('ad_pk')
        
        # فقط صاحب آگهی می‌تونه درخواست‌ها رو ببینه
        return AdProposal.objects.filter(
            ad_id=ad_pk,
            ad__creator=self.request.user
        ).order_by('-created_at')


class CancelProposalView(APIView):
    """لغو درخواست توسط پیمانکار"""
    permission_classes = [IsAuthenticated, IsProvider]
    
    def post(self, request, pk):
        try:
            proposal = AdProposal.objects.get(pk=pk, contractor=request.user)
        except AdProposal.DoesNotExist:
            return Response(
                {'error': 'درخواست پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if not proposal.can_cancel():
            return Response(
                {'error': 'فقط می‌توانید درخواست‌های در انتظار را لغو کنید'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        proposal.status = 'cancelled'
        proposal.save()
        
        return Response({
            'message': 'درخواست با موفقیت لغو شد',
            'proposal': AdProposalSerializer(proposal).data
        })


class AcceptProposalView(APIView):
    """قبول کردن درخواست و تخصیص پیمانکار - فقط صاحب آگهی"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            proposal = AdProposal.objects.get(pk=pk)
        except AdProposal.DoesNotExist:
            return Response(
                {'error': 'درخواست پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # فقط صاحب آگهی می‌تونه قبول کنه
        if proposal.ad.creator != request.user:
            return Response(
                {'error': 'شما اجازه قبول این درخواست را ندارید'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if not proposal.can_accept():
            return Response(
                {'error': 'این درخواست قابل قبول نیست'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # قبول درخواست و تخصیص پیمانکار
        ad = proposal.ad
        ad.contractor = proposal.contractor
        ad.status = 'assigned'
        ad.execution_time = proposal.proposed_time or ad.execution_time
        ad.save()
        
        # وضعیت این درخواست
        proposal.status = 'accepted'
        proposal.save()
        
        # رد کردن بقیه درخواست‌ها
        AdProposal.objects.filter(
            ad=ad,
            status='pending'
        ).exclude(id=proposal.id).update(status='rejected')
        
        return Response({
            'message': 'درخواست پذیرفته شد و پیمانکار تخصیص داده شد',
            'ad': AdSerializer(ad).data,
            'proposal': AdProposalSerializer(proposal).data
        })


class RejectProposalView(APIView):
    """رد کردن درخواست - فقط صاحب آگهی"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            proposal = AdProposal.objects.get(pk=pk)
        except AdProposal.DoesNotExist:
            return Response(
                {'error': 'درخواست پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # فقط صاحب آگهی می‌تونه رد کنه
        if proposal.ad.creator != request.user:
            return Response(
                {'error': 'شما اجازه رد این درخواست را ندارید'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if proposal.status != 'pending':
            return Response(
                {'error': 'فقط درخواست‌های در انتظار قابل رد هستند'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        proposal.status = 'rejected'
        proposal.save()
        
        return Response({
            'message': 'درخواست رد شد',
            'proposal': AdProposalSerializer(proposal).data
        })
        

# این View ها رو به فایل ads/views.py اضافه کن:

class MarkAsCompletedByContractorView(APIView):
    """اعلام پایان کار توسط پیمانکار - تغییر وضعیت به 'در انتظار تایید'"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response({'error': 'آگهی پیدا نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # فقط پیمانکار تخصیص داده شده می‌تونه اعلام کنه
        if ad.contractor != request.user:
            return Response(
                {'error': 'فقط پیمانکار تخصیص داده شده می‌تواند پایان کار را اعلام کند'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک کنیم که وضعیت 'تخصیص شده' باشه
        if not ad.can_mark_as_done_by_contractor():
            return Response(
                {'error': f'نمی‌توان آگهی با وضعیت {ad.get_status_display()} را به عنوان تکمیل شده اعلام کرد'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # تغییر وضعیت به 'در انتظار تایید'
        ad.status = 'pending_confirmation'
        ad.work_completed_at = timezone.now()
        ad.save()
        
        return Response({
            'message': 'پایان کار با موفقیت اعلام شد. در انتظار تایید مشتری است.',
            'ad': AdSerializer(ad).data
        })


class ConfirmCompletionByCustomerView(APIView):
    """تایید پایان کار توسط مشتری - تغییر وضعیت به 'انجام شده'"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response({'error': 'آگهی پیدا نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # فقط صاحب آگهی (مشتری) می‌تونه تایید کنه
        if ad.creator != request.user and request.user.role != 'admin':
            return Response(
                {'error': 'فقط صاحب آگهی می‌تواند پایان کار را تایید کند'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک کنیم که وضعیت 'در انتظار تایید' باشه
        if not ad.can_confirm_completion():
            return Response(
                {'error': f'نمی‌توان آگهی با وضعیت {ad.get_status_display()} را تایید کرد. ابتدا باید پیمانکار پایان کار را اعلام کند.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # تغییر وضعیت به 'انجام شده'
        ad.status = 'done'
        ad.work_confirmed_at = timezone.now()
        ad.save()
        
        return Response({
            'message': 'پایان کار با موفقیت تایید شد. اکنون می‌توانید نظر خود را ثبت کنید.',
            'ad': AdSerializer(ad).data
        })


class RejectCompletionByCustomerView(APIView):
    """رد اعلام پایان کار توسط مشتری - برگشت به وضعیت 'تخصیص شده'"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response({'error': 'آگهی پیدا نشد'}, status=status.HTTP_404_NOT_FOUND)
        
        # فقط صاحب آگهی می‌تونه رد کنه
        if ad.creator != request.user and request.user.role != 'admin':
            return Response(
                {'error': 'فقط صاحب آگهی می‌تواند اعلام پایان کار را رد کند'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک کنیم که وضعیت 'در انتظار تایید' باشه
        if ad.status != 'pending_confirmation':
            return Response(
                {'error': 'فقط آگهی‌های در انتظار تایید قابل رد هستند'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # دلیل رد (اختیاری)
        rejection_reason = request.data.get('reason', '')
        
        # برگشت به وضعیت 'تخصیص شده'
        ad.status = 'assigned'
        ad.work_completed_at = None
        ad.save()
        
        return Response({
            'message': 'اعلام پایان کار رد شد. آگهی به وضعیت تخصیص شده برگشت.',
            'reason': rejection_reason,
            'ad': AdSerializer(ad).data
        })
        
        
class SetAdScheduleView(APIView):
    """تنظیم زمان‌بندی اجرای آگهی توسط پیمانکار"""
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="تنظیم زمان‌بندی آگهی",
        description="""
        پیمانکار می‌تواند برای آگهی تخصیص داده شده به خود، زمان و مکان انجام کار را تعیین کند.
        
        **نکات مهم:**
        - فقط پیمانکار تخصیص داده شده می‌تواند زمان‌بندی کند
        - زمان‌ها نباید با سایر آگهی‌های پیمانکار تداخل داشته باشد
        - حداقل مدت زمان: 15 دقیقه
        - حداکثر مدت زمان: 24 ساعت (1440 دقیقه)
        """,
        request=SetScheduleSerializer,
        responses={
            200: OpenApiTypes.OBJECT,
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
        },
        examples=[
            OpenApiExample(
                'درخواست موفق',
                value={
                    'execution_time': '2025-12-30 10:00:00',
                    'duration_minutes': 120,
                    'execution_location': 'تهران، خیابان ولیعصر'
                },
                request_only=True,
            ),
        ]
    )
    def post(self, request, pk):
        try:
            ad = Ad.objects.get(pk=pk)
        except Ad.DoesNotExist:
            return Response(
                {'error': 'آگهی پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # فقط پیمانکار تخصیص داده شده می‌تونه زمان‌بندی کنه
        if ad.contractor != request.user:
            return Response(
                {'error': 'فقط پیمانکار تخصیص داده شده می‌تواند زمان‌بندی تنظیم کند'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # چک وضعیت آگهی
        if not ad.can_set_schedule():
            return Response(
                {'error': f'نمی‌توان برای آگهی با وضعیت {ad.get_status_display()} زمان‌بندی تنظیم کرد'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = SetScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        execution_time = serializer.validated_data['execution_time']
        duration_minutes = serializer.validated_data['duration_minutes']
        execution_location = serializer.validated_data.get('execution_location', '')
        
        # تنظیم زمان‌بندی
        try:
            ad.set_execution_schedule(execution_time, duration_minutes)
            if execution_location:
                ad.execution_location = execution_location
                ad.save()
            
            return Response({
                'message': 'زمان‌بندی با موفقیت تنظیم شد',
                'ad': AdSerializer(ad).data,
                'schedule': {
                    'start_time': ad.execution_time,
                    'end_time': ad.execution_end_time,
                    'duration_minutes': ad.execution_duration,
                    'location': ad.execution_location,
                }
            })
        
        except DjangoValidationError as e:
            return Response(
                {'error': str(e.message)},
                status=status.HTTP_400_BAD_REQUEST
            )

class ContractorDailyScheduleView(APIView):
    """
    برنامه روزانه پیمانکار
    
    Query params:
    - date: تاریخ مورد نظر (YYYY-MM-DD) - پیش‌فرض: امروز
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="مشاهده برنامه روزانه",
        description="""
        نمایش برنامه کاری یک روز مشخص برای پیمانکار.
        
        **قابلیت‌ها:**
        - نمایش تمام کارهای روز به ترتیب زمان
        - محاسبه مجموع زمان کارها
        - نمایش بازه‌های زمانی آزاد
        """,
        parameters=[
            OpenApiParameter(
                name='date',
                type=OpenApiTypes.DATE,
                location=OpenApiParameter.QUERY,
                description='تاریخ مورد نظر (YYYY-MM-DD). اگر خالی باشد، امروز نمایش داده می‌شود',
                required=False,
            ),
        ],
        responses={
            200: OpenApiTypes.OBJECT,
        },
    )
    def get(self, request, contractor_id=None):
        # اگه contractor_id نباشه، برنامه خود کاربر رو نشون می‌ده
        if contractor_id:
            # همه می‌تونن برنامه پیمانکارها رو ببینن
            contractor = get_object_or_404(User, id=contractor_id, role='provider')
        else:
            # برنامه خودم
            if request.user.role != 'provider':
                return Response(
                    {'error': 'فقط پیمانکاران برنامه روزانه دارند'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            contractor = request.user
        
        # دریافت تاریخ از query params
        date_str = request.query_params.get('date')
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response(
                    {'error': 'فرمت تاریخ نامعتبر است. از فرمت YYYY-MM-DD استفاده کنید'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            target_date = timezone.now().date()
        
        # شروع و پایان روز
        start_of_day = timezone.make_aware(
            datetime.combine(target_date, time.min)
        )
        end_of_day = timezone.make_aware(
            datetime.combine(target_date, time.max)
        )
        
        # آگهی‌های زمان‌بندی شده در این روز
        tasks = Ad.objects.filter(
            contractor=contractor,
            status__in=['assigned', 'pending_confirmation'],
            execution_time__gte=start_of_day,
            execution_time__lte=end_of_day
        ).order_by('execution_time')
        
        # محاسبه مجموع زمان
        total_duration = sum([t.execution_duration or 0 for t in tasks])
        
        # نام روز به فارسی
        day_names = {
            0: 'دوشنبه',
            1: 'سه‌شنبه',
            2: 'چهارشنبه',
            3: 'پنج‌شنبه',
            4: 'جمعه',
            5: 'شنبه',
            6: 'یکشنبه',
        }
        day_name = day_names.get(target_date.weekday(), '')
        
        return Response({
            'contractor': {
                'id': contractor.id,
                'username': contractor.username,
                'full_name': f"{contractor.first_name} {contractor.last_name}".strip() or contractor.username,
            },
            'date': target_date,
            'day_name': day_name,
            'total_tasks': tasks.count(),
            'total_duration_minutes': total_duration,
            'total_duration_display': self._format_duration(total_duration),
            'tasks': DailyScheduleItemSerializer(tasks, many=True).data,
            'free_slots': self._calculate_free_slots(tasks, start_of_day, end_of_day),
        })
    
    def _format_duration(self, minutes):
        """فرمت کردن مدت زمان"""
        if not minutes:
            return "0 دقیقه"
        
        hours = minutes // 60
        mins = minutes % 60
        
        if hours > 0 and mins > 0:
            return f"{hours} ساعت و {mins} دقیقه"
        elif hours > 0:
            return f"{hours} ساعت"
        else:
            return f"{mins} دقیقه"
    
    def _calculate_free_slots(self, tasks, start_of_day, end_of_day):
        """محاسبه بازه‌های زمانی آزاد"""
        if not tasks:
            return [{
                'start': start_of_day.strftime('%H:%M'),
                'end': end_of_day.strftime('%H:%M'),
            }]
        
        free_slots = []
        current_time = start_of_day
        
        for task in tasks:
            if current_time < task.execution_time:
                free_slots.append({
                    'start': current_time.strftime('%H:%M'),
                    'end': task.execution_time.strftime('%H:%M'),
                })
            current_time = task.execution_end_time
        
        # بازه آخر روز
        if current_time < end_of_day:
            free_slots.append({
                'start': current_time.strftime('%H:%M'),
                'end': end_of_day.strftime('%H:%M'),
            })
        
        return free_slots

class ContractorDailyScheduleView(APIView):
    """
    برنامه روزانه پیمانکار
    
    Query params:
    - date: تاریخ مورد نظر (YYYY-MM-DD) - پیش‌فرض: امروز
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request, contractor_id=None):
        # اگه contractor_id نباشه، برنامه خود کاربر رو نشون می‌ده
        if contractor_id:
            # همه می‌تونن برنامه پیمانکارها رو ببینن
            contractor = get_object_or_404(User, id=contractor_id, role='provider')
        else:
            # برنامه خودم
            if request.user.role != 'provider':
                return Response(
                    {'error': 'فقط پیمانکاران برنامه روزانه دارند'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            contractor = request.user
        
        # دریافت تاریخ از query params
        date_str = request.query_params.get('date')
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response(
                    {'error': 'فرمت تاریخ نامعتبر است. از فرمت YYYY-MM-DD استفاده کنید'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            target_date = timezone.now().date()
        
        # شروع و پایان روز
        start_of_day = timezone.make_aware(
            datetime.combine(target_date, time.min)
        )
        end_of_day = timezone.make_aware(
            datetime.combine(target_date, time.max)
        )
        
        # آگهی‌های زمان‌بندی شده در این روز
        tasks = Ad.objects.filter(
            contractor=contractor,
            status__in=['assigned', 'pending_confirmation'],
            execution_time__gte=start_of_day,
            execution_time__lte=end_of_day
        ).order_by('execution_time')
        
        # محاسبه مجموع زمان
        total_duration = sum([t.execution_duration or 0 for t in tasks])
        
        # نام روز به فارسی
        day_names = {
            0: 'دوشنبه',
            1: 'سه‌شنبه',
            2: 'چهارشنبه',
            3: 'پنج‌شنبه',
            4: 'جمعه',
            5: 'شنبه',
            6: 'یکشنبه',
        }
        day_name = day_names.get(target_date.weekday(), '')
        
        return Response({
            'contractor': {
                'id': contractor.id,
                'username': contractor.username,
                'full_name': f"{contractor.first_name} {contractor.last_name}".strip() or contractor.username,
            },
            'date': target_date,
            'day_name': day_name,
            'total_tasks': tasks.count(),
            'total_duration_minutes': total_duration,
            'total_duration_display': self._format_duration(total_duration),
            'tasks': DailyScheduleItemSerializer(tasks, many=True).data,
            'free_slots': self._calculate_free_slots(tasks, start_of_day, end_of_day),
        })
    
    def _format_duration(self, minutes):
        """فرمت کردن مدت زمان"""
        if not minutes:
            return "0 دقیقه"
        
        hours = minutes // 60
        mins = minutes % 60
        
        if hours > 0 and mins > 0:
            return f"{hours} ساعت و {mins} دقیقه"
        elif hours > 0:
            return f"{hours} ساعت"
        else:
            return f"{mins} دقیقه"
    
    def _calculate_free_slots(self, tasks, start_of_day, end_of_day):
        """محاسبه بازه‌های زمانی آزاد"""
        if not tasks:
            return [{
                'start': start_of_day.strftime('%H:%M'),
                'end': end_of_day.strftime('%H:%M'),
            }]
        
        free_slots = []
        current_time = start_of_day
        
        for task in tasks:
            if current_time < task.execution_time:
                free_slots.append({
                    'start': current_time.strftime('%H:%M'),
                    'end': task.execution_time.strftime('%H:%M'),
                })
            current_time = task.execution_end_time
        
        # بازه آخر روز
        if current_time < end_of_day:
            free_slots.append({
                'start': current_time.strftime('%H:%M'),
                'end': end_of_day.strftime('%H:%M'),
            })
        
        return free_slots


class ContractorWeeklyScheduleView(APIView):
    """
    برنامه هفتگی پیمانکار
    
    Query params:
    - start_date: تاریخ شروع هفته (YYYY-MM-DD) - پیش‌فرض: ابتدای هفته جاری
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request, contractor_id=None):
        if contractor_id:
            contractor = get_object_or_404(User, id=contractor_id, role='provider')
        else:
            if request.user.role != 'provider':
                return Response(
                    {'error': 'فقط پیمانکاران برنامه هفتگی دارند'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            contractor = request.user
        
        # دریافت تاریخ شروع هفته
        start_date_str = request.query_params.get('start_date')
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response(
                    {'error': 'فرمت تاریخ نامعتبر است'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            # ابتدای هفته جاری (شنبه)
            today = timezone.now().date()
            start_date = today - timedelta(days=today.weekday())
        
        # 7 روز آینده
        weekly_schedule = []
        day_names = ['دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنج‌شنبه', 'جمعه', 'شنبه', 'یکشنبه']
        
        for i in range(7):
            current_date = start_date + timedelta(days=i)
            start_of_day = timezone.make_aware(
                datetime.combine(current_date, time.min)
            )
            end_of_day = timezone.make_aware(
                datetime.combine(current_date, time.max)
            )
            
            tasks = Ad.objects.filter(
                contractor=contractor,
                status__in=['assigned', 'pending_confirmation'],
                execution_time__gte=start_of_day,
                execution_time__lte=end_of_day
            ).order_by('execution_time')
            
            total_duration = sum([t.execution_duration or 0 for t in tasks])
            
            weekly_schedule.append({
                'date': current_date,
                'day_name': day_names[current_date.weekday()],
                'total_tasks': tasks.count(),
                'total_duration': total_duration,
                'tasks': DailyScheduleItemSerializer(tasks, many=True).data,
            })
        
        return Response({
            'contractor': {
                'id': contractor.id,
                'username': contractor.username,
            },
            'start_date': start_date,
            'end_date': start_date + timedelta(days=6),
            'weekly_schedule': weekly_schedule,
        })


class CheckTimeConflictView(APIView):
    """چک کردن تداخل زمانی قبل از تنظیم زمان‌بندی"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        ad_id = request.data.get('ad_id')
        execution_time = request.data.get('execution_time')
        duration_minutes = request.data.get('duration_minutes')
        
        if not all([ad_id, execution_time, duration_minutes]):
            return Response(
                {'error': 'همه فیلدها الزامی هستند'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            ad = Ad.objects.get(pk=ad_id)
        except Ad.DoesNotExist:
            return Response(
                {'error': 'آگهی پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if ad.contractor != request.user:
            return Response(
                {'error': 'این آگهی به شما تخصیص داده نشده'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Parse زمان
        try:
            start_time = datetime.fromisoformat(execution_time.replace('Z', '+00:00'))
            if timezone.is_naive(start_time):
                start_time = timezone.make_aware(start_time)
        except (ValueError, AttributeError):
            return Response(
                {'error': 'فرمت زمان نامعتبر است'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        end_time = start_time + timedelta(minutes=int(duration_minutes))
        
        # چک تداخل
        has_conflict, conflicting_ad = ad.check_time_conflict(start_time, end_time)
        
        if has_conflict:
            return Response({
                'has_conflict': True,
                'message': 'این زمان با آگهی دیگری تداخل دارد',
                'conflicting_ad': {
                    'id': conflicting_ad.id,
                    'title': conflicting_ad.title,
                    'start_time': conflicting_ad.execution_time,
                    'end_time': conflicting_ad.execution_end_time,
                }
            })
        
        return Response({
            'has_conflict': False,
            'message': 'این زمان برای تنظیم زمان‌بندی مناسب است',
        })