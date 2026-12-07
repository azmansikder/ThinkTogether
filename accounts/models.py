from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class CustomUser(AbstractUser):
    ROLE_CHOICES = [
        ('student', 'Student'),
        ('researcher', 'Researcher'),
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='student')
    bio = models.TextField(blank=True)
    profile_picture = models.ImageField(upload_to='profiles/', blank=True, null=True)

    def __str__(self):
        return f"{self.get_full_name()} ({self.role})"

    def is_student(self):
        return self.role == 'student'

    def is_researcher(self):
        return self.role == 'researcher'


class Notification(models.Model):
    class Type(models.TextChoices):
        MESSAGE = 'MESSAGE', 'Message'
        COLLAB_REQUEST = 'COLLAB_REQUEST', 'Collaboration request'
        COLLAB_ACCEPTED = 'COLLAB_ACCEPTED', 'Collaboration accepted'
        COLLAB_REJECTED = 'COLLAB_REJECTED', 'Collaboration rejected'
        PROJECT_UPDATE = 'PROJECT_UPDATE', 'Project update'
        SYSTEM = 'SYSTEM', 'System'

    recipient = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    sender = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications',
    )
    notification_type = models.CharField(max_length=30, choices=Type.choices)
    title = models.CharField(max_length=150)
    message = models.TextField()
    target_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.recipient})'


class PasswordResetCode(models.Model):
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='password_reset_code',
    )
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    failed_attempts = models.PositiveSmallIntegerField(default=0)


class Plan(models.Model):
    class Interval(models.TextChoices):
        FOREVER = 'forever', 'Forever'
        MONTHLY = 'monthly', 'Monthly'
        CUSTOM = 'custom', 'Custom'

    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    description = models.CharField(max_length=255)
    price_bdt = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    billing_interval = models.CharField(max_length=20, choices=Interval.choices)
    storage_limit_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    max_active_content = models.PositiveSmallIntegerField(null=True, blank=True)
    features = models.JSONField(default=list, blank=True)
    is_contact_sales = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['price_bdt', 'name']

    def __str__(self):
        return self.name


class Subscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        EXPIRED = 'expired', 'Expired'
        CANCELLED = 'cancelled', 'Cancelled'

    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='subscription',
    )
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='subscriptions')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    started_at = models.DateTimeField(default=timezone.now)
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.user.email}: {self.plan.name}'


class BillingTransaction(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='billing_transactions',
    )
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='billing_transactions')
    merchant_transaction_id = models.CharField(max_length=40, unique=True)
    gateway_transaction_id = models.CharField(max_length=100, blank=True)
    gateway_validation_id = models.CharField(max_length=100, blank=True)
    amount_bdt = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    payment_method = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.merchant_transaction_id} ({self.status})'


class InstitutionalInquiry(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'New'
        CONTACTED = 'contacted', 'Contacted'
        CLOSED = 'closed', 'Closed'

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='institutional_inquiries',
    )
    institution_name = models.CharField(max_length=180)
    contact_email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.institution_name} ({self.status})'
