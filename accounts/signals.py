from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CustomUser, Plan, Subscription


@receiver(post_save, sender=CustomUser)
def create_free_subscription(sender, instance, created, **kwargs):
    if not created:
        return
    free_plan = Plan.objects.filter(slug='free', is_active=True).first()
    if free_plan:
        Subscription.objects.get_or_create(
            user=instance,
            defaults={'plan': free_plan, 'status': Subscription.Status.ACTIVE},
        )
