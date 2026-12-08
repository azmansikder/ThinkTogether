from functools import wraps
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.csrf import csrf_exempt
from .models import Project, SavedResearch, Message
from .forms import CollaborationRequestForm, ProjectForm, MessageForm
from researchpanel.models import ResearchPost, Collaboration
from accounts.forms import BillingDetailsForm, InstitutionalInquiryForm
from accounts.models import (
    BillingTransaction,
    CustomUser,
    InstitutionalInquiry,
    Notification,
    Plan,
    Subscription,
)
from accounts.services import create_notification
from accounts.billing import (
    activate_paid_subscription,
    can_create_active_content,
    get_storage_stats,
    get_subscription,
    upload_fits_plan,
)
from accounts.sslcommerz import (
    SSLCommerzError,
    SSLCommerzUnavailable,
    configuration_problems,
    create_payment_session,
    validate_payment,
)

# ==========================================
# 1. DECORATOR
# ==========================================
def student_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if request.user.role != 'student':
            messages.error(request, 'This page is available to student accounts only.')
            return redirect('researchpanel:dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper


# ==========================================
# 2. COLLABORATION VIEWS
# ==========================================
@student_required
def browse_researchers(request):
    researchers = CustomUser.objects.filter(role='researcher')
    return render(request, 'studentpanel/browse_researchers.html', {'researchers': researchers})

@student_required
def request_collaboration(request, researcher_id):
    researcher = get_object_or_404(CustomUser, pk=researcher_id, role='researcher')
    if request.method == 'POST':
        form = CollaborationRequestForm(request.POST)
        if form.is_valid():
            collaboration, created = Collaboration.objects.get_or_create(
                researcher=researcher,
                student=request.user,
                defaults={
                    'topic': form.cleaned_data['topic'],
                    'message': form.cleaned_data['message'],
                },
            )
            if created:
                create_notification(
                    recipient=researcher,
                    sender=request.user,
                    notification_type=Notification.Type.COLLAB_REQUEST,
                    title='New collaboration request',
                    message=f'{request.user.get_full_name()} wants to collaborate on {collaboration.topic}.',
                    target_url=reverse('researchpanel:collaborations'),
                )
                messages.success(request, f'Request sent to {researcher.first_name}!')
                return redirect('studentpanel:my_collaborations')
            messages.warning(request, f'You already have a {collaboration.get_status_display().lower()} request with this researcher.')
    else:
        form = CollaborationRequestForm()
    return render(request, 'studentpanel/request_collaboration.html', {'researcher': researcher, 'form': form})


@student_required
@require_POST
def request_research_collaboration(request, pk):
    post = get_object_or_404(ResearchPost, pk=pk, status='published')
    if post.researcher_id == request.user.pk:
        messages.error(request, 'You cannot request collaboration on your own research.')
        return redirect('public_research_detail', pk=post.pk)

    message = request.POST.get('message', '').strip()
    collaboration, created = Collaboration.objects.get_or_create(
        researcher=post.researcher,
        student=request.user,
        defaults={'topic': post.title, 'message': message},
    )
    if created:
        create_notification(
            recipient=post.researcher,
            sender=request.user,
            notification_type=Notification.Type.COLLAB_REQUEST,
            title='New collaboration request',
            message=f'{request.user.get_full_name()} requested collaboration on {post.title}.',
            target_url=reverse('researchpanel:collaborations'),
        )
        messages.success(request, 'Collaboration request sent!')
    else:
        messages.info(request, f'You already have a {collaboration.get_status_display().lower()} request with this researcher.')
    return redirect('public_research_detail', pk=post.pk)

@student_required
def my_collaborations(request):
    # Sothik query: Ekhane shudhu 'researcher' thakbe
    collabs = Collaboration.objects.filter(student=request.user).select_related('researcher')
    return render(request, 'studentpanel/my_collaborations.html', {'collabs': collabs})


# ==========================================
# 3. DASHBOARD & PROJECT VIEWS
# ==========================================
@student_required
def dashboard(request):
    projects = Project.objects.filter(student=request.user)[:5]
    recent_research = ResearchPost.objects.filter(status='published').select_related('researcher')[:6]
    saved_count = SavedResearch.objects.filter(student=request.user).count()
    context = {
        'projects': projects,
        'recent_research': recent_research,
        'saved_count': saved_count,
        'total_projects': Project.objects.filter(student=request.user).count(),
    }
    return render(request, 'studentpanel/dashboard.html', context)

@student_required
def my_projects(request):
    projects = Project.objects.filter(student=request.user)
    return render(request, 'studentpanel/my_projects.html', {'projects': projects})

@student_required
def create_project(request):
    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            if form.cleaned_data['status'] == 'ongoing' and not can_create_active_content(request.user):
                messages.warning(request, 'Your current plan allows one active project. Upgrade to Pro for unlimited projects.')
                return redirect('studentpanel:plans_billing')
            project = form.save(commit=False)
            project.student = request.user
            project.save()
            messages.success(request, 'Project created successfully!')
            return redirect('studentpanel:my_projects')
    else:
        form = ProjectForm()
    return render(request, 'studentpanel/create_project.html', {'form': form})

@student_required
def edit_project(request, pk):
    project = get_object_or_404(Project, pk=pk, student=request.user)
    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            if (
                project.status != 'ongoing'
                and form.cleaned_data['status'] == 'ongoing'
                and not can_create_active_content(request.user)
            ):
                messages.warning(request, 'Your current plan allows one active project. Upgrade to Pro for unlimited projects.')
                return redirect('studentpanel:plans_billing')
            form.save()
            messages.success(request, 'Project updated!')
            return redirect('studentpanel:my_projects')
    else:
        form = ProjectForm(instance=project)
    return render(request, 'studentpanel/create_project.html', {'form': form, 'edit': True})

@student_required
def delete_project(request, pk):
    project = get_object_or_404(Project, pk=pk, student=request.user)
    if request.method == 'POST':
        project.delete()
        messages.success(request, 'Project deleted.')
        return redirect('studentpanel:my_projects')
    return render(request, 'studentpanel/confirm_delete.html', {'project': project})


# ==========================================
# 4. RESEARCH POST VIEWS
# ==========================================
@student_required
def search_research(request):
    query = request.GET.get('q', '').strip()
    field = request.GET.get('field', '').strip()
    results = ResearchPost.objects.filter(status='published').select_related('researcher')
    if query:
        results = results.filter(
            Q(title__icontains=query) |
            Q(abstract__icontains=query) |
            Q(tags__icontains=query) |
            Q(field__icontains=query)
        )
    if field:
        results = results.filter(field__icontains=field)
    results = results.annotate(
        collaboration_status=Subquery(
            Collaboration.objects.filter(
                researcher_id=OuterRef('researcher_id'),
                student=request.user,
            ).values('status')[:1],
        ),
    )
    results = results.order_by('-created_at')
    return render(request, 'studentpanel/search_research.html', {'results': results, 'query': query, 'field': field})

@student_required
@require_POST
def save_research(request, pk):
    research = get_object_or_404(ResearchPost, pk=pk, status='published')
    _, created = SavedResearch.objects.get_or_create(student=request.user, research=research)
    if created:
        messages.success(request, 'Research saved!')
    else:
        messages.info(request, 'Already saved.')
    return redirect('studentpanel:search_research')

@student_required
def saved_research(request):
    saved = SavedResearch.objects.filter(student=request.user).select_related('research')
    return render(request, 'studentpanel/saved_research.html', {'saved': saved})


# ==========================================
# 5. MESSAGES & NOTIFICATIONS
# ==========================================
@student_required
def messages_view(request):
    query = request.GET.get('q', request.POST.get('q', '')).strip()
    selected_user_id = request.GET.get('user') or request.POST.get('user_id')
    selected_user = None
    form = MessageForm()

    if selected_user_id:
        selected_user = get_object_or_404(CustomUser, pk=selected_user_id, role='researcher')

    if request.method == 'POST' and selected_user:
        form = MessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.sender = request.user
            message.receiver = selected_user
            message.save()
            create_notification(
                recipient=selected_user,
                sender=request.user,
                notification_type=Notification.Type.MESSAGE,
                title='New message',
                message=message.content[:500],
                target_url=f"{reverse('researchpanel:messages')}?{urlencode({'user': request.user.pk})}",
            )
            return redirect(f'{request.path}?{urlencode({"user": selected_user.pk, "q": query})}')

    conversation = Message.objects.filter(
        Q(sender=request.user, receiver=selected_user) |
        Q(sender=selected_user, receiver=request.user)
    ).select_related('sender', 'receiver').order_by('created_at', 'pk') if selected_user else Message.objects.none()

    if selected_user:
        Message.objects.filter(sender=selected_user, receiver=request.user, is_read=False).update(is_read=True)
        Notification.objects.filter(
            recipient=request.user,
            sender=selected_user,
            notification_type=Notification.Type.MESSAGE,
            is_read=False,
        ).update(is_read=True)

    latest_message = Message.objects.filter(
        Q(sender=OuterRef('pk'), receiver=request.user) |
        Q(sender=request.user, receiver=OuterRef('pk'))
    ).order_by('-created_at', '-pk')
    unread_message = Message.objects.filter(sender=OuterRef('pk'), receiver=request.user, is_read=False)
    researchers = CustomUser.objects.filter(role='researcher').annotate(
        last_message_at=Subquery(latest_message.values('created_at')[:1]),
        last_message=Subquery(latest_message.values('content')[:1]),
        has_unread=Exists(unread_message),
    )
    if query:
        researchers = researchers.filter(
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query)
        )
    researchers = researchers.order_by(F('last_message_at').desc(nulls_last=True), 'first_name', 'last_name')

    context = {
        'researchers': researchers,
        'selected_user': selected_user,
        'conversation': conversation,
        'form': form,
        'query': query,
    }
    return render(request, 'studentpanel/messages.html', context)
@student_required
def notifications(request):
    return redirect('accounts:notifications')


@login_required
@require_http_methods(['GET', 'POST'])
def plans_billing(request):
    subscription = get_subscription(request.user)
    institution_form = InstitutionalInquiryForm(
        initial={'contact_email': request.user.email},
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'institutional-inquiry':
            institution_form = InstitutionalInquiryForm(request.POST)
            if institution_form.is_valid():
                InstitutionalInquiry.objects.create(
                    user=request.user,
                    **institution_form.cleaned_data,
                )
                messages.success(request, 'Your institutional inquiry has been sent to the team.')
                return redirect('studentpanel:plans_billing')
        elif action == 'cancel-renewal':
            if subscription.plan.slug == 'free':
                messages.info(request, 'Your account is already on the Free plan.')
            else:
                subscription.cancel_at_period_end = True
                subscription.save(update_fields=('cancel_at_period_end', 'updated_at'))
                messages.success(
                    request,
                    'Renewal has been turned off. Your Pro access remains active through the current billing period.',
                )
                return redirect('studentpanel:plans_billing')
        elif action == 'resume-renewal':
            subscription.cancel_at_period_end = False
            subscription.save(update_fields=('cancel_at_period_end', 'updated_at'))
            messages.success(request, 'Your Pro access will remain active through the current billing period.')
            return redirect('studentpanel:plans_billing')
        else:
            messages.error(request, 'Choose an available action.')

    storage_stats = get_storage_stats(request.user, subscription.plan)
    context = {
        'plans': Plan.objects.filter(is_active=True),
        'subscription': subscription,
        'transactions': BillingTransaction.objects.filter(user=request.user)[:10],
        'institution_form': institution_form,
        'base_template': (
            'base/researcher_base.html'
            if request.user.role == 'researcher'
            else 'base/student_base.html'
        ),
        **storage_stats,
    }
    return render(request, 'studentpanel/plans_billing.html', context)


@login_required
def billing_checkout(request, slug):
    plan = get_object_or_404(Plan, slug=slug, is_active=True, billing_interval='monthly')
    if plan.is_contact_sales:
        return redirect(f'{reverse("studentpanel:plans_billing")}#institution-inquiry')

    subscription = get_subscription(request.user)
    if subscription.plan_id == plan.pk and not subscription.cancel_at_period_end:
        messages.info(request, 'Your Pro plan is already active.')
        return redirect('studentpanel:plans_billing')

    initial = {
        'full_name': request.user.get_full_name() or request.user.email,
        'email': request.user.email,
    }
    problems = configuration_problems()
    form = BillingDetailsForm(request.POST or None, initial=initial if request.method == 'GET' else None)
    if request.method == 'POST' and form.is_valid():
        if problems:
            for problem in problems:
                form.add_error(None, problem)
        else:
            billing_transaction = BillingTransaction.objects.create(
                user=request.user,
                plan=plan,
                merchant_transaction_id=uuid4().hex[:30],
                amount_bdt=plan.price_bdt,
            )
            callback_base = settings.PAYMENT_CALLBACK_BASE_URL
            callback_urls = {
                name: f'{callback_base}{reverse(f"studentpanel:payment_{name}")}'
                for name in ('success', 'fail', 'cancel', 'ipn')
            }
            try:
                gateway_response = create_payment_session(
                    billing_transaction=billing_transaction,
                    details=form.cleaned_data,
                    callback_urls=callback_urls,
                )
            except SSLCommerzError as exc:
                billing_transaction.status = BillingTransaction.Status.FAILED
                billing_transaction.save(update_fields=('status',))
                messages.error(request, str(exc))
                return redirect('studentpanel:plans_billing')
            return redirect(gateway_response['GatewayPageURL'])

    return render(request, 'studentpanel/billing_checkout.html', {
        'form': form,
        'plan': plan,
        'payment_problems': problems,
        'sandbox': settings.SSLCOMMERZ_IS_SANDBOX,
        'base_template': (
            'base/researcher_base.html'
            if request.user.role == 'researcher'
            else 'base/student_base.html'
        ),
    })


def _activate_gateway_payment(merchant_transaction_id, validation_id):
    billing_transaction = BillingTransaction.objects.select_related(
        'plan',
        'user',
    ).filter(merchant_transaction_id=merchant_transaction_id).first()
    if not billing_transaction:
        raise BillingTransaction.DoesNotExist
    if billing_transaction.status == BillingTransaction.Status.PAID:
        return billing_transaction
    if billing_transaction.status != BillingTransaction.Status.PENDING:
        raise SSLCommerzError('This payment is no longer pending.')
    validation = validate_payment(
        validation_id=validation_id,
        merchant_transaction_id=billing_transaction.merchant_transaction_id,
        expected_amount=billing_transaction.amount_bdt,
    )
    if not activate_paid_subscription(billing_transaction, validation):
        raise SSLCommerzError('This payment could not be activated.')
    return billing_transaction


@csrf_exempt
@require_http_methods(['POST'])
def payment_success(request):
    merchant_transaction_id = request.POST.get('tran_id', '')
    validation_id = request.POST.get('val_id', '')
    if not merchant_transaction_id or not validation_id:
        messages.error(request, 'The payment gateway returned an incomplete confirmation.')
        return redirect('studentpanel:plans_billing')
    try:
        _activate_gateway_payment(merchant_transaction_id, validation_id)
    except BillingTransaction.DoesNotExist:
        messages.error(request, 'We could not find this payment transaction.')
    except SSLCommerzError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'Payment confirmed. Your Pro Researcher plan is active for 30 days.')
    return redirect('studentpanel:plans_billing')


def _close_pending_payment(request, status):
    merchant_transaction_id = request.POST.get('tran_id', '')
    if merchant_transaction_id:
        BillingTransaction.objects.filter(
            merchant_transaction_id=merchant_transaction_id,
            status=BillingTransaction.Status.PENDING,
        ).update(status=status)
    messages.info(
        request,
        'Payment was not completed. No subscription changes were made.',
    )
    return redirect('studentpanel:plans_billing')


@csrf_exempt
@require_http_methods(['POST'])
def payment_fail(request):
    return _close_pending_payment(request, BillingTransaction.Status.FAILED)


@csrf_exempt
@require_http_methods(['POST'])
def payment_cancel(request):
    return _close_pending_payment(request, BillingTransaction.Status.CANCELLED)


@csrf_exempt
@require_http_methods(['POST'])
def payment_ipn(request):
    merchant_transaction_id = request.POST.get('tran_id', '')
    validation_id = request.POST.get('val_id', '')
    if not merchant_transaction_id or not validation_id:
        return HttpResponse('Missing transaction validation details.', status=400)
    try:
        _activate_gateway_payment(merchant_transaction_id, validation_id)
    except BillingTransaction.DoesNotExist:
        return HttpResponse('Transaction not found.', status=404)
    except SSLCommerzUnavailable:
        return HttpResponse('Payment validation is temporarily unavailable.', status=503)
    except SSLCommerzError:
        return HttpResponse('Payment validation failed.', status=400)
    return HttpResponse('OK')