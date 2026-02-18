from django.urls import path
from .views import (
    AdListCreateView, 
    AdDetailView, 
    MyAdsListView,
    AssignedAdsListView,
    OpenAdsListView,
    AssignContractorView,
    MarkAsCompletedByContractorView,
    ConfirmCompletionByCustomerView,
    RejectCompletionByCustomerView,
    CancelAdView,
    CommentListCreateView,
    AllCommentsListView,  # جدید
    ContractorCommentsListView,  # جدید
    ContractorCommentsByRatingView,  # جدید
    ContractorRatingSummaryView,  # جدید
    AdProposalListCreateView,
    AdProposalDetailView,
    AdProposalsByAdView,
    CancelProposalView,
    AcceptProposalView,
    RejectProposalView,
    SetAdScheduleView,
    ContractorDailyScheduleView,
    ContractorWeeklyScheduleView,
    CheckTimeConflictView,
)

urlpatterns = [
    # آگهی‌ها
    path('', AdListCreateView.as_view(), name='ad-list-create'),
    path('my-ads/', MyAdsListView.as_view(), name='my-ads'),
    path('assigned-ads/', AssignedAdsListView.as_view(), name='assigned-ads'),
    path('open-ads/', OpenAdsListView.as_view(), name='open-ads'),
    path('<int:pk>/', AdDetailView.as_view(), name='ad-detail'),
    path('<int:pk>/assign-contractor/', AssignContractorView.as_view(), name='assign-contractor'),
    
    # سیستم تایید دو مرحله‌ای
    path('<int:pk>/mark-as-completed/', MarkAsCompletedByContractorView.as_view(), name='mark-as-completed'),
    path('<int:pk>/confirm-completion/', ConfirmCompletionByCustomerView.as_view(), name='confirm-completion'),
    path('<int:pk>/reject-completion/', RejectCompletionByCustomerView.as_view(), name='reject-completion'),
    
    path('<int:pk>/cancel/', CancelAdView.as_view(), name='cancel-ad'),
    
    # نظرات و امتیازات
    path('<int:ad_pk>/comments/', CommentListCreateView.as_view(), name='ad-comments'),
    path('comments/', AllCommentsListView.as_view(), name='all-comments'),
    path('contractors/<int:contractor_id>/comments/', ContractorCommentsListView.as_view(), name='contractor-comments'),
    path('contractors/<int:contractor_id>/comments-by-rating/', ContractorCommentsByRatingView.as_view(), name='contractor-comments-by-rating'),
    path('contractors/<int:contractor_id>/rating-summary/', ContractorRatingSummaryView.as_view(), name='contractor-rating-summary'),
    
    # درخواست‌های اخذ کار
    path('proposals/', AdProposalListCreateView.as_view(), name='proposal-list-create'),
    path('proposals/<int:pk>/', AdProposalDetailView.as_view(), name='proposal-detail'),
    path('proposals/<int:pk>/cancel/', CancelProposalView.as_view(), name='cancel-proposal'),
    path('proposals/<int:pk>/accept/', AcceptProposalView.as_view(), name='accept-proposal'),
    path('proposals/<int:pk>/reject/', RejectProposalView.as_view(), name='reject-proposal'),
    path('<int:ad_pk>/proposals/', AdProposalsByAdView.as_view(), name='ad-proposals'),
    
    path('<int:pk>/set-schedule/', SetAdScheduleView.as_view(), name='set-ad-schedule'),
    path('my-schedule/daily/', ContractorDailyScheduleView.as_view(), name='my-daily-schedule'),
    path('my-schedule/weekly/', ContractorWeeklyScheduleView.as_view(), name='my-weekly-schedule'),
    path('contractors/<int:contractor_id>/schedule/daily/', ContractorDailyScheduleView.as_view(), name='contractor-daily-schedule'),
    path('contractors/<int:contractor_id>/schedule/weekly/', ContractorWeeklyScheduleView.as_view(), name='contractor-weekly-schedule'),
    path('check-time-conflict/', CheckTimeConflictView.as_view(), name='check-time-conflict'),
]