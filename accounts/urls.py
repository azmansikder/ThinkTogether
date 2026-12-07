from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.signup_view, name='signup'),
    path('explore/', views.public_research, name='public_research'),
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('password-reset/', views.password_reset_view, name='password_reset'),
    path('password-reset/done/', views.password_reset_done_view, name='password_reset_done'),
    path('password-reset/confirm/', views.password_reset_confirm_view, name='password_reset_confirm'),
    path('password-reset/complete/', views.password_reset_complete_view, name='password_reset_complete'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('notifications/', views.notifications_page, name='notifications'),
    path('notifications/read-all/', views.mark_all_notifications_read, name='mark_all_notifications_read'),
    path('notifications/unread-count/', views.unread_notification_count, name='unread_notification_count'),
    path('notifications/<int:pk>/open/', views.open_notification, name='open_notification'),
]
