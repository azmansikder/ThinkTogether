from django.db.models import Count, Q

from studentpanel.models import Message
from .models import Notification


def notification_context(request):
    if not request.user.is_authenticated:
        return {
            'unread_notifications_count': 0,
            'recent_notifications': [],
            'unread_messages_count': 0,
        }

    notification_counts = Notification.objects.filter(recipient=request.user).aggregate(
        unread=Count('pk', filter=Q(is_read=False)),
    )
    return {
        'unread_notifications_count': notification_counts['unread'],
        'recent_notifications': Notification.objects.filter(
            recipient=request.user,
        ).select_related('sender')[:8],
        'unread_messages_count': Message.objects.filter(
            receiver=request.user,
            is_read=False,
        ).count(),
    }