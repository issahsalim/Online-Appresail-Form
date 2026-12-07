import logging

from django.contrib import admin
from django.contrib import messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.contrib.auth.models import User
from django import forms
from django.contrib.auth.hashers import make_password
from django.db import models, transaction
from django.utils import timezone
from .models import (
    Department, 
    EmployeeProfile, 
    DepartmentSupervisor,
    SupervisorReporting,
    AssignDepartmentHod,
    AppraisalCycle,
    Competency,
    Appraisal,
    AppraisalTraining,
    AppraisalReturn,
    AppraisalReturnRequest,
    AppraisalTarget,
    KeyResultArea,
    AppraisalCompetencyScore,
    AppraisalCompetencyStatementScore,
    AuditLog,
    PreviousAppraisal,
    StaffId,
    get_assigned_supervisor,
)

logger = logging.getLogger(__name__)

# ==========================================
# 1. USER & PROFILE ADMIN (Auto-Search)
# ==========================================

# First, we tell the built-in User Admin to allow searching by Staff ID (username)
class StaffIdUserCreationForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Staff ID'


class StaffIdUserChangeForm(UserChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Staff ID'


class EmployeeProfileAdminForm(forms.ModelForm):
    security_answer_reset = forms.CharField(
        required=False,
        max_length=200,
        label='Set a new security answer',
        widget=forms.PasswordInput(render_value=False),
        help_text='Leave blank to keep the current answer. The current answer is never displayed.',
    )

    class Meta:
        model = EmployeeProfile
        exclude = ('security_answer_hash',)

    def clean_security_answer_reset(self):
        return self.cleaned_data['security_answer_reset'].strip().casefold()

    def clean(self):
        cleaned_data = super().clean()
        has_answer = bool(cleaned_data.get('security_answer_reset'))
        has_saved_answer = bool(
            self.instance.pk and self.instance.security_answer_hash
        )
        if cleaned_data.get('security_question') and not (has_answer or has_saved_answer):
            self.add_error(
                'security_answer_reset',
                'Enter an answer when setting a security question.',
            )
        if (
            self.instance.pk
            and 'security_question' in cleaned_data
            and cleaned_data['security_question'] != self.instance.security_question
            and not has_answer
        ):
            self.add_error(
                'security_answer_reset',
                'Enter a new answer when changing the security question.',
            )
        return cleaned_data

    def save(self, commit=True):
        profile = super().save(commit=False)
        answer = self.cleaned_data.get('security_answer_reset')
        if answer:
            profile.security_answer_hash = make_password(answer)
        if commit:
            profile.save()
            self.save_m2m()
        return profile


class CustomUserAdmin(UserAdmin):
    add_form = StaffIdUserCreationForm
    form = StaffIdUserChangeForm
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('username', 'password1', 'password2')}),
    )
    search_fields = ('username', 'first_name', 'last_name', 'email')
    list_display = ('staff_id', 'email', 'first_name', 'last_name', 'is_staff')

    @admin.display(description='Staff ID', ordering='username')
    def staff_id(self, obj):
        return obj.username

# Unregister the default User admin and register our custom one
admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(KeyResultArea)
class KeyResultAreaAdmin(admin.ModelAdmin):
    list_display = ('title', 'department')
    list_filter = ('department',)
    search_fields = ('title', 'department__name', 'options')
    ordering = ('department__name', 'title')
    fields = ('department', 'title', 'options')
    formfield_overrides = {
        models.TextField: {
            'widget': forms.Textarea(attrs={'rows': 12, 'cols': 100}),
        },
    }

@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    form = EmployeeProfileAdminForm
    # THIS enables the auto-search text box for the User field!
    autocomplete_fields = ['user']
    
    list_display = ('user', 'department', 'role')
    list_filter = ('role', 'department')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'user__email')
    
    # Prevents N+1 queries when loading the list
    list_select_related = ('user', 'department')

    def save_model(self, request, obj, form, change):
        previous_department_id = None
        if change:
            previous_department_id = EmployeeProfile.objects.filter(
                pk=obj.pk,
            ).values_list('department_id', flat=True).first()

        with transaction.atomic():
            super().save_model(request, obj, form, change)
            if not change or previous_department_id == obj.department_id:
                return

            assigned_supervisor = get_assigned_supervisor(obj)
            Appraisal.objects.filter(
                employee=obj,
                status='draft',
            ).update(
                employee_department_id=obj.department_id,
                employee_department_name=obj.department.name if obj.department_id else '',
                supervisor_id=(
                    assigned_supervisor.pk if assigned_supervisor else None
                ),
            )


@admin.register(StaffId)
class StaffIdAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'registered_user', 'created_at')
    search_fields = ('name', 'email', 'registered_user__username')
    list_filter = ('created_at',)
    readonly_fields = ('registered_user', 'created_at')


# ==========================================
# 2. ASSIGNMENT TABLES (Department Filtering)
# ==========================================

@admin.register(DepartmentSupervisor)
class DepartmentSupervisorAdmin(admin.ModelAdmin):
    autocomplete_fields = ['supervisor']
    list_display = ('department', 'supervisor')
    list_filter = ('department',)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'supervisor':
            queryset = EmployeeProfile.objects.filter(role='Supervisor')
            department_id = request.GET.get('department')
            if department_id:
                queryset = queryset.filter(department_id=department_id)
            kwargs["queryset"] = queryset
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(SupervisorReporting)
class SupervisorReportingAdmin(admin.ModelAdmin):
    autocomplete_fields = ['supervisor', 'manager']
    list_display = ('supervisor', 'manager')
    search_fields = (
        'supervisor__user__username',
        'manager__user__username',
    )

@admin.register(AssignDepartmentHod)
class AssignDepartmentHodAdmin(admin.ModelAdmin):
    autocomplete_fields = ['hod']
    list_display = ('department', 'hod')
    list_filter = ('department',)


# ==========================================
# 3. MASTER DATA & CYCLE ADMIN
# ==========================================

@admin.register(AppraisalCycle)
class AppraisalCycleAdmin(admin.ModelAdmin):
    list_display = ('year', 'report_period_from', 'report_period_to', 'is_active')
    list_filter = ('is_active',)

@admin.register(Competency)
class CompetencyAdmin(admin.ModelAdmin):
    list_display = ('name', 'competency_type', 'display_order')
    list_editable = ('display_order',)
    list_filter = ('competency_type',)
    search_fields = ('name',)
    ordering = ('competency_type', 'display_order', 'name')


# ==========================================
# 4. APPRAISAL ADMIN (Inlines & Read-Only Rules)
# ==========================================

# These Inlines allow you to see Targets and Scores directly inside the Appraisal page
class AppraisalTargetInline(admin.TabularInline):
    model = AppraisalTarget
    extra = 0

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return [field.name for field in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)

    def has_add_permission(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return False
        return super().has_add_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return False
        return super().has_delete_permission(request, obj)

class AppraisalCompetencyScoreInline(admin.TabularInline):
    model = AppraisalCompetencyScore
    extra = 0
    autocomplete_fields = ['competency']
    fields = ('competency', 'mid_year_progress', 'mid_year_remark')

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return self.fields
        return super().get_readonly_fields(request, obj)

    def has_add_permission(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return False
        return super().has_add_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(AppraisalCompetencyStatementScore)
class AppraisalCompetencyStatementScoreAdmin(admin.ModelAdmin):
    list_display = ('statement', 'competency_score', 'end_year_score')
    list_filter = (
        'competency_score__competency__competency_type',
        'competency_score__appraisal__status',
    )
    search_fields = (
        'statement',
        'competency_score__competency__name',
        'competency_score__appraisal__employee__user__username',
    )
    list_select_related = (
        'competency_score__competency',
        'competency_score__appraisal__employee__user',
    )

    def get_readonly_fields(self, request, obj=None):
        if (
            obj
            and obj.competency_score.appraisal.status == 'completed'
            and not request.user.is_superuser
        ):
            return [field.name for field in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)


class AppraisalReturnInline(admin.TabularInline):
    model = AppraisalReturn
    extra = 0
    can_delete = False
    fields = ('reviewer_name', 'stage', 'from_status', 'to_status', 'comment', 'created_at')
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class AppraisalReturnRequestInline(admin.TabularInline):
    model = AppraisalReturnRequest
    extra = 0
    can_delete = False
    fields = (
        'requester',
        'reviewer',
        'stage',
        'from_status',
        'to_status',
        'reason',
        'status',
        'decision_comment',
        'created_at',
        'decided_at',
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class AppraisalTrainingInline(admin.TabularInline):
    model = AppraisalTraining
    extra = 0

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return [field.name for field in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)

    def has_add_permission(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return False
        return super().has_add_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Appraisal)
class AppraisalAdmin(admin.ModelAdmin):
    list_display = ('employee', 'cycle', 'status', 'overall_percentage', 'final_rating')
    list_filter = ('status', 'cycle')
    
    # Auto-search for the people involved
    autocomplete_fields = ['employee', 'supervisor', 'hod']
    
    # Prevent N+1 queries
    list_select_related = ('employee__user', 'supervisor__user', 'cycle')
    
    # Attach the inlines
    inlines = [
        AppraisalTargetInline,
        AppraisalCompetencyScoreInline,
        AppraisalTrainingInline,
        AppraisalReturnInline,
        AppraisalReturnRequestInline,
    ]

    # SECURITY: If the appraisal is completed, HR shouldn't be able to edit it in the admin.
    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status == 'completed' and not request.user.is_superuser:
            return [f.name for f in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'actor_username',
        'actor_role',
        'action',
        'model_name',
        'object_id',
        'note',
        'ip_address',
        'actor_is_superuser',
    )
    list_filter = ('action', 'model_name', 'actor_is_superuser', 'created_at')
    search_fields = ('actor_username', 'model_name', 'object_id', 'object_label')
    date_hierarchy = 'created_at'
    ordering = ('-created_at', '-pk')

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PreviousAppraisal)
class PreviousAppraisalAdmin(admin.ModelAdmin):
    list_display = (
        'employee',
        'appraisal_cycle',
        'status',
        'reviewed_by',
        'reviewed_at',
    )
    list_filter = ('status', 'appraisal_cycle')
    search_fields = (
        'employee__user__username',
        'employee__user__first_name',
        'employee__user__last_name',
    )
    list_select_related = ('employee__user', 'reviewed_by')
    actions = ('approve_selected', 'reject_selected', 'delete_selected')

    @admin.action(description='Approve selected previous appraisals')
    def approve_selected(self, request, queryset):
        self._review_selected(
            request,
            queryset,
            PreviousAppraisal.Status.APPROVED,
        )

    @admin.action(description='Reject selected previous appraisals')
    def reject_selected(self, request, queryset):
        self._review_selected(
            request,
            queryset,
            PreviousAppraisal.Status.REJECTED,
        )

    def _review_selected(self, request, queryset, status):
        reviewed_count = 0
        for appraisal in queryset.filter(status=PreviousAppraisal.Status.PENDING):
            appraisal.status = status
            appraisal.reviewed_by = request.user
            appraisal.reviewed_at = timezone.now()
            appraisal.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
            reviewed_count += 1
        self.message_user(request, f'{reviewed_count} previous appraisal(s) reviewed.')

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def delete_model(self, request, obj):
        file_name = obj.appraisal_file.name
        storage = obj.appraisal_file.storage
        object_label = f'{obj.employee.user.username} - {obj.appraisal_cycle}'

        with transaction.atomic():
            AuditLog.objects.create(
                actor=request.user,
                actor_username=request.user.username,
                actor_role='Superadmin',
                actor_is_superuser=True,
                action='deleted',
                model_name='PreviousAppraisal',
                object_id=str(obj.pk),
                object_label=object_label,
                note='Superuser deleted a previous appraisal and its uploaded file from Django admin.',
            )
            super().delete_model(request, obj)

        try:
            if file_name:
                storage.delete(file_name)
        except Exception:
            logger.exception('Could not remove previous appraisal file %s.', file_name)
            self.message_user(
                request,
                f'{object_label} was deleted, but its stored file could not be removed.',
                level=messages.WARNING,
            )

    def delete_queryset(self, request, queryset):
        for obj in queryset.select_related('employee__user'):
            self.delete_model(request, obj)

    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return []
        return [field.name for field in self.model._meta.fields]
