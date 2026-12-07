import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import login, logout, authenticate
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.utils.http import url_has_allowed_host_and_scheme
from .forms import (
    SignUpForm,
    LoginForm,
    PasswordResetRequestForm,
    PasswordResetCodeForm,
    ProfileUpdateForm,
)
from .models import CustomUser, Notification, PasswordResetCode
from .billing import upload_fits_plan
from researchpanel.models import ResearchPost
from studentpanel.models import Message, Project


logger = logging.getLogger(__name__)


def signup_view(request):
    if request.user.is_authenticated:
        return redirect_by_role(request.user)
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome, {user.first_name}! Account created successfully.')
            return redirect_by_role(user)
    else:
        role = request.GET.get('role')
        initial = {'role': role} if role in dict(CustomUser.ROLE_CHOICES) else None
        form = SignUpForm(initial=initial)
    return render(request, 'accounts/signup.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect_by_role(request.user)
    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f'Welcome back, {user.first_name}!')
            return redirect_by_role(user)
        else:
            messages.error(request, 'Invalid email or password.')
    else:
        form = LoginForm()
    return render(request, 'accounts/login.html', {'form': form})


def password_reset_view(request):
    if request.user.is_authenticated:
        return redirect_by_role(request.user)
    form = PasswordResetRequestForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip()
        user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            now = timezone.now()
            reset_code = PasswordResetCode.objects.filter(user=user).first()
            can_resend = (
                reset_code is None
                or now - reset_code.created_at >= timedelta(minutes=1)
            )
            if can_resend:
                code = f'{secrets.randbelow(1_000_000):06d}'
                PasswordResetCode.objects.update_or_create(
                    user=user,
                    defaults={
                        'code_hash': make_password(code),
                        'created_at': now,
                        'failed_attempts': 0,
                    },
                )
                try:
                    send_mail(
                        'Your Think Together password reset code',
                        f'Your password reset code is {code}. It expires in 10 minutes. '
                        'If you did not request this, you can ignore this email.',
                        settings.DEFAULT_FROM_EMAIL,
                        [user.email],
                        fail_silently=False,
                    )
                except Exception:
                    # Remove the code that could not be delivered so the user can request a fresh one at once.
                    PasswordResetCode.objects.filter(user=user).delete()
                    logger.exception('Password reset email could not be sent to %s', user.email)
                    messages.error(
                        request,
                        'We could not send the verification email right now. '
                        'Please try again in a few minutes or contact the site administrator.',
                    )
                    return render(request, 'accounts/password_reset_form.html', {'form': form})
        return redirect('accounts:password_reset_done')
    return render(request, 'accounts/password_reset_form.html', {'form': form})


def password_reset_confirm_view(request):
    if request.user.is_authenticated:
        return redirect_by_role(request.user)
    form = PasswordResetCodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
        reset_code = PasswordResetCode.objects.filter(user=user).first() if user else None
        is_expired = reset_code and timezone.now() - reset_code.created_at >= timedelta(minutes=10)
        if not reset_code or is_expired or reset_code.failed_attempts >= 5:
            if reset_code:
                reset_code.delete()
            form.add_error('code', 'That code is invalid or expired. Request a new code.')
        elif not check_password(form.cleaned_data['code'], reset_code.code_hash):
            reset_code.failed_attempts += 1
            if reset_code.failed_attempts >= 5:
                reset_code.delete()
            else:
                reset_code.save(update_fields=['failed_attempts'])
            form.add_error('code', 'That code is invalid or expired. Request a new code.')
        else:
            try:
                validate_password(form.cleaned_data['new_password1'], user)
            except ValidationError as error:
                form.add_error('new_password1', error)
            else:
                user.set_password(form.cleaned_data['new_password1'])
                user.save(update_fields=['password'])
                reset_code.delete()
                return redirect('accounts:password_reset_complete')
    return render(request, 'accounts/password_reset_confirm.html', {'form': form})


def password_reset_done_view(request):
    return render(
        request,
        'accounts/password_reset_done.html',
        {'email_backend': settings.EMAIL_BACKEND},
    )


def password_reset_complete_view(request):
    return render(request, 'accounts/password_reset_complete.html')


@login_required
@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('accounts:login')


@login_required
def profile_view(request):
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            profile_picture = form.cleaned_data.get('profile_picture')
            if (
                profile_picture
                and 'profile_picture' in form.changed_data
                and not upload_fits_plan(request.user, profile_picture, request.user.profile_picture)
            ):
                form.add_error('profile_picture', 'This image exceeds the storage available on your current plan.')
            if not form.errors:
                form.save()
                messages.success(request, 'Profile updated successfully.')
                return redirect('accounts:profile')
    else:
        form = ProfileUpdateForm(instance=request.user)
    return render(request, 'accounts/profile.html', {'form': form})


def redirect_by_role(user):
    if user.role == 'researcher':
        return redirect('researchpanel:dashboard')
    return redirect('studentpanel:dashboard')


def landing_page(request):
    context = {
        'researcher_count': CustomUser.objects.filter(role='researcher', is_active=True).count(),
        'published_count': ResearchPost.objects.filter(status='published').count(),
        'active_project_count': Project.objects.filter(status='ongoing').count(),
        'latest_research': ResearchPost.objects.filter(status='published').select_related('researcher')[:3],
    }
    return render(request, 'base/landing.html', context)


def public_research(request):
    query = request.GET.get('q', '').strip()
    results = ResearchPost.objects.filter(status='published').select_related('researcher')
    if query:
        results = results.filter(
            Q(title__icontains=query) |
            Q(abstract__icontains=query) |
            Q(field__icontains=query) |
            Q(tags__icontains=query)
        )
    return render(request, 'base/public_research.html', {'results': results, 'query': query})


@login_required
def notifications_page(request):
    status_filter = request.GET.get('status', 'all')
    notifications = Notification.objects.filter(recipient=request.user).select_related('sender')
    if status_filter == 'unread':
        notifications = notifications.filter(is_read=False)
    elif status_filter == 'read':
        notifications = notifications.filter(is_read=True)
    else:
        status_filter = 'all'
    return render(request, 'accounts/notifications.html', {
        'notifications_list': notifications,
        'status_filter': status_filter,
        'base_template': 'base/researcher_base.html' if request.user.role == 'researcher' else 'base/student_base.html',
    })


@login_required
@require_POST
def open_notification(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])

    target_url = notification.target_url or reverse('accounts:notifications')
    if not url_has_allowed_host_and_scheme(
        target_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        target_url = reverse('accounts:notifications')
    return redirect(target_url)


@login_required
@require_POST
def mark_all_notifications_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    next_url = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('accounts:notifications')


@login_required
@require_GET
def unread_notification_count(request):
    count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return JsonResponse({'unread_count': count})


def permission_denied(request, exception=None):
    return render(request, '403.html', status=403)


def page_not_found(request, exception=None):
    return render(request, '404.html', status=404)


def server_error(request):
    return render(request, '500.html', status=500)
