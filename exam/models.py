from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta



# ------------------ USER PROFILE ------------------
class Profile(models.Model):
    ROLE_CHOICES = (
        ('student', 'Student'),
        ('teacher', 'Teacher'),
        ('admin', 'Admin'),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='student')

    qualification = models.CharField(max_length=255, blank=True, null=True)
    bio = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.user.username


# AUTO PROFILE CREATION & SYNCHRONIZATION (RECURSION-SAFE)
@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    role = "admin" if instance.is_superuser else "student"
    profile, p_created = Profile.objects.get_or_create(user=instance, defaults={"role": role})
    
    if not p_created:
        profile = Profile.objects.get(id=profile.id) # Fresh lookup to bypass cache
        if instance.is_superuser and profile.role != "admin":
            Profile.objects.filter(id=profile.id).update(role="admin")
        elif not instance.is_superuser and profile.role == "admin":
            Profile.objects.filter(id=profile.id).update(role="student")


@receiver(post_save, sender=Profile)
def sync_user_superuser_status(sender, instance, **kwargs):
    user = User.objects.get(id=instance.user_id) # Fresh lookup to bypass cache
    if instance.role == "admin":
        if not user.is_superuser or not user.is_staff:
            User.objects.filter(id=user.id).update(is_superuser=True, is_staff=True)
    else:
        if user.is_superuser and user.username != "admin":
            User.objects.filter(id=user.id).update(is_superuser=False, is_staff=False)


# ------------------ EXAM ------------------
class Exam(models.Model):

    title = models.CharField(max_length=255)

    description = models.TextField(blank=True)

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_exams'
    )

    total_marks = models.IntegerField()

    pass_marks = models.IntegerField(default=0)

    duration = models.IntegerField(
        help_text="Duration in minutes"
    )

    start_time = models.DateTimeField(
        null=True,
        blank=True
    )

    end_time = models.DateTimeField(
        null=True,
        blank=True
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):

        # Validate start and end time
        if self.start_time and self.end_time:

            if self.end_time <= self.start_time:
                raise ValidationError({
                    'end_time': 'End time must be greater than start time.'
                })

        # Validate pass marks
        if self.pass_marks > self.total_marks:
            raise ValidationError({
                'pass_marks': 'Pass marks cannot exceed total marks.'
            })

    def exam_status(self):

        now = timezone.now()

        if not self.is_active:
            return "Inactive"

        if self.start_time and now < self.start_time:
            return "Upcoming"

        elif self.end_time and now > self.end_time:
            return "Completed"

        return "Live"

    def __str__(self):
        return self.title
    def clean(self):
        if self.pass_marks > self.total_marks:
            raise ValidationError("Pass marks cannot be greater than total marks")

    def __str__(self):
        return self.title


# ------------------ QUESTIONS ------------------
class Question(models.Model):
    QUESTION_TYPES = (
        ('MCQ', 'Multiple Choice'),
        ('TF', 'True/False'),
        ('DESC', 'Descriptive'),
    )

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='questions')
    question_text = models.TextField()
    question_type = models.CharField(max_length=10, choices=QUESTION_TYPES, default='MCQ')
    marks = models.IntegerField(default=1)

    def __str__(self):
        return self.question_text[:50]


# ------------------ OPTIONS ------------------
class Option(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    option_text = models.CharField(max_length=255)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return self.option_text


# ------------------ EXAM ATTEMPT ------------------
class Attempt(models.Model):
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='attempts'
    )

    exam = models.ForeignKey(
        Exam,
        on_delete=models.CASCADE,
        related_name='attempts'
    )

    # ⏱️ Per-student timing
    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField()

    score = models.IntegerField(default=0)
    completed = models.BooleanField(default=False)

    # 🔒 Prevent multiple attempts
    class Meta:
        unique_together = ('student', 'exam')

    def is_time_over(self):
        return timezone.now() > self.end_time

    def time_remaining(self):
        remaining = self.end_time - timezone.now()
        return max(remaining.total_seconds(), 0)

    def __str__(self):
        return f"{self.student.username} - {self.exam.title}"


# ------------------ ANSWERS ------------------
class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)

    selected_option = models.ForeignKey(
        Option,
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )

    text_answer = models.TextField(null=True, blank=True)
    marks_obtained = models.IntegerField(default=0)
    feedback = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.attempt.student.username} - Q{self.question.id}"


# ------------------ RESULTS ------------------
class Result(models.Model):
    attempt = models.OneToOneField(
        Attempt,
        on_delete=models.CASCADE,
        related_name='result'
    )

    total_marks = models.IntegerField()
    obtained_marks = models.IntegerField()
    grade = models.CharField(max_length=10, blank=True)
    feedback = models.TextField(blank=True, null=True)
    is_graded = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)
    graded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='graded_results'
    )

    published_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Result - {self.attempt.student.username}"


# ------------------ NOTIFICATIONS ------------------
class Notification(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    url = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification for {self.student.username} - {self.message}"


# ------------------ MESSAGES ------------------
class Message(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages')

    content = models.TextField()
    sent_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.sender.username} -> {self.receiver.username}"


# ------------------ LOGIN ACTIVITY ------------------
class LoginActivity(models.Model):

    ROLE_CHOICES = (
        ('Student', 'Student'),
        ('Teacher', 'Teacher'),
        ('Admin', 'Admin'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)

    exam = models.ForeignKey(
        Exam,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    login_time = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.role} - {self.exam if self.exam else 'Login'}"


# ------------------ SYSTEM SETTINGS ------------------
class SystemSetting(models.Model):
    maintenance_mode = models.BooleanField(default=False)
    allow_registration = models.BooleanField(default=True)
    exams_locked = models.BooleanField(default=False)
    system_announcement = models.TextField(blank=True, null=True)

    def __str__(self):
        return "Global System Settings"

    @classmethod
    def get_settings(cls):
        settings, _ = cls.objects.get_or_create(id=1)
        return settings