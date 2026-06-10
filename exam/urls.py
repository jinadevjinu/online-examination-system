from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # HOME
    path('', views.home, name="home"),

    #AUTH
    path('login', views.login_view, name="login"),
    path('register', views.register_view, name="register"),
    path('dashboard', views.dashboard, name="dashboard"),
    path('logout', views.logout_view, name="logout"),

    #EXAMS
    path('exams', views.exam_list, name="exam_list"),
    path('create-exam', views.create_exam, name='create_exam'),
    path('add-question<int:exam_id>', views.add_question, name='add_question'),
    path('delete-exam<int:exam_id>', views.delete_exam, name='delete_exam'),
    path('take-exam<int:exam_id>', views.take_exam, name='take_exam'),
    #ROLE ROUTES
    path('teacher-dashboard', views.teacher_dashboard, name='teacher_dashboard'),
    path('student-dashboard', views.dashboard, name='student_dashboard'),
    path('admin-dashboard', views.admin_dashboard, name='admin_dashboard'),
    path('admin-dashboard/settings', views.system_settings_view, name='system_settings'),
    path('manage-users', views.manage_users, name='manage_users'),
    path('change-role/<int:user_id>/', views.change_role, name='change_role'),
    path('delete-user/<int:user_id>/', views.delete_user, name='delete_user'),
    path('results', views.results_view, name='results'),
    path('results/<int:result_id>/feedback', views.student_feedback_view, name='student_feedback'),
    # GRADING MODULE PATHS
    path('grading', views.grading_list, name='grading_list'),
    path('grading/<int:result_id>', views.grade_submission, name='grade_submission'),
    path('grading/<int:result_id>/publish', views.publish_result, name='publish_result'),
    path('notifications/<int:notification_id>/read', views.mark_notification_read, name='mark_notification_read'),
    path('update-profile', views.update_admin_profile, name='update_admin_profile'),
    path('admin-dashboard/performance', views.monitor_performance, name='monitor_performance'),
    path('exam/<int:exam_id>/', views.exam_detail, name='exam_detail'),
     # PASSWORD RESET
    path(
        'password-reset',
        auth_views.PasswordResetView.as_view(template_name='password_reset.html'),
        name='password_reset'
    ),

    path(
        'password-reset done',
        auth_views.PasswordResetDoneView.as_view(template_name='password_reset_done.html'),
        name='password_reset_done'
    ),

    path(
        'password-reset-confirm/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(template_name='password_reset_confirm.html'),
        name='password_reset_confirm'
    ),

    path(
        'password-reset-complete/',
        auth_views.PasswordResetCompleteView.as_view(template_name='password_reset_complete.html'),
        name='password_reset_complete'
    ),
]