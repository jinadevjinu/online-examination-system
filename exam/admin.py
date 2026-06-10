from django.contrib import admin
from .models import Profile, Exam, Question, Option, Attempt, Answer, Result, Notification, SystemSetting

# This allows you to add/edit options directly inside the Question page
class OptionInline(admin.TabularInline):
    model = Option
    extra = 4  # Shows 4 empty boxes for options by default

class QuestionAdmin(admin.ModelAdmin):
    inlines = [OptionInline]
    list_display = ['question_text', 'exam', 'question_type', 'marks']
    list_filter = ['exam', 'question_type']

class ExamAdmin(admin.ModelAdmin):
    list_display = ['title', 'duration', 'total_marks', 'created_by']
    search_fields = ['title']

class ResultAdmin(admin.ModelAdmin):
    list_display = ['attempt', 'total_marks', 'obtained_marks', 'grade', 'is_graded', 'is_published', 'published_at']
    list_filter = ['is_graded', 'is_published', 'grade']
    search_fields = ['attempt__student__username', 'attempt__exam__title']

class NotificationAdmin(admin.ModelAdmin):
    list_display = ['student', 'message', 'is_read', 'created_at']
    list_filter = ['is_read']
    search_fields = ['student__username', 'message']

# Registering your models
admin.site.register(Profile)
admin.site.register(Exam, ExamAdmin)
admin.site.register(Question, QuestionAdmin)
admin.site.register(Attempt)
admin.site.register(Answer)
admin.site.register(Result, ResultAdmin)
admin.site.register(Notification, NotificationAdmin)
admin.site.register(SystemSetting)