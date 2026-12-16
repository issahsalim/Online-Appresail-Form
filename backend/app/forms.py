# yourapp/forms.py
import zipfile

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.utils import timezone
from django.db.models.functions import Lower, Upper
from .models import (
    Appraisal,
    AppraisalTraining,
    AppraisalTarget,
    AppraisalCompetencyScore,
    AppraisalCompetencyStatementScore,
    Competency,
    Department,
    KeyResultArea,
    EmployeeProfile,
    SupervisorReporting,
    AppraisalCycle,
    PreviousAppraisal,
    StaffId,
    MIN_PREVIOUS_APPRAISAL_YEAR,
)


class StaffLoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Staff ID',
        widget=forms.TextInput(attrs={
            # 'autofocus': True,
            'autocomplete': 'username',
            'placeholder': 'Enter your Staff ID',
        }),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'current-password',
            'placeholder': 'Enter your password',
        }),
    )


class StaffIdEntryForm(forms.Form):
    staff_id = forms.CharField(max_length=100, label='Staff ID', widget=forms.TextInput(attrs={'autofocus': True, 'placeholder': 'MCH-123456'}))
    email = forms.EmailField(label='Email Address', widget=forms.EmailInput(attrs={'placeholder': 'you@example.com'}))

    def __init__(self, *args, exclude_pk=None, exclude_user_pk=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.exclude_pk = exclude_pk
        self.exclude_user_pk = exclude_user_pk
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'

    def clean_staff_id(self):
        staff_id = self.cleaned_data['staff_id'].strip()
        staff_ids = StaffId.objects.annotate(
            normalized_name=Upper('name'),
        ).filter(normalized_name=staff_id.upper())
        if self.exclude_pk is not None:
            staff_ids = staff_ids.exclude(pk=self.exclude_pk)
        if staff_ids.exists():
            raise ValidationError('This Staff ID is already assigned to another staff member.')

        users = get_user_model().objects.annotate(
            normalized_username=Upper('username'),
        ).filter(normalized_username=staff_id.upper())
        if self.exclude_user_pk is not None:
            users = users.exclude(pk=self.exclude_user_pk)
        if users.exists():
            raise ValidationError('This Staff ID is already used by an account.')
        return staff_id

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        staff_ids = StaffId.objects.exclude(email='').annotate(
            normalized_email=Lower('email'),
        ).filter(normalized_email=email)
        if self.exclude_pk is not None:
            staff_ids = staff_ids.exclude(pk=self.exclude_pk)
        if staff_ids.exists():
            raise ValidationError('This email address is already assigned to another staff member.')
        return email


class StaffIdUploadForm(forms.Form):
    file = forms.FileField(label='CSV or Excel file')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['file'].widget.attrs['class'] = 'form-control'

    def clean_file(self):
        uploaded_file = self.cleaned_data['file']
        if uploaded_file.size > 5 * 1024 * 1024:
            raise ValidationError('The file must be smaller than 5 MB.')
        if not uploaded_file.name.lower().endswith(('.csv', '.xlsx')):
            raise ValidationError('Upload a .csv or .xlsx file.')
        return uploaded_file


class RegistrationStaffIdForm(forms.Form):
    staff_id = forms.CharField(max_length=100, label='Staff ID')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['staff_id'].widget.attrs['class'] = 'form-control'

    def clean_staff_id(self):
        staff_id = self.cleaned_data['staff_id'].strip()
        approved_staff_id = StaffId.objects.filter(
            name__iexact=staff_id,
        ).first()
        if not approved_staff_id:
            raise ValidationError(
                'This Staff ID has not been added by HR. Contact HR for assistance.'
            )
        if (
            approved_staff_id.registered_user_id
            or get_user_model().objects.filter(
                username__iexact=approved_staff_id.name,
            ).exists()
        ):
            raise ValidationError(
                'An account already exists for this Staff ID. Please sign in or reset your password.'
            )
        if not approved_staff_id.email:
            raise ValidationError(
                'HR has not added a work email for this Staff ID. Contact HR for assistance.'
            )
        self.approved_staff_id = approved_staff_id
        return staff_id


class RegistrationCodeForm(forms.Form):
    code = forms.RegexField(
        regex=r'^\d{6}$',
        label='Email verification code',
        error_messages={'invalid': 'Enter the 6-digit code from your work email.'},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['code'].widget.attrs.update({
            'class': 'form-control staff-registration-code-input',
            'data-code-pin-input': '',
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
            'maxlength': '6',
        })


class PasswordResetRequestForm(forms.Form):
    staff_id = forms.CharField(max_length=100, label='Staff ID')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['staff_id'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'username',
        })

    def clean_staff_id(self):
        return self.cleaned_data['staff_id'].strip()


class PasswordResetAnswerForm(forms.Form):
    security_answer = forms.CharField(
        max_length=200,
        label='Your security answer',
        strip=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'

    def clean_security_answer(self):
        answer = self.cleaned_data['security_answer'].strip().casefold()
        if len(answer) < 2:
            raise ValidationError('Enter your answer with at least 2 characters.')
        return answer


class PasswordResetCodeForm(forms.Form):
    code = forms.RegexField(
        regex=r'^\d{6}$',
        label='Email verification code',
        error_messages={'invalid': 'Enter the 6-digit code sent to your work email.'},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['code'].widget.attrs.update({
            'class': 'form-control password-reset-code-input',
            'data-code-pin-input': '',
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
            'maxlength': '6',
        })


class EmployeeRegistrationForm(forms.Form):
    first_name = forms.CharField(max_length=150, label='First name')
    last_name = forms.CharField(max_length=150, label='Surname')
    other_names = forms.CharField(max_length=150, required=False, label='Other names')
    title = forms.ChoiceField(
        choices=[('', 'Select title')] + EmployeeProfile.TITLE_CHOICES,
        required=False,
    )
    other_title = forms.CharField(max_length=50, required=False, label='Other title')
    gender = forms.ChoiceField(
        choices=[('', 'Select gender')] + EmployeeProfile.GENDER_CHOICES,
        required=False,
    )
    department = forms.ModelChoiceField(
        queryset=Department.objects.order_by('name'),
        required=False,
    )
    job_title = forms.CharField(max_length=150, required=False, label='Job title')
    appointment_to_present_grade_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Date of appointment to present grade',
    )
    security_question = forms.ChoiceField(
        choices=[('', 'Choose a security question')]
        + EmployeeProfile.SECURITY_QUESTION_CHOICES,
        label='Security question',
    )
    security_answer = forms.CharField(max_length=200, label='Your answer')
    password = forms.CharField(widget=forms.PasswordInput, label='Create password')
    password_confirm = forms.CharField(
        widget=forms.PasswordInput,
        label='Confirm password',
    )

    def __init__(self, *args, staff_id='', **kwargs):
        super().__init__(*args, **kwargs)
        self.staff_id = staff_id
        for field in self.fields.values():
            field.widget.attrs['class'] = (
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            )

    def clean_security_answer(self):
        answer = self.cleaned_data['security_answer'].strip().casefold()
        if len(answer) < 2:
            raise ValidationError('Enter an answer with at least 2 characters.')
        return answer

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password_confirm = cleaned_data.get('password_confirm')
        if password and password_confirm and password != password_confirm:
            self.add_error('password_confirm', 'The passwords do not match.')
        if password:
            user_model = get_user_model()
            try:
                validate_password(password, user_model(username=self.staff_id))
            except ValidationError as error:
                self.add_error('password', error)
        return cleaned_data


class PreviousAppraisalUploadForm(forms.ModelForm):
    MAX_FILE_SIZE = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx'}
    PDF_SIGNATURE = b'%PDF-'
    DOC_SIGNATURE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'

    class Meta:
        model = PreviousAppraisal
        fields = ['appraisal_cycle', 'appraisal_file']
        labels = {
            'appraisal_cycle': 'Appraisal year',
            'appraisal_file': 'Appraisal file',
        }
        widgets = {
            'appraisal_cycle': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. 2025',
                'min': MIN_PREVIOUS_APPRAISAL_YEAR,
            }),
            'appraisal_file': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['appraisal_cycle'].min_value = MIN_PREVIOUS_APPRAISAL_YEAR
        self.fields['appraisal_cycle'].widget.attrs['min'] = MIN_PREVIOUS_APPRAISAL_YEAR
        self.fields['appraisal_cycle'].widget.attrs['max'] = (
            timezone.localdate().year - 1
        )
        self.fields['appraisal_cycle'].help_text = (
            f'Enter a year from {MIN_PREVIOUS_APPRAISAL_YEAR} through the previous year.'
        )

    def clean_appraisal_file(self):
        uploaded_file = self.cleaned_data['appraisal_file']
        extension = uploaded_file.name.lower().rsplit('.', 1)
        extension = f'.{extension[-1]}' if len(extension) == 2 else ''
        if extension not in self.ALLOWED_EXTENSIONS:
            raise ValidationError('Upload a PDF, DOC, or DOCX file.')
        if uploaded_file.size > self.MAX_FILE_SIZE:
            raise ValidationError('The file must be 10 MB or smaller.')

        uploaded_file.seek(0)
        signature = uploaded_file.read(8)
        uploaded_file.seek(0)
        if extension == '.pdf' and not signature.startswith(self.PDF_SIGNATURE):
            raise ValidationError('This file does not appear to be a valid PDF.')
        if extension == '.doc' and signature != self.DOC_SIGNATURE:
            raise ValidationError('This file does not appear to be a valid DOC document.')
        if extension == '.docx':
            try:
                with zipfile.ZipFile(uploaded_file) as document:
                    valid_docx = 'word/document.xml' in document.namelist()
            except (OSError, zipfile.BadZipFile):
                valid_docx = False
            finally:
                uploaded_file.seek(0)
            if not valid_docx:
                raise ValidationError('This file does not appear to be a valid DOCX document.')

        return uploaded_file


class AppraisalCycleForm(forms.ModelForm):
    class Meta:
        model = AppraisalCycle
        fields = ['year', 'report_period_from', 'report_period_to', 'is_active']
        widgets = {
            'year': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. 2026',
                'inputmode': 'numeric',
            }),
            'report_period_from': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'report_period_to': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }
        labels = {
            'year': 'Appraisal cycle year',
            'report_period_from': 'Report period starts',
            'report_period_to': 'Report period ends',
            'is_active': 'Make this cycle active',
        }
        help_texts = {
            'year': 'Use a unique year for this appraisal cycle.',
            'report_period_from': 'Set both dates to control the cycle window. The end date must be after the start date.',
            'report_period_to': 'Set both dates to control the cycle window. The end date must be after the start date.',
            'is_active': 'Employees and reviewers can work on active cycles.',
        }

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('report_period_from')
        end_date = cleaned_data.get('report_period_to')
        if bool(start_date) != bool(end_date):
            self.add_error(
                'report_period_to',
                'Set both the start and end dates, or leave both blank.',
            )
        elif start_date and end_date and end_date <= start_date:
            self.add_error(
                'report_period_to',
                'The end date must be after the start date.',
            )
        return cleaned_data



class UserProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, label='First Name')
    last_name = forms.CharField(max_length=150, label='Surname')
    title = forms.ChoiceField(
        choices=[('', 'Select title')] + EmployeeProfile.TITLE_CHOICES,
        required=False,
    )
    other_title = forms.CharField(required=False, max_length=50)
    other_names = forms.CharField(required=False, max_length=150)
    gender = forms.ChoiceField(
        choices=[('', 'Select gender')] + EmployeeProfile.GENDER_CHOICES,
        required=False,
    )
    mobile_contact = forms.CharField(required=False, max_length=30)
    job_title = forms.CharField(required=False, max_length=150)
    appointment_to_present_grade_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    class Meta:
        model = get_user_model()
        fields = ['first_name', 'last_name', 'email']
        labels = {
            'first_name': 'First name',
            'last_name': 'Surname',
            'email': 'Email Address',
        }

    field_order = [
        'title', 'other_title', 'first_name', 'last_name', 'other_names',
        'mobile_contact', 'gender', 'email', 'job_title',
        'appointment_to_present_grade_date',
    ]

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile
        self.fields['title'].label = 'Title'
        self.fields['other_title'].label = 'Other title (specify)'
        self.fields['other_names'].label = 'Other Name(s)'
        self.fields['gender'].label = 'Gender'
        self.fields['mobile_contact'].label = 'Mobile Contact'
        self.fields['job_title'].label = 'Present job title/position'
        self.fields['appointment_to_present_grade_date'].label = (
            'Date of appointment to present grade'
        )
        self.fields['other_title'].widget.attrs.update({
            'class': 'profile-other-title-input',
            'placeholder': 'Specify your title',
        })
        self.fields['title'].widget.attrs.update({
            'class': 'profile-title-select',
            'data-other-title-target': 'other-title-field',
        })
        if profile:
            for field in (
                'title',
                'other_title',
                'other_names',
                'mobile_contact',
                'gender',
                'job_title',
                'appointment_to_present_grade_date',
            ):
                self.fields[field].initial = getattr(profile, field)

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit and self.profile:
            for field in (
                'title',
                'other_title',
                'other_names',
                'mobile_contact',
                'gender',
                'job_title',
                'appointment_to_present_grade_date',
            ):
                setattr(self.profile, field, self.cleaned_data[field])
            self.profile.save(update_fields=[
                'title',
                'other_title',
                'other_names',
                'mobile_contact',
                'gender',
                'job_title',
                'appointment_to_present_grade_date',
            ])
        return user


class ProfilePhotoForm(forms.ModelForm):
    profile_photo = forms.ImageField(
        label='Profile photo',
        required=True,
        widget=forms.ClearableFileInput(attrs={
            'accept': 'image/*',
            'class': 'profile-photo-input',
        }),
    )

    class Meta:
        model = EmployeeProfile
        fields = ['profile_photo']

    def clean_profile_photo(self):
        photo = self.cleaned_data['profile_photo']
        if photo.size > 5 * 1024 * 1024:
            raise ValidationError('Profile photos must be 5 MB or smaller.')
        return photo


class AppraisalEmployeeInfoForm(forms.ModelForm):
    class Meta:
        model = Appraisal
        fields = [
            'employee_title',
            'employee_other_title',
            'employee_first_name',
            'employee_last_name',
            'employee_other_names',
            'employee_gender',
            'employee_job_title',
            'employee_department',
            'employee_appointment_to_present_grade_date',
            'employee_comments',
        ]
        labels = {
            'employee_title': 'Title',
            'employee_other_title': 'Other title (specify)',
            'employee_first_name': 'First name',
            'employee_last_name': 'Surname',
            'employee_other_names': 'Other name(s)',
            'employee_gender': 'Gender',
            'employee_job_title': 'Present job title/position',
            'employee_department': 'Department / unit',
            'employee_appointment_to_present_grade_date':
                'Date of appointment to present grade',
            'employee_comments': "Appraisee's comments on overall assessment",
        }
        widgets = {
            'employee_appointment_to_present_grade_date': forms.DateInput(
                attrs={'type': 'date'},
            ),
            'employee_comments': forms.Textarea(attrs={'rows': 5}),
        }

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['employee_title'].required = False
        self.fields['employee_gender'].required = False
        self.fields['employee_other_title'].required = False
        self.fields['employee_first_name'].required = False
        self.fields['employee_last_name'].required = False
        self.fields['employee_other_names'].required = False
        self.fields['employee_job_title'].required = False
        self.fields['employee_department'].required = False
        self.fields['employee_appointment_to_present_grade_date'].required = False
        self.fields['employee_department'].queryset = Department.objects.order_by('name')
        profile_values = {}
        if profile:
            profile_values = {
                'employee_title': profile.title,
                'employee_other_title': profile.other_title,
                'employee_first_name': profile.user.first_name,
                'employee_last_name': profile.user.last_name,
                'employee_other_names': profile.other_names,
                'employee_gender': profile.gender,
                'employee_job_title': profile.job_title,
                'employee_department': profile.department,
                'employee_appointment_to_present_grade_date':
                    profile.appointment_to_present_grade_date,
            }

        for field_name in self.fields:
            field = self.fields[field_name]
            instance_value = getattr(self.instance, field_name)
            if field_name == 'employee_comments':
                if instance_value:
                    self.initial[field_name] = instance_value
                continue
            if field_name == 'employee_department':
                has_appraisal_value = bool(
                    self.instance.employee_department_id
                    or self.instance.employee_department_name
                )
                profile_value = profile_values.get(field_name)
                initial_value = (
                    self.instance.employee_department
                    if self.instance.employee_department_id
                    else profile_value if not has_appraisal_value else None
                )
            else:
                has_appraisal_value = bool(instance_value)
                profile_value = profile_values.get(field_name)
                initial_value = instance_value or profile_value

            if initial_value not in (None, ''):
                self.initial[field_name] = initial_value
            if has_appraisal_value or profile_value not in (None, ''):
                field.disabled = True

    def save(self, commit=True):
        appraisal = super().save(commit=commit)
        if commit and appraisal.employee_department_id:
            appraisal.employee_department_name = appraisal.employee_department.name
            appraisal.save(update_fields=['employee_department_name'])
        return appraisal


class AppraisalTrainingForm(forms.ModelForm):
    class Meta:
        model = AppraisalTraining
        fields = ['institution', 'date', 'programme']
        widgets = {'date': forms.DateInput(attrs={'type': 'date'})}


AppraisalTrainingFormSet = forms.inlineformset_factory(
    Appraisal,
    AppraisalTraining,
    form=AppraisalTrainingForm,
    extra=4,
    max_num=4,
    can_delete=False,
)


class HRSupervisorAssignmentForm(forms.Form):
    department = forms.ModelChoiceField(queryset=Department.objects.order_by('name'))
    supervisor = forms.ModelChoiceField(
        queryset=EmployeeProfile.objects.none(),
        error_messages={'invalid_choice': "Choose a supervisor from the selected department."},
        label='Department reviewer for everyone in this department',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        department_id = self.data.get('department') or self.initial.get('department')
        if department_id:
            self.fields['supervisor'].queryset = EmployeeProfile.objects.filter(
                department_id=department_id,
                role='Supervisor',
            ).select_related('user').order_by('user__username')
        self.fields['department'].widget.attrs['class'] = 'form-select'
        self.fields['supervisor'].widget.attrs['class'] = 'form-select'

    def clean(self):
        cleaned_data = super().clean()
        department = cleaned_data.get('department')
        supervisor = cleaned_data.get('supervisor')

        if department and supervisor and supervisor.department_id != department.id:
            self.add_error('supervisor', "Choose a reviewer from the selected department.")
        if supervisor and supervisor.role != 'Supervisor':
            self.add_error('supervisor', "Choose a user with the Supervisor role.")

        return cleaned_data


class HRDepartmentHodAssignmentForm(forms.Form):
    department = forms.ModelChoiceField(
        queryset=Department.objects.order_by('name'),
        label='Department',
    )
    hod = forms.ModelChoiceField(
        queryset=EmployeeProfile.objects.filter(role='HOD').select_related(
            'user',
        ).order_by('department__name', 'user__username'),
        label='Head of Department',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-select'


class SupervisorReportingForm(forms.Form):
    supervisor = forms.ModelChoiceField(
        queryset=EmployeeProfile.objects.filter(role='Supervisor').select_related('user').order_by(
            'department__name', 'user__username',
        ),
        label='Supervisor who needs an HOD',
    )
    manager = forms.ModelChoiceField(
        queryset=EmployeeProfile.objects.filter(role='HOD').select_related('user').order_by(
            'department__name', 'user__username',
        ),
        label='Their Head of Department',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-select'

    def clean(self):
        cleaned_data = super().clean()
        supervisor = cleaned_data.get('supervisor')
        manager = cleaned_data.get('manager')
        if supervisor and manager:
            existing_line = SupervisorReporting.objects.filter(
                supervisor=supervisor,
            ).first()
            line = existing_line or SupervisorReporting(
                supervisor=supervisor,
                manager=manager,
            )
            line.manager = manager
            if supervisor.pk == manager.pk:
                self.add_error('manager', 'A supervisor cannot report to themselves.')
            else:
                try:
                    line.clean()
                except ValidationError as error:
                    field_errors = (
                        error.error_dict.get('manager', [])
                        if hasattr(error, 'error_dict')
                        else error.error_list
                    )
                    for field_error in field_errors:
                        self.add_error('manager', field_error.message)
        return cleaned_data


# ==========================================
# 1. EMPLOYEE FORM (Section 1 & 2)
# ==========================================
class TargetForm(forms.ModelForm):
    key_result_area = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'off',
            'placeholder': 'Type or choose a key result area',
        }),
    )

    class Meta:
        model = AppraisalTarget
        # Only the employee's fields
        fields = ['key_result_area', 'target_description', 'resources_required']
        widgets = {
            'target_description': forms.Textarea(attrs={'rows': 3}),
            'resources_required': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, department=None, **kwargs):
        super().__init__(*args, **kwargs)
        options = []
        if department is not None:
            areas = KeyResultArea.objects.filter(department=department).order_by('title')
            seen_options = set()
            for area in areas:
                for option in area.option_list:
                    normalized_option = option.casefold()
                    if normalized_option not in seen_options:
                        options.append(option)
                        seen_options.add(normalized_option)
        self.key_result_area_options = options
        self.fields['key_result_area'].widget.attrs['list'] = (
            f'id_{self.add_prefix("key_result_area")}-options'
        )

class EmployeeTargetFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        selected_areas = [
            form.cleaned_data.get('key_result_area', '').strip().casefold()
            for form in self.forms
            if form.cleaned_data.get('key_result_area')
        ]
        if len(selected_areas) != len(set(selected_areas)):
            raise ValidationError(
                'Choose each key result area only once in this appraisal.'
            )

        if self.data.get('action') != 'submit':
            return

        if not any(
            form.cleaned_data.get('key_result_area')
            and form.cleaned_data.get('target_description')
            for form in self.forms
        ):
            raise ValidationError(
                'Add at least one key result area and its target before submitting.'
            )


# We use Django's FormSet to allow the employee to add multiple targets at once
TargetFormSet = forms.inlineformset_factory(
    Appraisal, 
    AppraisalTarget, 
    form=TargetForm, 
    formset=EmployeeTargetFormSet,
    extra=5, 
    max_num=5, 
    can_delete=False
)


class EmployeeCompetencySelectionForm(forms.Form):
    competencies = forms.ModelMultipleChoiceField(
        queryset=Competency.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Select the competencies that apply to your role.",
    )
    competency_statements = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        competencies = Competency.objects.all()
        self.fields['competencies'].queryset = competencies
        self.competency_groups = [
            {
                'competency': competency,
                'statements': [
                    {
                        'value': f'{competency.id}:{index}',
                        'text': statement,
                    }
                    for index, statement in enumerate(competency.description_items)
                ],
            }
            for competency in competencies
        ]
        self.fields['competency_statements'].choices = [
            (statement['value'], f"{group['competency'].name}: {statement['text']}")
            for group in self.competency_groups
            for statement in group['statements']
        ]


# ==========================================
# 2. SUPERVISOR FORM (Mid-Year & End-Year Scoring)
# ==========================================
class SupervisorTargetForm(forms.ModelForm):
    class Meta:
        model = AppraisalTarget
        # Supervisor can ONLY touch the mid-year and end-year fields
        fields = ['mid_year_progress', 'mid_year_remark', 'end_year_assessment', 'end_year_score', 'end_year_comment']
        widgets = {
            'end_year_score': forms.NumberInput(attrs={'min': 1, 'max': 5}),
        }


class HODAppraisalTargetScoringForm(forms.ModelForm):
    class Meta:
        model = AppraisalTarget
        fields = [
            'end_year_assessment',
            'end_year_score',
            'end_year_comment',
        ]
        widgets = {
            'end_year_score': forms.NumberInput(attrs={'min': 1, 'max': 5}),
        }


class AppraiserReviewForm(forms.ModelForm):
    class Meta:
        model = Appraisal
        fields = [
            'supervisor_comments',
            'career_development_plan',
            'assessment_decision',
        ]
        labels = {
            'supervisor_comments': "Appraiser's comments on work plan achievements",
            'career_development_plan': 'Training and development - comments and plan',
            'assessment_decision': "Assessment of appraisee's potential",
        }
        widgets = {
            'supervisor_comments': forms.Textarea(attrs={'rows': 8}),
            'career_development_plan': forms.Textarea(attrs={'rows': 6}),
            'assessment_decision': forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['supervisor_comments'].required = False
        self.fields['career_development_plan'].required = False
        self.fields['assessment_decision'].required = False


class SupervisorCompetencyForm(forms.ModelForm):
    class Meta:
        model = AppraisalCompetencyScore
        # Supervisor scores the competencies
        fields = ['mid_year_progress', 'mid_year_remark']


class SupervisorCompetencyStatementForm(forms.ModelForm):
    class Meta:
        model = AppraisalCompetencyStatementScore
        fields = ['end_year_score']
        widgets = {
            'end_year_score': forms.RadioSelect(
                choices=[(i, str(i)) for i in range(1, 6)],
                attrs={'class': 'score-radio-options'},
            ),
        }


# ==========================================
# 3. HOD & HR COMMENT FORMS
# ==========================================
class HODCommentForm(forms.ModelForm):
    class Meta:
        model = Appraisal
        fields = ['hod_comments']
        widgets = {
            'hod_comments': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Enter your HOD comments here...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['hod_comments'].required = True

class HRCommentForm(forms.ModelForm):
    class Meta:
        model = Appraisal
        fields = ['hr_comments']
        widgets = {
            'hr_comments': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Enter final HR comments here...'}),
        }


class AppraisalReturnForm(forms.Form):
    comment = forms.CharField(
        label="Reason for returning this appraisal",
        min_length=5,
        widget=forms.Textarea(attrs={
            'rows': 4,
            'class': 'form-control',
            'placeholder': 'Explain what must be corrected before this appraisal can continue.',
        }),
    )


class AppraisalReturnRequestForm(forms.Form):
    reason = forms.CharField(
        label='Why are you requesting this appraisal back?',
        min_length=5,
        widget=forms.Textarea(attrs={
            'rows': 4,
            'class': 'form-control',
            'placeholder': 'Explain what needs to be corrected.',
        }),
    )


class AppraisalReturnDecisionForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            ('', 'Select a decision'),
            ('approved', 'Approve'),
            ('rejected', 'Reject'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    decision_comment = forms.CharField(
        label='Feedback for the requester',
        required=False,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'class': 'form-control',
            'placeholder': 'Explain your decision. Feedback is required when rejecting.',
        }),
    )


# Add this to the bottom of forms.py
SupervisorTargetFormSet = forms.inlineformset_factory(
    Appraisal, 
    AppraisalTarget, 
    form=SupervisorTargetForm, 
    extra=0, # 0 means don't show empty rows; only show the targets the employee created
    can_delete=False
)

HODAppraisalTargetScoringFormSet = forms.inlineformset_factory(
    Appraisal,
    AppraisalTarget,
    form=HODAppraisalTargetScoringForm,
    extra=0,
    can_delete=False,
)

SupervisorCompetencyFormSet = forms.inlineformset_factory(
    Appraisal, 
    AppraisalCompetencyScore, 
    form=SupervisorCompetencyForm, 
    extra=0, 
    can_delete=False
)

SupervisorCompetencyStatementFormSet = forms.modelformset_factory(
    AppraisalCompetencyStatementScore,
    form=SupervisorCompetencyStatementForm,
    extra=0,
)
