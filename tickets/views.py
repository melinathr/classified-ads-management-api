from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db.models import Avg, Count, Q, F
from django.db.models.functions import ExtractHour
from .models import Ticket
from .serializers import (
    TicketSerializer, 
    CreateTicketSerializer,
    RespondToTicketSerializer,
    TicketStatsSerializer
)
from .permissions import IsTicketOwnerOrSupport, IsSupportOrAdmin


class TicketListCreateView(generics.ListCreateAPIView):
    """لیست تیکت‌ها و ساخت تیکت جدید"""
    permission_classes = [IsAuthenticated]
    
    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CreateTicketSerializer
        return TicketSerializer
    
    def get_queryset(self):
        """پشتیبان و ادمین همه تیکت‌ها رو می‌بینن، بقیه فقط تیکت‌های خودشون"""
        user = self.request.user
        
        if user.role in ['admin', 'support']:
            queryset = Ticket.objects.all()
            
            # فیلتر بر اساس وضعیت
            status_filter = self.request.query_params.get('status', None)
            if status_filter:
                queryset = queryset.filter(status=status_filter)
            
            return queryset.order_by('-created_at')
        
        return Ticket.objects.filter(user=user).order_by('-created_at')
    
    def perform_create(self, serializer):
        """هنگام ساخت تیکت، user رو ست می‌کنیم"""
        serializer.save(user=self.request.user)


class TicketDetailView(generics.RetrieveUpdateDestroyAPIView):
    """جزئیات، ویرایش و حذف تیکت"""
    queryset = Ticket.objects.all()
    serializer_class = TicketSerializer
    permission_classes = [IsAuthenticated, IsTicketOwnerOrSupport]
    
    def update(self, request, *args, **kwargs):
        """
        کاربر عادی نمی‌تونه تیکت رو ویرایش کنه
        پشتیبان فقط می‌تونه پاسخ و وضعیت رو تغییر بده
        """
        ticket = self.get_object()
        
        # کاربر عادی نمی‌تونه تیکت رو ویرایش کنه
        if request.user.role not in ['admin', 'support']:
            return Response(
                {'error': 'شما نمی‌توانید تیکت را ویرایش کنید. برای تغییرات با پشتیبانی تماس بگیرید.'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # پشتیبان فقط می‌تونه response و status رو تغییر بده
        allowed_fields = ['response', 'status']
        filtered_data = {k: v for k, v in request.data.items() if k in allowed_fields}
        
        serializer = self.get_serializer(ticket, data=filtered_data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        
        return Response(serializer.data)
    
    def destroy(self, request, *args, **kwargs):
        """فقط ادمین می‌تونه حذف کنه"""
        if request.user.role != 'admin':
            return Response(
                {'error': 'شما اجازه حذف تیکت را ندارید'},
                status=status.HTTP_403_FORBIDDEN
            )
        return super().destroy(request, *args, **kwargs)


class MyTicketsListView(generics.ListAPIView):
    """لیست تیکت‌های خودم"""
    serializer_class = TicketSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        queryset = Ticket.objects.filter(user=self.request.user).order_by('-created_at')
        
        # فیلتر بر اساس وضعیت
        status_filter = self.request.query_params.get('status', None)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        return queryset


class RespondToTicketView(APIView):
    """پاسخ دادن به تیکت توسط پشتیبان"""
    permission_classes = [IsAuthenticated, IsSupportOrAdmin]
    
    def post(self, request, pk):
        try:
            ticket = Ticket.objects.get(pk=pk)
        except Ticket.DoesNotExist:
            return Response(
                {'error': 'تیکت پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # چک کنیم که قابل پاسخ باشه
        if not ticket.can_respond():
            return Response(
                {'error': 'این تیکت بسته شده و قابل پاسخ نیست'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = RespondToTicketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # اگه قبلاً پاسخ داده شده، به آن اضافه کن
        response_text = serializer.validated_data['response']
        if ticket.response:
            ticket.response += f"\n\n--- پاسخ جدید در {timezone.now().strftime('%Y-%m-%d %H:%M')} ---\n{response_text}"
        else:
            ticket.response = response_text
            ticket.responded_at = timezone.now()
            ticket.responder = request.user
        
        ticket.status = serializer.validated_data.get('status', 'in_progress')
        ticket.save()
        
        return Response({
            'message': 'پاسخ با موفقیت ثبت شد',
            'ticket': TicketSerializer(ticket).data
        })


class CloseTicketView(APIView):
    """بستن تیکت - فقط پشتیبان و ادمین"""
    permission_classes = [IsAuthenticated, IsSupportOrAdmin]
    
    def post(self, request, pk):
        try:
            ticket = Ticket.objects.get(pk=pk)
        except Ticket.DoesNotExist:
            return Response(
                {'error': 'تیکت پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if not ticket.can_close():
            return Response(
                {'error': 'این تیکت قبلاً بسته شده است'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        ticket.status = 'closed'
        ticket.save()
        
        return Response({
            'message': 'تیکت با موفقیت بسته شد',
            'ticket': TicketSerializer(ticket).data
        })


class ReopenTicketView(APIView):
    """بازکردن مجدد تیکت - فقط صاحب تیکت"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, pk):
        try:
            ticket = Ticket.objects.get(pk=pk)
        except Ticket.DoesNotExist:
            return Response(
                {'error': 'تیکت پیدا نشد'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # فقط صاحب تیکت می‌تونه دوباره بازش کنه
        if ticket.user != request.user:
            return Response(
                {'error': 'شما فقط می‌توانید تیکت‌های خود را بازکنید'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if ticket.status != 'closed':
            return Response(
                {'error': 'فقط تیکت‌های بسته شده قابل بازکردن هستند'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        ticket.status = 'open'
        ticket.save()
        
        return Response({
            'message': 'تیکت با موفقیت بازکردن شد',
            'ticket': TicketSerializer(ticket).data
        })


class TicketStatsView(APIView):
    """آمار کلی تیکت‌ها - فقط پشتیبان و ادمین"""
    permission_classes = [IsAuthenticated, IsSupportOrAdmin]
    
    def get(self, request):
        total = Ticket.objects.count()
        open_count = Ticket.objects.filter(status='open').count()
        in_progress_count = Ticket.objects.filter(status='in_progress').count()
        closed_count = Ticket.objects.filter(status='closed').count()
        
        # میانگین زمان پاسخ (به ساعت)
        tickets_with_response = Ticket.objects.filter(
            responded_at__isnull=False
        ).annotate(
            response_time=F('responded_at') - F('created_at')
        )
        
        avg_response_time = None
        if tickets_with_response.exists():
            total_seconds = sum([
                t.response_time.total_seconds() 
                for t in tickets_with_response
            ])
            avg_response_time = round(total_seconds / tickets_with_response.count() / 3600, 2)  # به ساعت
        
        stats = {
            'total': total,
            'open': open_count,
            'in_progress': in_progress_count,
            'closed': closed_count,
            'average_response_time': avg_response_time,  # به ساعت
        }
        
        serializer = TicketStatsSerializer(stats)
        return Response(serializer.data)