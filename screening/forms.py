from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import (
    AstigmatismResult,
    ContactMessage,
    ExaminationSession,
    EyeAlignmentResult,
    EyeMovementResult,
    NearVisionResult,
    PatientProfile,
    SymptomAssessment,
)
from .services.modules import ASTIGMATISM_AXIS_CHOICES


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=False, help_text='Optional. Used for password recovery.')
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')


class ProfileUpdateForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    date_of_birth = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    wears_corrective_lenses = forms.BooleanField(required=False)
    lens_type = forms.ChoiceField(choices=PatientProfile.LENS_CHOICES, required=False)
    last_eye_exam_period = forms.ChoiceField(choices=PatientProfile.EXAM_PERIOD_CHOICES, required=False)
    preferred_distance_m = forms.FloatField(min_value=0.5, max_value=6.0, required=False)
    previous_screening_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
    )

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        if dob and dob > timezone.localdate():
            raise forms.ValidationError('Date of birth cannot be in the future.')
        return dob


class AccountSettingsForm(forms.Form):
    preferred_distance_m = forms.FloatField(min_value=0.5, max_value=6.0)
    wears_corrective_lenses = forms.BooleanField(required=False)
    lens_type = forms.ChoiceField(choices=PatientProfile.LENS_CHOICES)
    last_eye_exam_period = forms.ChoiceField(choices=PatientProfile.EXAM_PERIOD_CHOICES)


class PatientInfoForm(forms.ModelForm):
    class Meta:
        model = ExaminationSession
        fields = [
            'patient_name',
            'age',
            'uses_glasses',
            'previous_screening_info',
            'relevant_history',
        ]
        widgets = {
            'previous_screening_info': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Optional: last eye test date or notes'}),
            'relevant_history': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Optional: known vision history (e.g., nearsightedness, dry eyes)'}),
        }

    def clean_patient_name(self):
        name = (self.cleaned_data.get('patient_name') or '').strip()
        if len(name) < 2:
            raise forms.ValidationError('Please enter a patient display name (at least 2 characters).')
        return name


class NearVisionForm(forms.Form):
    viewing_distance_cm = forms.IntegerField(min_value=25, max_value=60, initial=40)
    right_eye_level = forms.ChoiceField(choices=NearVisionResult.LEVEL_CHOICES)
    left_eye_level = forms.ChoiceField(choices=NearVisionResult.LEVEL_CHOICES)
    both_eyes_level = forms.ChoiceField(choices=NearVisionResult.LEVEL_CHOICES, required=False)
    right_verification_answer = forms.CharField(max_length=20, required=False)
    left_verification_answer = forms.CharField(max_length=20, required=False)


class AstigmatismForm(forms.Form):
    right_eye_uniform = forms.ChoiceField(
        choices=[('yes', 'Yes — all lines look equally sharp and dark'), ('no', 'No — some lines appear darker or sharper')],
        widget=forms.RadioSelect,
    )
    right_darker_axis = forms.ChoiceField(choices=ASTIGMATISM_AXIS_CHOICES, required=False)
    left_eye_uniform = forms.ChoiceField(
        choices=[('yes', 'Yes — all lines look equally sharp and dark'), ('no', 'No — some lines appear darker or sharper')],
        widget=forms.RadioSelect,
    )
    left_darker_axis = forms.ChoiceField(choices=ASTIGMATISM_AXIS_CHOICES, required=False)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 2}))


class EyeAlignmentForm(forms.ModelForm):
    class Meta:
        model = EyeAlignmentResult
        fields = ['right_cover_shift', 'left_cover_shift', 'diplopia_reported', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 2}),
        }


class EyeMovementForm(forms.ModelForm):
    class Meta:
        model = EyeMovementResult
        fields = [
            'horizontal_smoothness',
            'vertical_smoothness',
            'discomfort_or_pulling',
            'double_vision_during_tracking',
        ]


class SymptomAssessmentForm(forms.ModelForm):
    class Meta:
        model = SymptomAssessment
        fields = [
            'blurred_vision',
            'headaches',
            'eye_strain',
            'dryness',
            'redness',
            'double_vision',
            'light_sensitivity',
            'reading_difficulties',
            'night_vision_difficulties',
            'additional_notes',
        ]
        widgets = {
            'additional_notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Any additional context or timing of symptoms'}),
        }


class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'topic', 'message']
        widgets = {
            'message': forms.Textarea(attrs={'rows': 4, 'placeholder': 'How can we help you?'}),
        }
