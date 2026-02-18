from django.urls import path
from .views import (
    TicketListCreateView, 
    TicketDetailView, 
    MyTicketsListView,
    RespondToTicketView,
    CloseTicketView,
    ReopenTicketView,
    TicketStatsView,
)

urlpatterns = [
    path('', TicketListCreateView.as_view(), name='ticket-list-create'),
    path('my-tickets/', MyTicketsListView.as_view(), name='my-tickets'),
    path('stats/', TicketStatsView.as_view(), name='ticket-stats'),
    path('<int:pk>/', TicketDetailView.as_view(), name='ticket-detail'),
    path('<int:pk>/respond/', RespondToTicketView.as_view(), name='respond-to-ticket'),
    path('<int:pk>/close/', CloseTicketView.as_view(), name='close-ticket'),
    path('<int:pk>/reopen/', ReopenTicketView.as_view(), name='reopen-ticket'),
]