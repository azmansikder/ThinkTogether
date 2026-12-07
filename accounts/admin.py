from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    BillingTransaction,
    CustomUser,
    InstitutionalInquiry,
    Notification,
    Plan,
    Subscription,
)

@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'first_name', 'last_name', 'role', 'is_active', 'date_joined')
    list_filter = ('role', 'is_active', 'is_staff')
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('-date_joined',)
    fieldsets = UserAdmin.fieldsets + (
        ('Role & Profile', {'fields': ('role', 'bio', 'profile_picture')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Role & Profile', {'fields': ('role',)}),
    )


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'sender', 'notification_type', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'recipient__email', 'sender__email')
    readonly_fields = ('created_at',)


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'price_bdt', 'billing_interval', 'is_active')
    list_filter = ('billing_interval', 'is_active')
    search_fields = ('name', 'slug')


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('user', 'plan', 'status', 'current_period_end', 'cancel_at_period_end')
    list_filter = ('status', 'plan', 'cancel_at_period_end')
    search_fields = ('user__email', 'user__username')


@admin.register(BillingTransaction)
class BillingTransactionAdmin(admin.ModelAdmin):
    list_display = ('merchant_transaction_id', 'user', 'plan', 'amount_bdt', 'status', 'created_at')
    list_filter = ('status', 'plan', 'created_at')
    search_fields = ('merchant_transaction_id', 'gateway_transaction_id', 'user__email')
    readonly_fields = ('created_at', 'paid_at')


@admin.register(InstitutionalInquiry)
class InstitutionalInquiryAdmin(admin.ModelAdmin):
    list_display = ('institution_name', 'contact_email', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('institution_name', 'contact_email', 'user__email')
    readonly_fields = ('created_at',)
