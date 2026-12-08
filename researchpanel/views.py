from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_POST
from .models import ResearchPost, Collaboration
from .forms import ResearchPostForm
from studentpanel.forms import MessageForm
from studentpanel.models import Message
from accounts.models import CustomUser, Notification
from accounts.services import create_notification
from accounts.billing import can_create_active_content, get_subscription, upload_fits_plan

# ==========================================
# 1. DECORATOR
# ==========================================
def researcher_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if request.user.role != 'researcher':
            messages.error(request, 'This page is available to researcher accounts only.')
            return redirect('studentpanel:dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper


# ==========================================
# 2. DASHBOARD & RESEARCH CRUD VIEWS
# ==========================================
@researcher_required
def dashboard(request):
    posts = ResearchPost.objects.filter(researcher=request.user)
    advanced_analytics = get_subscription(request.user).plan.slug != 'free'
    total_views = sum(p.views_count for p in posts) if advanced_analytics else None
    pending_collabs = Collaboration.objects.filter(researcher=request.user, status='pending').count()
    recent_posts = posts.order_by('-created_at')[:5]
    
    context = {
        'total_posts': posts.count(),
        'published_posts': posts.filter(status='published').count(),
        'total_views': total_views,
        'pending_collabs': pending_collabs,
        'recent_posts': recent_posts,
        'advanced_analytics': advanced_analytics,
    }
    return render(request, 'researchpanel/dashboard.html', context)

@researcher_required
def my_research(request):
    posts = ResearchPost.objects.filter(researcher=request.user)
    return render(request, 'researchpanel/my_research.html', {'posts': posts})

@researcher_required
def create_research(request):
    if request.method == 'POST':
        form = ResearchPostForm(request.POST, request.FILES)
        if form.is_valid():
            if (
                form.cleaned_data['status'] != 'archived'
                and not can_create_active_content(request.user)
            ):
                messages.warning(request, 'Your Free plan allows one active research post. Upgrade to Pro for unlimited posts.')
                return redirect('studentpanel:plans_billing')
            attachment = form.cleaned_data.get('attachment')
            if attachment and 'attachment' in form.changed_data and not upload_fits_plan(
                request.user,
                attachment,
            ):
                form.add_error('attachment', 'This upload exceeds the storage available on your current plan.')
            if form.errors:
                return render(request, 'researchpanel/create_research.html', {'form': form})
            post = form.save(commit=False)
            post.researcher = request.user
            post.save()
            messages.success(request, 'Research post created!')
            return redirect('researchpanel:my_research')
    else:
        form = ResearchPostForm()
    return render(request, 'researchpanel/create_research.html', {'form': form})

@researcher_required
def edit_research(request, pk):
    post = get_object_or_404(ResearchPost, pk=pk, researcher=request.user)
    if request.method == 'POST':
        form = ResearchPostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            if (
                post.status == 'archived'
                and form.cleaned_data['status'] != 'archived'
                and not can_create_active_content(request.user)
            ):
                messages.warning(request, 'Your Free plan allows one active research post. Upgrade to Pro for unlimited posts.')
                return redirect('studentpanel:plans_billing')
            attachment = form.cleaned_data.get('attachment')
            if (
                attachment
                and 'attachment' in form.changed_data
                and not upload_fits_plan(request.user, attachment, post.attachment)
            ):
                form.add_error('attachment', 'This upload exceeds the storage available on your current plan.')
            if form.errors:
                return render(request, 'researchpanel/create_research.html', {'form': form, 'edit': True})
            form.save()
            messages.success(request, 'Research updated!')
            return redirect('researchpanel:my_research')
    else:
        form = ResearchPostForm(instance=post)
    return render(request, 'researchpanel/create_research.html', {'form': form, 'edit': True})

@researcher_required
def delete_research(request, pk):
    post = get_object_or_404(ResearchPost, pk=pk, researcher=request.user)
    if request.method == 'POST':
        post.delete()
        messages.success(request, 'Research deleted.')
        return redirect('researchpanel:my_research')
    return render(request, 'researchpanel/confirm_delete.html', {'post': post})

def research_detail(request, pk):
    post = get_object_or_404(ResearchPost.objects.select_related('researcher'), pk=pk, status='published')
    if not request.user.is_authenticated or request.user.pk != post.researcher_id:
        ResearchPost.objects.filter(pk=post.pk).update(views_count=F('views_count') + 1)
        post.refresh_from_db(fields=('views_count',))
    
    collaboration_status = None
    if request.user.is_authenticated and request.user.role == 'student':
        existing_collaboration = Collaboration.objects.filter(
            researcher=post.researcher, 
            student=request.user,
        ).first()
        collaboration_status = existing_collaboration.status if existing_collaboration else None
        
    return render(request, 'researchpanel/research_detail.html', {'post': post, 'collaboration_status': collaboration_status})


# ==========================================
# 3. COLLABORATION VIEWS
# ==========================================
@researcher_required
def collaborations(request):
    collabs = Collaboration.objects.filter(researcher=request.user).select_related('student')
    return render(request, 'researchpanel/collaborations.html', {'collabs': collabs})

@researcher_required
@require_POST
def update_collab(request, pk, action):
    if action not in ('accept', 'reject'):
        return redirect('researchpanel:collaborations')

    with transaction.atomic():
        collab = get_object_or_404(
            Collaboration.objects.select_for_update().select_related('student'),
            pk=pk,
            researcher=request.user,
        )
        if collab.status != 'pending':
            messages.info(request, 'This collaboration request has already been reviewed.')
            return redirect('researchpanel:collaborations')
        if action == 'accept' and not can_create_active_content(request.user):
            messages.warning(request, 'Your Free plan allows one active research post. Upgrade before accepting a request that creates another post.')
            return redirect('studentpanel:plans_billing')

        collab.status = 'accepted' if action == 'accept' else 'rejected'
        collab.save(update_fields=['status'])

        if action == 'accept':
            ResearchPost.objects.create(
                researcher=request.user,
                title=collab.topic,
                abstract=f'Collaborative project initiated by student: {collab.student.get_full_name()}.',
                content=collab.message,
                field='General',
                status='draft',
            )
            message = f"Great news! Your collaboration request for '{collab.topic}' was accepted. Let's start working!"
            notification_type = Notification.Type.COLLAB_ACCEPTED
            notification_title = 'Collaboration accepted'
        else:
            message = f"Your collaboration request for '{collab.topic}' was declined."
            notification_type = Notification.Type.COLLAB_REJECTED
            notification_title = 'Collaboration update'

        Message.objects.create(sender=request.user, receiver=collab.student, content=message)
        create_notification(
            recipient=collab.student,
            sender=request.user,
            notification_type=notification_type,
            title=notification_title,
            message=message,
            target_url=reverse('studentpanel:my_collaborations'),
        )

    if action == 'accept':
        messages.success(request, f"Accepted {collab.student.first_name}'s request. A draft research post was created.")
    else:
        messages.warning(request, f"Rejected {collab.student.first_name}'s request.")
    return redirect('researchpanel:collaborations')

# ==========================================
# 4. MESSAGES & NOTIFICATIONS
# ==========================================
@researcher_required
def messages_view(request):
    query = request.GET.get('q', request.POST.get('q', '')).strip()
    selected_user_id = request.GET.get('user') or request.POST.get('user_id')
    selected_user = None
    form = MessageForm()

    if selected_user_id:
        selected_user = get_object_or_404(CustomUser, pk=selected_user_id, role='student')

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
                target_url=f"{reverse('studentpanel:messages')}?{urlencode({'user': request.user.pk})}",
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
    students = CustomUser.objects.filter(role='student').annotate(
        last_message_at=Subquery(latest_message.values('created_at')[:1]),
        last_message=Subquery(latest_message.values('content')[:1]),
        has_unread=Exists(unread_message),
    )
    if query:
        students = students.filter(
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query)
        )
    else:
        students = students.filter(last_message_at__isnull=False)
    students = students.order_by(F('last_message_at').desc(nulls_last=True), 'first_name', 'last_name')

    context = {
        'students': students,
        'selected_user': selected_user,
        'conversation': conversation,
        'form': form,
        'query': query,
    }
    return render(request, 'researchpanel/messages.html', context)

@researcher_required
def notifications(request):
    return redirect('accounts:notifications')

@researcher_required
def search_researchers(request):
    query = request.GET.get('q', '')
    results = ResearchPost.objects.filter(status='published')
    if query:
        results = results.filter(Q(title__icontains=query) | Q(abstract__icontains=query) | Q(field__icontains=query))
    return render(request, 'researchpanel/search_research.html', {'results': results, 'query': query})