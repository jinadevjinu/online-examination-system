from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login as auth_login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.db.models import Avg
from django.utils import timezone
from .forms import QuestionForm
from .models import Exam, Question, Option, Attempt, Answer, Result, Profile, LoginActivity, Notification, SystemSetting


# ---------------- HOME ----------------
def home(request):
    settings = SystemSetting.get_settings()
    if settings.maintenance_mode and not request.user.is_superuser:
        return render(request, "maintenance.html", {"announcement": settings.system_announcement})

    if not request.user.is_authenticated:
        return render(request, "home.html")

    profile = Profile.objects.filter(user=request.user).first()

    if request.user.is_superuser or (profile and profile.role == "admin"):
        return redirect("admin_dashboard")

    if profile and profile.role in ["teacher", "student"]:
        return redirect("dashboard")

    return redirect("login")


# ---------------- LOGIN ----------------
def login_view(request):
    settings = SystemSetting.get_settings()
    if settings.maintenance_mode and request.user.is_authenticated and not request.user.is_superuser:
        return render(request, "maintenance.html", {"announcement": settings.system_announcement})

    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user is None:
            messages.error(request, 'Invalid credentials')
            return render(request, 'login.html')

        # Check maintenance mode for non-superusers during login POST
        if settings.maintenance_mode and not user.is_superuser:
            messages.error(request, "System is under maintenance. Only administrators can log in currently.")
            return render(request, "maintenance.html", {"announcement": settings.system_announcement})

        auth_login(request, user)

        #  SUPERUSER (ADMIN)
        if user.is_superuser:
            LoginActivity.objects.create(
                user=user,
                role="Admin"
            )
            return redirect('admin_dashboard')

        #  GET PROFILE
        profile = Profile.objects.filter(user=user).first()

        if not profile:
            messages.error(request, "Profile not found")
            return redirect('login')

        #  SAVE LOGIN ACTIVITY
        LoginActivity.objects.create(
            user=user,
            role=profile.role.capitalize()  # student → Student
        )

        # ROLE-BASED REDIRECT
        if profile.role == "admin":
            return redirect('admin_dashboard')

        elif profile.role == "teacher":
            return redirect('teacher_dashboard')

        elif profile.role == "student":
            return redirect('dashboard')

        return redirect('login')

    return render(request, 'login.html')
# ---------------- REGISTER ----------------
def register_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        role = request.POST.get("role", "").strip().lower()

        if role not in ["student", "teacher", "admin"]:
            role = "student"

        # Check global system settings for registration lockout
        settings = SystemSetting.get_settings()
        if not settings.allow_registration and role != "admin":
            messages.error(request, "Registration is currently disabled by the administrator.")
            return redirect("register")

        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already exists")
            return redirect("register")

        if role == "admin":
            user = User.objects.create_superuser(username=username, password=password)
        else:
            user = User.objects.create_user(username=username, password=password)

        profile, _ = Profile.objects.get_or_create(user=user)
        profile.role = role
        profile.save()

        messages.success(request, "Account created successfully")
        return redirect("login")

    return render(request, "register.html")


# ---------------- DASHBOARD ----------------
def dashboard(request):
    if not request.user.is_authenticated:
        return redirect("login")

    # Maintenance check
    settings = SystemSetting.get_settings()
    if settings.maintenance_mode and not request.user.is_superuser:
        return render(request, "maintenance.html", {"announcement": settings.system_announcement})

    profile = Profile.objects.filter(user=request.user).first()

    # ADMIN FIRST (important redirect)
    if request.user.is_superuser or (profile and profile.role == "admin"):
        return redirect("admin_dashboard")

    if not profile:
        return redirect("login")

    # TEACHER
    if profile.role == "teacher":
        exams = Exam.objects.filter(created_by=request.user)

        context = {
            "total_exams": exams.count(),
            "total_attempts": Attempt.objects.count(),
            "avg_score": Attempt.objects.aggregate(avg=Avg('score'))['avg'] or 0,
            "exams": exams
        }

        return render(request, "teacher_dashboard.html", context)

    # STUDENT
    elif profile.role == "student":

        exams = Exam.objects.all()

        completed_attempts = Attempt.objects.filter(
            student=request.user,
            completed=True
        )

        completed_exam_ids = list(
            completed_attempts.values_list('exam_id', flat=True)
        )

        pending_exams = exams.exclude(id__in=completed_exam_ids)

        # Query unread notifications for the student
        notifications = Notification.objects.filter(
            student=request.user,
            is_read=False
        ).order_by('-created_at')

        context = {
            "exams": exams,
            "completed_count": completed_attempts.count(),
            "pending_count": pending_exams.count(),
            "completed_exam_ids": completed_exam_ids,
            "notifications": notifications,
        }

        return render(request, "student_dashboard.html", context)

    return redirect("login")

# ---------------- LOGOUT ----------------
def logout_view(request):
    logout(request)
    return redirect("login")


# ---------------- CREATE EXAM ----------------
def create_exam(request):

    profile = Profile.objects.filter(user=request.user).first()

    if not request.user.is_superuser and (not profile or profile.role != "teacher"):
        return HttpResponseForbidden("Not allowed")

    if request.method == "POST":

        total_marks = int(request.POST.get('total_marks'))
        pass_marks = request.POST.get('pass_marks')

        # avoid NULL error
        if not pass_marks:
            pass_marks = int(total_marks * 0.4)  # default 40%

        exam = Exam.objects.create(
            title=request.POST.get('title'),
            description=request.POST.get('description'),
            total_marks=total_marks,
            pass_marks=pass_marks,
            duration=request.POST.get('duration'),
            created_by=request.user
        )

        messages.success(request, "Exam created!")
        return redirect('add_question', exam_id=exam.id)

    return render(request, 'create_exam.html')


# ---------------- ADD QUESTION ----------------
def add_question(request, exam_id):

    exam = get_object_or_404(Exam, id=exam_id)

    if exam.created_by != request.user and not request.user.is_superuser:
        messages.error(request, "Access denied")
        return redirect("dashboard")

    if request.method == "POST":

        q_form = QuestionForm(request.POST)
        option_texts = request.POST.getlist("option_text")
        correct_index = request.POST.get("correct_option")
        action = request.POST.get("action", "add_another")

        if q_form.is_valid():

            question = q_form.save(commit=False)
            question.exam = exam
            question.save()

            if question.question_type == 'MCQ':
                for i, text in enumerate(option_texts):
                    if text.strip():
                        Option.objects.create(
                            question=question,
                            option_text=text,
                            is_correct=(str(i) == correct_index)
                        )
            elif question.question_type == 'TF':
                Option.objects.create(
                    question=question,
                    option_text="True",
                    is_correct=(correct_index == "0")
                )
                Option.objects.create(
                    question=question,
                    option_text="False",
                    is_correct=(correct_index == "1")
                )

            messages.success(request, f"Question added successfully to {exam.title}!")

            if action == "finish":
                return redirect("dashboard")
            return redirect("add_question", exam_id=exam.id)

    else:
        q_form = QuestionForm()

    return render(request, "add_question.html", {
        "q_form": q_form,
        "exam": exam
    })


# ---------------- EXAM LIST ----------------
def exam_list(request):

    profile = Profile.objects.filter(user=request.user).first()

    if profile and profile.role == "student":
        exams = Exam.objects.all()
    elif request.user.is_superuser:
        exams = Exam.objects.all()
    else:
        exams = Exam.objects.filter(created_by=request.user)

    return render(request, 'exam_list.html', {'exams': exams})


# ---------------- DELETE EXAM ----------------
def delete_exam(request, exam_id):

    exam = get_object_or_404(Exam, id=exam_id)

    if exam.created_by == request.user or request.user.is_superuser:
        exam.delete()
        messages.success(request, "Exam deleted")

    return redirect('exam_list')


def take_exam(request, exam_id):

    # Check if exams are locked by administrator
    settings = SystemSetting.get_settings()
    if settings.exams_locked:
        messages.error(request, "Exams are currently locked by the administrator. Please try again later.")
        return redirect('dashboard')

    # 🔍 Get exam
    exam = get_object_or_404(Exam, id=exam_id)

    # 🔒 Only students allowed
    if not hasattr(request.user, 'profile') or request.user.profile.role != "student":
        messages.error(request, "Only students can take exams.")
        return redirect('dashboard')

    # ❌ Exam disabled
    if not exam.is_active:
        messages.error(request, "This exam is currently disabled.")
        return redirect('dashboard')

    # ⏱️ Time validation
    now = timezone.now()

    if exam.start_time and exam.end_time:
        if now < exam.start_time:
            messages.warning(request, "⏳ Exam has not started yet.")
            return redirect('dashboard')

        if now > exam.end_time:
            messages.error(request, "❌ Exam time is over.")
            return redirect('dashboard')

    # ❌ Prevent re-attempt
    existing_attempt = Attempt.objects.filter(
        student=request.user,
        exam=exam,
        completed=True
    ).first()

    if existing_attempt:
        messages.warning(request, "You already completed this exam.")
        return redirect('results')  # 👈 go to results instead

    # 📋 Get questions
    questions = Question.objects.filter(exam=exam).prefetch_related('options')

    # 🧠 Handle submission
    if request.method == "POST":

        now = timezone.now()

        # ⛔ Re-check time
        if exam.start_time and exam.end_time:
            if now > exam.end_time:
                messages.error(request, "Time expired. Exam auto-closed.")
                return redirect('dashboard')

        # Create Attempt first so we can attach Answer objects to it
        attempt = Attempt.objects.create(
            student=request.user,
            exam=exam,
            score=0,
            completed=True,
            end_time=timezone.now()
        )

        score = 0
        has_descriptive = False

        for q in questions:
            if q.question_type in ['MCQ', 'TF']:
                selected_option_id = request.POST.get(f'question_{q.id}')
                selected_option = None
                marks_obtained = 0

                if selected_option_id:
                    selected_option = Option.objects.filter(
                        id=selected_option_id,
                        question=q
                    ).first()

                    if selected_option and selected_option.is_correct:
                        score += q.marks
                        marks_obtained = q.marks

                Answer.objects.create(
                    attempt=attempt,
                    question=q,
                    selected_option=selected_option,
                    marks_obtained=marks_obtained
                )

            elif q.question_type == 'DESC':
                has_descriptive = True
                text_answer = request.POST.get(f'question_desc_{q.id}', '')

                Answer.objects.create(
                    attempt=attempt,
                    question=q,
                    text_answer=text_answer,
                    marks_obtained=0
                )

        # Update attempt score with auto-graded parts
        attempt.score = score
        attempt.save()

        # Initialize or complete Result object
        if has_descriptive:
            Result.objects.create(
                attempt=attempt,
                total_marks=exam.total_marks,
                obtained_marks=score, # MCQ part only so far
                grade='Pending',
                feedback='Pending teacher grading for descriptive questions.',
                is_graded=False
            )
            messages.success(request, "✅ Exam submitted successfully. Descriptive questions will be manually graded by the teacher.")
        else:
            percent = (score / exam.total_marks) * 100 if exam.total_marks > 0 else 0
            if percent >= 90:
                grade = 'A'
            elif percent >= 80:
                grade = 'B'
            elif percent >= 70:
                grade = 'C'
            elif percent >= 60:
                grade = 'D'
            else:
                grade = 'F'

            Result.objects.create(
                attempt=attempt,
                total_marks=exam.total_marks,
                obtained_marks=score,
                grade=grade,
                feedback='Exam automatically graded.',
                is_graded=True
            )
            messages.success(request, f"✅ Exam submitted successfully! Grade: {grade}, Score: {score}/{exam.total_marks}")

        # 🔥 REDIRECT TO RESULTS PAGE (IMPORTANT CHANGE)
        return redirect('results')

    return render(request, 'take_exam.html', {
        'exam': exam,
        'questions': questions,
        'duration': exam.duration,
        'end_time': exam.end_time,
        'now': now
    })
# ---------------- ADMIN ----------------
def admin_dashboard(request):
    if not request.user.is_authenticated:
        return redirect("login")

    profile = Profile.objects.filter(user=request.user).first()
    if not request.user.is_superuser and (not profile or profile.role != "admin"):
        return redirect("dashboard")

    # Get latest login activities (recent 20)
    activities = LoginActivity.objects.select_related('user', 'exam')\
                                      .order_by('-login_time')[:20]

    total_logins = LoginActivity.objects.count()
    student_count = User.objects.filter(profile__role="student").count()
    teacher_count = User.objects.filter(profile__role="teacher").count()
    admin_count = User.objects.filter(is_superuser=True).count() or User.objects.filter(profile__role="admin").count()
    exam_count = Exam.objects.count()
    
    settings = SystemSetting.get_settings()

    context = {
        'activities': activities,
        'total_logins': total_logins,
        'student_count': student_count,
        'teacher_count': teacher_count,
        'admin_count': admin_count,
        'exam_count': exam_count,
        'settings': settings,
    }

    return render(request, "admin_dashboard.html", context)


# ---------------- TEACHER DASHBOARD ----------------
def teacher_dashboard(request):

    if not request.user.is_authenticated:
        return redirect("login")

    profile = Profile.objects.filter(user=request.user).first()

    if not profile or profile.role != "teacher":
        return redirect("dashboard")

    exams = Exam.objects.filter(created_by=request.user)

    # Submissions pending manual grading
    pending_grading_count = Result.objects.filter(
        attempt__exam__created_by=request.user,
        is_graded=False
    ).count()

    recent_pending = Result.objects.filter(
        attempt__exam__created_by=request.user,
        is_graded=False
    ).select_related('attempt', 'attempt__exam', 'attempt__student').order_by('-published_at')[:5]

    context = {
        "exams": exams,
        "teacher_name": request.user.username,
        "department": "Computer Science",
        "pending_grading_count": pending_grading_count,
        "recent_pending": recent_pending,
    }

    return render(request, "teacher_dashboard.html", context)

def student_dashboard(request):
    exams = Exam.objects.all()

    completed_exam_ids = Attempt.objects.filter(
        user=request.user,
        submitted=True
    ).values_list('exam_id', flat=True)

    return render(request, 'student_dashboard.html', {
        'available_exams': exams,
        'completed_exam_ids': completed_exam_ids,
        'completed_count': len(completed_exam_ids),
        'pending_count': exams.count() - len(completed_exam_ids)
    })

def start_exam(request, exam_id):

    exam = get_object_or_404(Exam, id=exam_id)

    #  Prevent duplicate log on refresh (optional but recommended)
    recent_activity = LoginActivity.objects.filter(
        user=request.user,
        exam=exam
    ).order_by('-login_time').first()

    if not recent_activity:
        LoginActivity.objects.create(
            user=request.user,
            role="Student",
            exam=exam
        )

    return render(request, 'start_exam.html', {'exam': exam})

def manage_users(request):

    # Restrict access to admin only
    if not request.user.is_superuser:
        return redirect('dashboard')

    users = User.objects.select_related('profile').all()

    return render(request, 'admin/manage_users.html', {
        'users': users
    })

def change_role(request, user_id):
    # Only admin allowed
    if not request.user.is_superuser:
        return redirect('dashboard')

    if request.method == "POST":
        user = get_object_or_404(User, id=user_id)
        role = request.POST.get("role", "").strip().lower()

        if role not in ["student", "teacher", "admin"]:
            role = "student"

        # Prevent changing primary admin
        if user.username != "admin":
            if role == "admin":
                user.is_superuser = True
                user.is_staff = True
            else:
                user.is_superuser = False
                user.is_staff = False
            user.save()

            profile, created = Profile.objects.get_or_create(user=user)
            profile.role = role
            profile.save()
            messages.success(request, f"Successfully updated {user.username}'s role to {role.capitalize()}.")
        else:
            messages.error(request, "Cannot modify the primary admin user.")

    return redirect('manage_users')

def delete_user(request, user_id):
    # Only admin allowed
    if not request.user.is_superuser:
        return redirect('dashboard')

    user = get_object_or_404(User, id=user_id)

    # Prevent deleting primary admin
    if user.username != "admin":
        user.delete()
        messages.success(request, f"Successfully deleted user {user.username}.")
    else:
        messages.error(request, "Cannot delete the primary admin user.")

    return redirect('manage_users')

def results_view(request):
    if not request.user.is_authenticated:
        return redirect('login')

    # Auto-create Result objects for legacy Attempts that do not have one
    attempts_without_results = Attempt.objects.filter(
        student=request.user,
        completed=True,
        result__isnull=True
    ).select_related('exam')

    for attempt in attempts_without_results:
        Result.objects.get_or_create(
            attempt=attempt,
            defaults={
                'total_marks': attempt.exam.total_marks,
                'obtained_marks': attempt.score,
                'grade': 'N/A',
                'is_graded': True,
                'feedback': 'Auto-created result record for backward compatibility.'
            }
        )

    results = Result.objects.filter(
        attempt__student=request.user
    ).select_related('attempt', 'attempt__exam').order_by('-published_at')

    return render(request, 'results.html', {
        'results': results
    })


# ---------------- GRADING & FEEDBACK MODULE ----------------

def grading_list(request):
    if not request.user.is_authenticated:
        return redirect('login')

    profile = Profile.objects.filter(user=request.user).first()
    is_teacher = profile and profile.role == 'teacher'
    is_admin = request.user.is_superuser

    if not is_teacher and not is_admin:
        return HttpResponseForbidden("Access Denied: You do not have permission to view this page.")

    # Legacy compatibility check: make sure all attempts have Result records
    legacy_attempts = Attempt.objects.filter(
        completed=True,
        result__isnull=True
    ).select_related('exam')
    for att in legacy_attempts:
        Result.objects.get_or_create(
            attempt=att,
            defaults={
                'total_marks': att.exam.total_marks,
                'obtained_marks': att.score,
                'grade': 'N/A',
                'is_graded': True,
                'feedback': 'Auto-created result record for legacy attempt.'
            }
        )

    if is_admin:
        results = Result.objects.all().select_related('attempt', 'attempt__exam', 'attempt__student').order_by('-published_at')
    else:
        results = Result.objects.filter(attempt__exam__created_by=request.user).select_related('attempt', 'attempt__exam', 'attempt__student').order_by('-published_at')

    # Search and Filter
    search_query = request.GET.get('search', '')
    status_filter = request.GET.get('status', '')

    if search_query:
        results = results.filter(
            attempt__student__username__icontains=search_query
        ) | results.filter(
            attempt__exam__title__icontains=search_query
        )

    if status_filter == 'graded':
        results = results.filter(is_graded=True)
    elif status_filter == 'pending':
        results = results.filter(is_graded=False)

    context = {
        'results': results,
        'search_query': search_query,
        'status_filter': status_filter
    }
    return render(request, 'grading_list.html', context)


def grade_submission(request, result_id):
    if not request.user.is_authenticated:
        return redirect('login')

    profile = Profile.objects.filter(user=request.user).first()
    is_teacher = profile and profile.role == 'teacher'
    is_admin = request.user.is_superuser

    if not is_teacher and not is_admin:
        return HttpResponseForbidden("Access Denied: You do not have permission to view this page.")

    result = get_object_or_404(Result, id=result_id)
    attempt = result.attempt
    exam = attempt.exam

    # Security check: Teachers can only grade their own exams
    if is_teacher and exam.created_by != request.user and not is_admin:
        return HttpResponseForbidden("Access Denied: You cannot grade submissions for this exam.")

    answers = Answer.objects.filter(attempt=attempt).select_related('question').prefetch_related('question__options')

    # If Answer records don't exist for legacy attempts, let's create placeholders
    questions = Question.objects.filter(exam=exam)
    if not answers.exists() and questions.exists():
        for q in questions:
            Answer.objects.get_or_create(
                attempt=attempt,
                question=q,
                defaults={
                    'marks_obtained': q.marks if q.question_type != 'DESC' else 0,
                    'text_answer': 'N/A (Legacy attempt submitted before answer tracking was added.)'
                }
            )
        answers = Answer.objects.filter(attempt=attempt).select_related('question').prefetch_related('question__options')

    if request.method == "POST":
        total_obtained_marks = 0

        for answer in answers:
            q = answer.question
            if q.question_type == 'DESC':
                marks_input = request.POST.get(f'marks_q_{answer.id}', '0')
                q_feedback = request.POST.get(f'feedback_q_{answer.id}', '')

                try:
                    marks = int(marks_input)
                except ValueError:
                    marks = 0

                # Validate range
                if marks > q.marks:
                    marks = q.marks
                elif marks < 0:
                    marks = 0

                answer.marks_obtained = marks
                answer.feedback = q_feedback
                answer.save()
                total_obtained_marks += marks
            else:
                total_obtained_marks += answer.marks_obtained
                q_feedback = request.POST.get(f'feedback_q_{answer.id}', '')
                if q_feedback is not None:
                    answer.feedback = q_feedback
                    answer.save()

        overall_feedback = request.POST.get('overall_feedback', '')
        manual_grade = request.POST.get('grade', '').strip()
        action = request.POST.get('action', 'draft')

        if not manual_grade:
            percent = (total_obtained_marks / exam.total_marks) * 100 if exam.total_marks > 0 else 0
            if percent >= 90:
                manual_grade = 'A'
            elif percent >= 80:
                manual_grade = 'B'
            elif percent >= 70:
                manual_grade = 'C'
            elif percent >= 60:
                manual_grade = 'D'
            else:
                manual_grade = 'F'

        result.obtained_marks = total_obtained_marks
        result.grade = manual_grade
        result.feedback = overall_feedback
        result.is_graded = True
        result.graded_by = request.user
        
        if action == 'publish':
            result.is_published = True
            result.save()

            # Create notification
            Notification.objects.create(
                student=attempt.student,
                message=f"🎉 Your result for exam '{exam.title}' has been published! Grade: {manual_grade}",
                url=f"/results/{result.id}/feedback"
            )
            messages.success(request, f"✅ Submission graded and published! Score: {total_obtained_marks}/{exam.total_marks}, Grade: {manual_grade}")
        else:
            result.is_published = False
            result.save()
            messages.success(request, f"✅ Submission graded & saved as draft (unpublished)! Score: {total_obtained_marks}/{exam.total_marks}, Grade: {manual_grade}")

        attempt.score = total_obtained_marks
        attempt.save()

        return redirect('grading_list')

    context = {
        'result': result,
        'attempt': attempt,
        'exam': exam,
        'answers': answers
    }
    return render(request, 'grade_submission.html', context)


def publish_result(request, result_id):
    if not request.user.is_authenticated:
        return redirect('login')

    profile = Profile.objects.filter(user=request.user).first()
    is_teacher = profile and profile.role == 'teacher'
    is_admin = request.user.is_superuser

    if not is_teacher and not is_admin:
        return HttpResponseForbidden("Access Denied: You do not have permission to view this page.")

    result = get_object_or_404(Result, id=result_id)
    attempt = result.attempt
    exam = attempt.exam

    # Security check: Teachers can only publish results for their own exams
    if is_teacher and exam.created_by != request.user and not is_admin:
        return HttpResponseForbidden("Access Denied: You cannot publish results for this exam.")

    if not result.is_graded:
        messages.error(request, "❌ Cannot publish an ungraded submission. Please grade it first.")
        return redirect('grading_list')

    result.is_published = True
    result.save()

    # Create student notification
    Notification.objects.get_or_create(
        student=attempt.student,
        url=f"/results/{result.id}/feedback",
        defaults={
            'message': f"🎉 Your result for exam '{exam.title}' has been published! Grade: {result.grade}"
        }
    )

    messages.success(request, f"🎉 Successfully published result for {attempt.student.username}!")
    return redirect('grading_list')


def student_feedback_view(request, result_id):
    if not request.user.is_authenticated:
        return redirect('login')

    result = get_object_or_404(Result, id=result_id)
    attempt = result.attempt
    exam = attempt.exam

    # Security check: Students can only view their own feedback, teachers/admins can view any
    profile = Profile.objects.filter(user=request.user).first()
    is_teacher = profile and profile.role == 'teacher'
    is_admin = request.user.is_superuser

    if attempt.student != request.user and not is_teacher and not is_admin:
        return HttpResponseForbidden("Access Denied: You cannot view feedback for this attempt.")

    # Hide unpublished scores from students
    if attempt.student == request.user and not result.is_published and not is_teacher and not is_admin:
        return HttpResponseForbidden("Access Denied: This result is not published yet. Please check back later.")

    answers = Answer.objects.filter(attempt=attempt).select_related('question').prefetch_related('question__options')

    # If Answer records don't exist for legacy attempts, let's create placeholders
    questions = Question.objects.filter(exam=exam)
    if not answers.exists() and questions.exists():
        for q in questions:
            Answer.objects.get_or_create(
                attempt=attempt,
                question=q,
                defaults={
                    'marks_obtained': q.marks if q.question_type != 'DESC' else 0,
                    'text_answer': 'N/A (Legacy attempt)'
                }
            )
        answers = Answer.objects.filter(attempt=attempt).select_related('question').prefetch_related('question__options')

    context = {
        'result': result,
        'attempt': attempt,
        'exam': exam,
        'answers': answers
    }
    return render(request, 'student_feedback.html', context)

def update_admin_profile(request):
    if request.method == "POST":
        user = request.user

        username = request.POST.get("username")
        email = request.POST.get("email")
        current_password = request.POST.get("current_password")
        new_password = request.POST.get("new_password")

        user.username = username
        user.email = email

        if new_password:
            if not user.check_password(current_password):
                messages.error(request, "Wrong current password")
                return redirect("dashboard")

            user.set_password(new_password)
            update_session_auth_hash(request, user)

        user.save()
        messages.success(request, "Profile updated successfully")

    return redirect("dashboard")

def exam_detail(request, exam_id):

    exam = get_object_or_404(Exam, id=exam_id)

    context = {
        'exam': exam,
        'status': exam.exam_status()
    }

    return render(request, 'exam_detail.html', context)


def mark_notification_read(request, notification_id):
    if not request.user.is_authenticated:
        return redirect('login')

    notification = get_object_or_404(Notification, id=notification_id, student=request.user)
    notification.is_read = True
    notification.save()

    if notification.url:
        return redirect(notification.url)
    return redirect('dashboard')


def monitor_performance(request):
    if not request.user.is_superuser:
        return redirect('dashboard')

    student_count = User.objects.filter(profile__role='student').count()
    teacher_count = User.objects.filter(profile__role='teacher').count()
    exam_count = Exam.objects.count()
    attempt_count = Attempt.objects.count()
    
    avg_score = Attempt.objects.aggregate(avg=Avg('score'))['avg'] or 0
    avg_score_percent = round(avg_score, 1)

    activities = LoginActivity.objects.select_related('user', 'exam').order_by('-login_time')[:15]

    context = {
        'student_count': student_count,
        'teacher_count': teacher_count,
        'exam_count': exam_count,
        'attempt_count': attempt_count,
        'avg_score': avg_score_percent,
        'activities': activities,
        'cpu_load': 14,
        'memory_load': 38,
        'db_queries_speed': 28,
        'server_uptime': "4d 18h 12m"
    }

    return render(request, 'admin/monitor_performance.html', context)


def system_settings_view(request):
    if not request.user.is_superuser:
        return redirect('dashboard')

    settings = SystemSetting.get_settings()

    if request.method == "POST":
        settings.maintenance_mode = 'maintenance_mode' in request.POST
        settings.allow_registration = 'allow_registration' in request.POST
        settings.exams_locked = 'exams_locked' in request.POST
        settings.system_announcement = request.POST.get('system_announcement', '').strip()
        settings.save()
        messages.success(request, "Global system settings updated successfully!")
        return redirect('system_settings')

    return render(request, 'admin/system_settings.html', {'settings': settings})