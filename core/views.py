from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import StudyProfileForm, SuccessStoryForm
from .models import (
    Answer,
    AnswerUpvote,
    Contact,
    FAQ,
    Goal,
    PartnerStudySession,
    Question,
    QuestionUpvote,
    StoryReaction,
    StudyNote,
    StudyPartnerRequest,
    StudyPartnership,
    StudyProfile,
    StudySession,
    SuccessStory,
    UserStats,
)


def _get_or_create_stats(user):
    stats, _ = UserStats.objects.get_or_create(user=user)
    return stats


def _update_streak(stats, study_date):
    if stats.last_study_date is None:
        stats.current_streak = 1
    elif study_date == stats.last_study_date:
        pass
    elif study_date == stats.last_study_date + timedelta(days=1):
        stats.current_streak += 1
    elif study_date > stats.last_study_date:
        stats.current_streak = 1
    if stats.current_streak > stats.longest_streak:
        stats.longest_streak = stats.current_streak
    if stats.last_study_date is None or study_date > stats.last_study_date:
        stats.last_study_date = study_date


def index(request):
    context = {
        "notes_count": StudyNote.objects.filter(is_public=True, is_approved=True).count(),
        "questions_count": Question.objects.count(),
        "stories_count": SuccessStory.objects.filter(is_published=True).count(),
        "users_count": User.objects.count(),
    }
    return render(request, "index.html", context)


def home(request):
    return render(request, "home.html")


def feature(request):
    return render(request, "feature.html")


def about(request):
    return render(request, "about.html")


def contact(request):
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        email = (request.POST.get("email") or "").strip()
        subject = (request.POST.get("subject") or "General Inquiry").strip()
        phone = (request.POST.get("phone") or "").strip()
        message = (request.POST.get("message") or "").strip()

        if name and email and message:
            parts = name.split(None, 1)
            first_name = parts[0][:50]
            last_name = (parts[1] if len(parts) > 1 else "")[:50]
            Contact.objects.create(
                first_name=first_name,
                last_name=last_name,
                email=email,
                phone=phone[:20],
                subject=subject[:200],
                message=message,
            )
            return redirect("contact_success")
        messages.error(request, "Please fill in your name, email, and message.")
    return render(request, "contact.html")


def contact_success(request):
    return render(request, "contact_success.html")


class PeerPrepLoginView(LoginView):
    template_name = "login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        remember = self.request.POST.get("remember")
        if not remember:
            self.request.session.set_expiry(0)
        else:
            self.request.session.set_expiry(1209600)  # 2 weeks
        return super().form_valid(form)


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            email = (request.POST.get("email") or "").strip()
            if email:
                user.email = email
                user.save()
            StudyProfile.objects.get_or_create(user=user)
            UserStats.objects.get_or_create(user=user)
            login(request, user)
            messages.success(request, "Welcome to PeerPrep! Your account is ready.")
            return redirect("dashboard")
        messages.error(request, "Please correct the errors below to create your account.")
    else:
        form = UserCreationForm()
    return render(request, "register.html", {"form": form})


@login_required
def dashboard(request):
    stats = _get_or_create_stats(request.user)
    pending_requests = StudyPartnerRequest.objects.filter(
        to_user=request.user, status="pending"
    ).count()
    partners_count = StudyPartnership.objects.filter(
        Q(user1=request.user) | Q(user2=request.user), is_active=True
    ).count()
    context = {
        "stats": stats,
        "notes_count": StudyNote.objects.filter(is_public=True, is_approved=True).count(),
        "my_notes_count": StudyNote.objects.filter(uploader=request.user).count(),
        "active_goals_count": Goal.objects.filter(user=request.user, is_completed=False).count(),
        "pending_requests": pending_requests,
        "partners_count": partners_count,
        "questions_count": Question.objects.count(),
        "recent_notes": StudyNote.objects.filter(is_public=True, is_approved=True)[:4],
    }
    return render(request, "dashboard.html", context)


@login_required
def profile(request):
    if request.method == "POST":
        request.user.first_name = (request.POST.get("first_name") or "").strip()[:150]
        request.user.last_name = (request.POST.get("last_name") or "").strip()[:150]
        request.user.email = (request.POST.get("email") or "").strip()
        request.user.save()
        messages.success(request, "Account details updated.")
        return redirect("profile")

    stats = _get_or_create_stats(request.user)
    study_prof, _ = StudyProfile.objects.get_or_create(user=request.user)
    my_notes = StudyNote.objects.filter(uploader=request.user)
    my_stories = SuccessStory.objects.filter(user=request.user)
    return render(
        request,
        "profile.html",
        {
            "stats": stats,
            "study_profile": study_prof,
            "my_notes": my_notes,
            "my_stories": my_stories,
        },
    )


def faq(request):
    faqs = FAQ.objects.filter(is_active=True)
    return render(request, "faq.html", {"faqs": faqs})


@login_required
@require_POST
def add_faq(request):
    if not request.user.is_superuser:
        messages.error(request, "Only administrators can add FAQs.")
        return redirect("faq")
    question = (request.POST.get("question") or "").strip()
    answer = (request.POST.get("answer") or "").strip()
    if question and answer:
        FAQ.objects.create(question=question[:300], answer=answer)
        messages.success(request, "FAQ added successfully.")
    else:
        messages.error(request, "Both question and answer are required.")
    return redirect("faq")


@login_required
def delete_faq(request, faq_id):
    if not request.user.is_superuser:
        messages.error(request, "Only administrators can delete FAQs.")
        return redirect("faq")
    faq_obj = get_object_or_404(FAQ, id=faq_id)
    faq_obj.delete()
    messages.success(request, "FAQ deleted.")
    return redirect("faq")


@login_required
def questions(request):
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        content = (request.POST.get("content") or "").strip()
        tags = (request.POST.get("tags") or "").strip()
        if title and content:
            Question.objects.create(
                user=request.user,
                title=title[:300],
                content=content,
                tags=tags[:200],
            )
            messages.success(request, "Your question has been posted!")
            return redirect("questions")
        messages.error(request, "Please provide both a title and question details.")

    query = (request.GET.get("q") or "").strip()
    status_filter = (request.GET.get("status") or "").strip()

    qs = Question.objects.select_related("user").prefetch_related("answers__user")
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(tags__icontains=query)
        )
    if status_filter == "solved":
        qs = qs.filter(is_solved=True)
    elif status_filter == "unsolved":
        qs = qs.filter(is_solved=False)

    upvoted_q_ids = set(
        QuestionUpvote.objects.filter(user=request.user).values_list("question_id", flat=True)
    )
    upvoted_a_ids = set(
        AnswerUpvote.objects.filter(user=request.user).values_list("answer_id", flat=True)
    )

    return render(
        request,
        "questions.html",
        {
            "questions": qs,
            "query": query,
            "status_filter": status_filter,
            "upvoted_q_ids": upvoted_q_ids,
            "upvoted_a_ids": upvoted_a_ids,
        },
    )


@login_required
@require_POST
def upvote_question(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    existing = QuestionUpvote.objects.filter(user=request.user, question=question).first()
    if existing:
        existing.delete()
        Question.objects.filter(id=question.id, upvotes__gt=0).update(upvotes=F("upvotes") - 1)
    else:
        QuestionUpvote.objects.create(user=request.user, question=question)
        Question.objects.filter(id=question.id).update(upvotes=F("upvotes") + 1)
    return redirect("questions")


@login_required
@require_POST
def add_answer(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    content = (request.POST.get("content") or "").strip()
    if content:
        Answer.objects.create(question=question, user=request.user, content=content)
        messages.success(request, "Answer posted!")
    else:
        messages.error(request, "Answer cannot be empty.")
    return redirect("questions")


@login_required
@require_POST
def upvote_answer(request, answer_id):
    answer = get_object_or_404(Answer, id=answer_id)
    existing = AnswerUpvote.objects.filter(user=request.user, answer=answer).first()
    if existing:
        existing.delete()
        Answer.objects.filter(id=answer.id, upvotes__gt=0).update(upvotes=F("upvotes") - 1)
    else:
        AnswerUpvote.objects.create(user=request.user, answer=answer)
        Answer.objects.filter(id=answer.id).update(upvotes=F("upvotes") + 1)
    return redirect("questions")


@login_required
@require_POST
def accept_answer(request, answer_id):
    answer = get_object_or_404(Answer, id=answer_id)
    if answer.question.user != request.user:
        messages.error(request, "Only the question author can accept an answer.")
        return redirect("questions")
    Answer.objects.filter(question=answer.question).update(is_accepted=False)
    answer.is_accepted = True
    answer.save()
    answer.question.is_solved = True
    answer.question.save()
    messages.success(request, "Marked answer as accepted!")
    return redirect("questions")


@login_required
def timetable(request):
    return render(request, "timetable.html")


@login_required
def progress(request):
    stats = _get_or_create_stats(request.user)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add_goal":
            title = (request.POST.get("title") or "").strip()
            description = (request.POST.get("description") or "").strip()
            goal_type = request.POST.get("goal_type") or "weekly"
            target_hours_raw = request.POST.get("target_hours") or "0"
            end_date = request.POST.get("end_date") or (timezone.now().date() + timedelta(days=7))
            try:
                target_hours = Decimal(target_hours_raw)
            except Exception:
                target_hours = Decimal("0")
            if title and target_hours > 0:
                Goal.objects.create(
                    user=request.user,
                    title=title[:200],
                    description=description,
                    goal_type=goal_type,
                    target_hours=target_hours,
                    end_date=end_date,
                )
                messages.success(request, f"Goal '{title}' added!")
            else:
                messages.error(request, "Please enter a goal title and positive target hours.")
            return redirect("progress")

        if action == "log_session":
            subject = (request.POST.get("subject") or "").strip()
            duration_raw = request.POST.get("duration_minutes") or "0"
            notes = (request.POST.get("notes") or "").strip()
            goal_id = request.POST.get("goal_id")
            try:
                duration_minutes = int(duration_raw)
            except ValueError:
                duration_minutes = 0

            if subject and duration_minutes > 0:
                today = timezone.now().date()
                StudySession.objects.create(
                    user=request.user,
                    subject=subject[:100],
                    duration_minutes=duration_minutes,
                    notes=notes,
                    date=today,
                )
                hours_added = Decimal(duration_minutes) / Decimal(60)
                stats.total_study_hours += hours_added
                stats.total_sessions += 1
                _update_streak(stats, today)
                stats.save()

                if goal_id:
                    goal = Goal.objects.filter(id=goal_id, user=request.user).first()
                    if goal:
                        goal.current_hours += hours_added
                        if goal.target_hours > 0 and goal.current_hours >= goal.target_hours and not goal.is_completed:
                            goal.is_completed = True
                            stats.goals_completed += 1
                            stats.save()
                        goal.save()

                messages.success(request, f"Logged {duration_minutes} mins of {subject}!")
            else:
                messages.error(request, "Please enter a subject and valid duration in minutes.")
            return redirect("progress")

    goals = Goal.objects.filter(user=request.user)
    sessions = StudySession.objects.filter(user=request.user)[:10]
    return render(
        request,
        "progress.html",
        {
            "stats": stats,
            "goals": goals,
            "sessions": sessions,
        },
    )


@login_required
@require_POST
def toggle_goal(request, goal_id):
    goal = get_object_or_404(Goal, id=goal_id, user=request.user)
    goal.is_completed = not goal.is_completed
    goal.save()
    stats = _get_or_create_stats(request.user)
    stats.goals_completed = Goal.objects.filter(user=request.user, is_completed=True).count()
    stats.save()
    return redirect("progress")


@login_required
@require_POST
def delete_goal(request, goal_id):
    goal = get_object_or_404(Goal, id=goal_id, user=request.user)
    goal.delete()
    messages.success(request, "Goal removed.")
    return redirect("progress")


# Notes
@login_required
def upload_note(request):
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        subject = (request.POST.get("subject") or "other").strip()
        topic = (request.POST.get("topic") or "").strip()
        description = (request.POST.get("description") or "").strip()
        file = request.FILES.get("file")

        if title and subject and file:
            StudyNote.objects.create(
                title=title[:200],
                subject=subject,
                topic=topic[:100],
                description=description,
                file=file,
                uploader=request.user,
            )
            messages.success(request, f"Note '{title}' uploaded successfully!")
            return redirect("notes_list")
        messages.error(request, "Please provide a title, subject, and file.")

    return render(
        request,
        "upload_note.html",
        {"subject_choices": StudyNote.SUBJECT_CHOICES},
    )


def notes_list(request):
    query = (request.GET.get("q") or "").strip()
    subject_filter = (request.GET.get("subject") or "").strip()

    notes = StudyNote.objects.filter(is_public=True, is_approved=True).select_related("uploader")
    if query:
        notes = notes.filter(
            Q(title__icontains=query)
            | Q(topic__icontains=query)
            | Q(description__icontains=query)
            | Q(subject__icontains=query)
            | Q(uploader__username__icontains=query)
        )
    if subject_filter:
        notes = notes.filter(subject=subject_filter)

    paginator = Paginator(notes, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "notes/list_notes.html",
        {
            "notes": page_obj,
            "query": query,
            "subject_filter": subject_filter,
            "subject_choices": StudyNote.SUBJECT_CHOICES,
            "total_notes": notes.count(),
        },
    )


def download_note(request, note_id):
    note = get_object_or_404(StudyNote, id=note_id, is_public=True, is_approved=True)
    if not note.file:
        raise Http404("File not found")
    StudyNote.objects.filter(id=note.id).update(download_count=F("download_count") + 1)
    try:
        return FileResponse(note.file.open("rb"), as_attachment=True, filename=note.file.name.split("/")[-1])
    except FileNotFoundError:
        raise Http404("File not found on disk")


@login_required
@require_POST
def delete_note(request, note_id):
    note = get_object_or_404(StudyNote, id=note_id)
    if note.uploader != request.user and not request.user.is_superuser:
        messages.error(request, "You can only delete your own notes.")
        return redirect("notes_list")
    note.delete()
    messages.success(request, "Note deleted.")
    return redirect("notes_list")


# Success Stories
def success_stories(request):
    stories = SuccessStory.objects.filter(is_published=True).select_related("user")
    return render(request, "successstories.html", {"stories": stories})


@login_required
def add_success_story(request):
    if request.method == "POST":
        form = SuccessStoryForm(request.POST)
        if form.is_valid():
            story = form.save(commit=False)
            story.user = request.user
            story.save()
            messages.success(request, "Your success story has been published!")
            return redirect("success_stories")
        messages.error(request, "Please check the fields and try again.")
    else:
        form = SuccessStoryForm()
    return render(request, "add_success_story.html", {"form": form})


@login_required
@require_POST
def story_react(request, story_id):
    story = get_object_or_404(SuccessStory, id=story_id, is_published=True)
    reaction_type = request.POST.get("reaction_type")
    field_map = {
        "like": "likes_count",
        "heart": "hearts_count",
        "celebration": "celebrations_count",
    }
    if reaction_type not in field_map:
        return redirect("success_stories")

    existing = StoryReaction.objects.filter(
        user=request.user, story=story, reaction_type=reaction_type
    ).first()
    count_field = field_map[reaction_type]
    if existing:
        existing.delete()
        SuccessStory.objects.filter(id=story.id, **{f"{count_field}__gt": 0}).update(
            **{count_field: F(count_field) - 1}
        )
    else:
        StoryReaction.objects.create(
            user=request.user, story=story, reaction_type=reaction_type
        )
        SuccessStory.objects.filter(id=story.id).update(**{count_field: F(count_field) + 1})
    return redirect("success_stories")


def get_success_stories(request):
    stories = SuccessStory.objects.filter(is_published=True)
    return JsonResponse(
        {
            "stories": [
                {
                    "id": s.id,
                    "title": s.title,
                    "content": s.content,
                    "likes": s.likes_count,
                    "hearts": s.hearts_count,
                    "celebrations": s.celebrations_count,
                }
                for s in stories
            ]
        }
    )


# Study Partners
@login_required
def study_profile(request):
    prof, _ = StudyProfile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = StudyProfileForm(request.POST, instance=prof)
        if form.is_valid():
            form.save()
            messages.success(request, "Study profile updated!")
            return redirect("study_profile")
        messages.error(request, "Please check your inputs.")
    else:
        form = StudyProfileForm(instance=prof)
    return render(request, "study_profile.html", {"form": form, "profile": prof})


@login_required
def study_partners(request):
    query = (request.GET.get("q") or "").strip()
    level_filter = (request.GET.get("level") or "").strip()

    partner_ids = set()
    for p in StudyPartnership.objects.filter(
        Q(user1=request.user) | Q(user2=request.user), is_active=True
    ):
        partner_ids.add(p.user1_id if p.user2_id == request.user.id else p.user2_id)

    sent_pending_ids = set(
        StudyPartnerRequest.objects.filter(
            from_user=request.user, status="pending"
        ).values_list("to_user_id", flat=True)
    )

    users_qs = User.objects.exclude(id=request.user.id).select_related("study_profile")
    if query:
        users_qs = users_qs.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(study_profile__subjects_of_interest__icontains=query)
            | Q(study_profile__bio__icontains=query)
        )
    if level_filter:
        users_qs = users_qs.filter(study_profile__study_level=level_filter)

    return render(
        request,
        "study_partners.html",
        {
            "partners": users_qs,
            "partner_ids": partner_ids,
            "sent_pending_ids": sent_pending_ids,
            "query": query,
            "level_filter": level_filter,
            "level_choices": StudyProfile.STUDY_LEVEL_CHOICES,
        },
    )


@login_required
def partner_requests(request):
    if request.method == "POST":
        partner_id = request.POST.get("partner_id")
        message = (request.POST.get("message") or "").strip()
        target = get_object_or_404(User, id=partner_id)
        if target == request.user:
            messages.error(request, "You cannot send a partner request to yourself.")
            return redirect("study_partners")

        already_partners = StudyPartnership.objects.filter(
            (Q(user1=request.user, user2=target) | Q(user1=target, user2=request.user)),
            is_active=True,
        ).exists()
        if already_partners:
            messages.info(request, f"You are already study partners with {target.username}.")
            return redirect("study_partners")

        req_obj, created = StudyPartnerRequest.objects.get_or_create(
            from_user=request.user,
            to_user=target,
            defaults={"message": message, "status": "pending"},
        )
        if not created and req_obj.status != "pending":
            req_obj.status = "pending"
            req_obj.message = message
            req_obj.responded_at = None
            req_obj.save()
            messages.success(request, f"Partner request sent to {target.username}!")
        elif created:
            messages.success(request, f"Partner request sent to {target.username}!")
        else:
            messages.info(request, f"Request to {target.username} is already pending.")
        return redirect("partner_requests")

    incoming = StudyPartnerRequest.objects.filter(
        to_user=request.user, status="pending"
    ).select_related("from_user")
    outgoing = StudyPartnerRequest.objects.filter(
        from_user=request.user, status="pending"
    ).select_related("to_user")

    return render(
        request,
        "partner_requests.html",
        {"incoming": incoming, "outgoing": outgoing},
    )


@login_required
@require_POST
def accept_request(request, req_id):
    req_obj = get_object_or_404(StudyPartnerRequest, id=req_id, to_user=request.user)
    req_obj.status = "accepted"
    req_obj.responded_at = timezone.now()
    req_obj.save()

    u1, u2 = (
        (req_obj.from_user, req_obj.to_user)
        if req_obj.from_user_id < req_obj.to_user_id
        else (req_obj.to_user, req_obj.from_user)
    )
    partnership, created = StudyPartnership.objects.get_or_create(
        user1=u1, user2=u2, defaults={"is_active": True}
    )
    if not created and not partnership.is_active:
        partnership.is_active = True
        partnership.save()

    messages.success(request, f"You are now study partners with {req_obj.from_user.username}!")
    return redirect("my_partners")


@login_required
@require_POST
def reject_request(request, req_id):
    req_obj = get_object_or_404(StudyPartnerRequest, id=req_id, to_user=request.user)
    req_obj.status = "rejected"
    req_obj.responded_at = timezone.now()
    req_obj.save()
    messages.info(request, "Partner request declined.")
    return redirect("partner_requests")


@login_required
def my_partners(request):
    if request.method == "POST":
        partnership_id = request.POST.get("partnership_id")
        subject = (request.POST.get("subject") or "").strip()
        duration_raw = request.POST.get("duration_minutes") or "0"
        notes = (request.POST.get("notes") or "").strip()
        try:
            duration_minutes = int(duration_raw)
        except ValueError:
            duration_minutes = 0
        partnership = get_object_or_404(
            StudyPartnership,
            Q(user1=request.user) | Q(user2=request.user),
            id=partnership_id,
            is_active=True,
        )
        if subject and duration_minutes > 0:
            PartnerStudySession.objects.create(
                partnership=partnership,
                subject=subject[:100],
                duration_minutes=duration_minutes,
                notes=notes,
                created_by=request.user,
            )
            messages.success(request, "Partner study session logged!")
        else:
            messages.error(request, "Please enter a subject and valid duration.")
        return redirect("my_partners")

    partnerships = (
        StudyPartnership.objects.filter(
            Q(user1=request.user) | Q(user2=request.user), is_active=True
        )
        .select_related("user1", "user2", "user1__study_profile", "user2__study_profile")
        .prefetch_related("sessions")
    )
    partner_items = []
    for p in partnerships:
        partner_user = p.user2 if p.user1_id == request.user.id else p.user1
        partner_items.append({"partnership": p, "user": partner_user, "sessions": p.sessions.all()[:3]})

    return render(request, "my_partners.html", {"partner_items": partner_items})


@login_required
@require_POST
def remove_partner(request, partner_id):
    partnership = StudyPartnership.objects.filter(
        (Q(user1=request.user, user2_id=partner_id) | Q(user1_id=partner_id, user2=request.user)),
        is_active=True,
    ).first()
    if partnership:
        partnership.is_active = False
        partnership.save()
        messages.info(request, "Study partner removed.")
    return redirect("my_partners")


# API Auth Check
def auth_check(request):
    return JsonResponse({"authenticated": request.user.is_authenticated})


def forgot_password(request):
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        email = (request.POST.get("email") or "").strip()
        if username and email:
            messages.success(
                request,
                "If an account matches those details, password reset instructions have been sent.",
            )
            return redirect("forgot_password")
        messages.error(request, "Please enter both username and email.")
    return render(request, "forgot_password.html")


def logged_out(request):
    return render(request, "registration/logged_out.html")
