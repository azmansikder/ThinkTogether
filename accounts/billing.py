from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Plan, Subscription


def get_subscription(user):
    free_plan = Plan.objects.get(slug='free', is_active=True)
    subscription, _ = Subscription.objects.get_or_create(
        user=user,
        defaults={'plan': free_plan, 'status': Subscription.Status.ACTIVE},
    )
    if (
        subscription.plan_id != free_plan.pk
        and subscription.current_period_end
        and subscription.current_period_end <= timezone.now()
    ):
        subscription.plan = free_plan
        subscription.status = Subscription.Status.EXPIRED
        subscription.current_period_end = None
        subscription.cancel_at_period_end = False
        subscription.save(update_fields=(
            'plan',
            'status',
            'current_period_end',
            'cancel_at_period_end',
            'updated_at',
        ))
    return subscription


def get_storage_used_bytes(user):
    size = 0
    profile_picture = user.profile_picture
    if profile_picture and profile_picture.name:
        size += profile_picture.size

    if user.role == 'researcher':
        from researchpanel.models import ResearchPost

        for attachment in ResearchPost.objects.filter(
            researcher=user,
        ).exclude(attachment='').values_list('attachment', flat=True):
            size += ResearchPost._meta.get_field('attachment').storage.size(attachment)
    return size


def get_storage_stats(user, plan=None):
    plan = plan or get_subscription(user).plan
    used = get_storage_used_bytes(user)
    limit = plan.storage_limit_bytes
    return {
        'storage_used_mb': used / (1024 * 1024),
        'storage_limit_mb': limit / (1024 * 1024) if limit is not None else None,
        'storage_percent': min(100, used * 100 / limit) if limit else 0,
        'storage_unlimited': limit is None,
    }


def upload_fits_plan(user, upload, replacing_file=None):
    limit = get_subscription(user).plan.storage_limit_bytes
    if limit is None:
        return True

    used = get_storage_used_bytes(user)
    replacing_size = replacing_file.size if replacing_file and replacing_file.name else 0
    return used - replacing_size + upload.size <= limit


def active_content_count(user):
    if user.role == 'student':
        from studentpanel.models import Project

        return Project.objects.filter(student=user, status='ongoing').count()

    from researchpanel.models import ResearchPost

    return ResearchPost.objects.filter(researcher=user).exclude(status='archived').count()


def can_create_active_content(user):
    maximum = get_subscription(user).plan.max_active_content
    return maximum is None or active_content_count(user) < maximum


@transaction.atomic
def activate_paid_subscription(billing_transaction, validation):
    from .models import BillingTransaction

    locked_transaction = BillingTransaction.objects.select_for_update().get(
        pk=billing_transaction.pk,
    )
    if locked_transaction.status == BillingTransaction.Status.PAID:
        return True
    if locked_transaction.status != BillingTransaction.Status.PENDING:
        return False

    subscription = get_subscription(locked_transaction.user)
    now = timezone.now()
    period_start = now
    if (
        subscription.plan_id == locked_transaction.plan_id
        and subscription.current_period_end
        and subscription.current_period_end > now
    ):
        period_start = subscription.current_period_end

    subscription.plan = locked_transaction.plan
    subscription.status = Subscription.Status.ACTIVE
    subscription.started_at = now
    subscription.current_period_end = period_start + timedelta(days=30)
    subscription.cancel_at_period_end = False
    subscription.save()

    locked_transaction.status = BillingTransaction.Status.PAID
    locked_transaction.gateway_validation_id = str(validation.get('val_id', ''))[:100]
    locked_transaction.gateway_transaction_id = str(validation.get('bank_tran_id', ''))[:100]
    locked_transaction.payment_method = str(validation.get('card_type', ''))[:40]
    locked_transaction.paid_at = now
    locked_transaction.save(update_fields=(
        'status',
        'gateway_validation_id',
        'gateway_transaction_id',
        'payment_method',
        'paid_at',
    ))
    return True
