import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .logic import (
    DEFAULT_EYE_DIFF_LINES,
    DEFAULT_MIN_TOP_LINE_CORRECT,
    DEFAULT_THRESHOLD_DEN,
    LINES,
    label,
)


class Record(models.Model):
    """Legacy and core distance visual-acuity screening record."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='records')
    created = models.DateTimeField(auto_now_add=True)
    distance_m = models.FloatField(validators=[MinValueValidator(0.5), MaxValueValidator(6.0)])
    px_per_mm = models.FloatField(validators=[MinValueValidator(1.0), MaxValueValidator(30.0)])
    calibrated = models.BooleanField(default=False)
    glasses = models.BooleanField(default=False)
    right_den = models.IntegerField(null=True, blank=True)
    left_den = models.IntegerField(null=True, blank=True)
    responses = models.JSONField(default=dict)

    class Meta:
        ordering = ['-created']

    @property
    def right_label(self):
        return label(self.right_den)

    @property
    def left_label(self):
        return label(self.left_den)

    def __str__(self):
        when = f'{self.created:%Y-%m-%d %H:%M}' if self.created else 'unsaved'
        return f'{self.user} {when}'


class ScreeningRule(models.Model):
    """Follow-up rules editable by an administrator (Django admin) without touching code."""

    threshold_den = models.PositiveSmallIntegerField(
        default=DEFAULT_THRESHOLD_DEN,
        choices=[(d, f'6/{d}') for d in LINES],
        help_text='Results worse than this suggest an eye examination. '
                  'To be confirmed with an eye-care professional.',
    )
    eye_difference_lines = models.PositiveSmallIntegerField(
        default=DEFAULT_EYE_DIFF_LINES,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
        help_text='Difference between the two eyes (in chart lines) that is flagged.',
    )
    min_top_line_correct = models.PositiveSmallIntegerField(
        default=DEFAULT_MIN_TOP_LINE_CORRECT,
        validators=[MaxValueValidator(5)],
        help_text='Fewer correct answers than this on the largest symbols (out of 5) '
                  'marks the answers as inconsistent.',
    )
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return 'Screening rule'

    @classmethod
    def current(cls):
        return cls.objects.order_by('pk').first() or cls()


class UrgentSymptom(models.Model):
    """Admin-configurable urgent symptoms that halt routine digital screening."""

    text = models.CharField(max_length=200)
    active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'pk']

    def __str__(self):
        return self.text


class ContentBlock(models.Model):
    """Editable educational / instruction text shown on pages."""

    SETUP = 'setup_notes'
    RESULT = 'result_notes'
    PRIVACY = 'privacy_notes'
    SAFETY = 'safety_notes'
    DISCLAIMER = 'medical_disclaimer'
    KEYS = [
        (SETUP, 'Set-up instructions (extra notes)'),
        (RESULT, 'Result page (extra notes)'),
        (PRIVACY, 'Privacy page (extra notes)'),
        (SAFETY, 'Safety information (extra notes)'),
        (DISCLAIMER, 'Medical disclaimer (extra notes)'),
    ]
    key = models.CharField(max_length=30, choices=KEYS, unique=True)
    body = models.TextField(help_text='Plain text. Blank lines start a new paragraph.')
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.get_key_display()

    @classmethod
    def text(cls, key):
        obj = cls.objects.filter(key=key).first()
        return obj.body if obj else ''


class PatientProfile(models.Model):
    """Patient screening profile and display/distance preferences."""

    LENS_NONE = 'none'
    LENS_GLASSES = 'glasses'
    LENS_CONTACTS = 'contacts'
    LENS_BOTH = 'both'
    LENS_CHOICES = [
        (LENS_NONE, 'No corrective lenses'),
        (LENS_GLASSES, 'Eyeglasses'),
        (LENS_CONTACTS, 'Contact lenses'),
        (LENS_BOTH, 'Both glasses and contact lenses'),
    ]

    EXAM_PERIOD_CHOICES = [
        ('unknown', 'Prefer not to say / Unknown'),
        ('within_6m', 'Within the last 6 months'),
        ('6_to_12m', '6 to 12 months ago'),
        ('1_to_2y', '1 to 2 years ago'),
        ('over_2y', 'More than 2 years ago'),
        ('never', 'Never had a formal eye exam'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='patient_profile',
    )
    date_of_birth = models.DateField(null=True, blank=True)
    wears_corrective_lenses = models.BooleanField(default=False)
    lens_type = models.CharField(max_length=20, choices=LENS_CHOICES, default=LENS_NONE)
    last_eye_exam_period = models.CharField(
        max_length=20,
        choices=EXAM_PERIOD_CHOICES,
        default='unknown',
    )
    preferred_distance_m = models.FloatField(
        default=2.0,
        validators=[MinValueValidator(0.5), MaxValueValidator(6.0)],
    )
    previous_screening_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = timezone.localdate()
        years = today.year - self.date_of_birth.year
        if (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day):
            years -= 1
        return max(years, 0)

    def __str__(self):
        return f'Profile: {self.user.username}'


def _default_exam_code():
    return f'EPT-{timezone.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}'


class ExaminationSession(models.Model):
    """Structured multi-module clinic-style eye examination session."""

    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_PAUSED = 'paused'
    STATUS_URGENT_STOPPED = 'urgent_stopped'
    STATUS_COMPLETED = 'completed'
    STATUS_CHOICES = [
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_PAUSED, 'Paused'),
        (STATUS_URGENT_STOPPED, 'Stopped — Urgent Symptoms'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    WORKFLOW_STEPS = [
        'patient_info',
        'consent_safety',
        'instructions',
        'calibration',
        'visual_acuity',
        'near_vision',
        'color_vision',
        'astigmatism',
        'eye_alignment',
        'eye_movement',
        'symptoms',
        'summary',
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='examination_sessions',
    )
    exam_code = models.CharField(max_length=32, unique=True, default=_default_exam_code)
    patient_name = models.CharField(max_length=150, blank=True)
    age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(3), MaxValueValidator(120)],
    )
    uses_glasses = models.BooleanField(default=False)
    previous_screening_info = models.TextField(blank=True)
    relevant_history = models.TextField(blank=True)

    consent_accepted = models.BooleanField(default=False)
    consent_timestamp = models.DateTimeField(null=True, blank=True)
    urgent_symptoms_flagged = models.BooleanField(default=False)
    urgent_symptoms_details = models.JSONField(default=list)
    safety_check_symptoms = models.JSONField(default=list)

    status = models.CharField(
        max_length=24,
        choices=STATUS_CHOICES,
        default=STATUS_IN_PROGRESS,
    )
    current_step = models.CharField(max_length=32, default='patient_info')
    completed_steps = models.JSONField(default=list)

    acuity_record = models.OneToOneField(
        Record,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='examination_session',
    )

    started_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-started_at']
        indexes = [
            models.Index(fields=['user', '-started_at']),
            models.Index(fields=['user', 'status']),
        ]

    def mark_step_done(self, step):
        steps = list(self.completed_steps or [])
        if step not in steps:
            steps.append(step)
            self.completed_steps = steps

    @property
    def progress_percent(self):
        done = len([s for s in (self.completed_steps or []) if s in self.WORKFLOW_STEPS])
        return int(round((done / len(self.WORKFLOW_STEPS)) * 100))

    @property
    def completed_module_count(self):
        module_steps = {
            'calibration',
            'visual_acuity',
            'near_vision',
            'color_vision',
            'astigmatism',
            'eye_alignment',
            'eye_movement',
            'symptoms',
        }
        return len([s for s in (self.completed_steps or []) if s in module_steps])

    def __str__(self):
        return f'{self.exam_code} ({self.user.username})'


class CalibrationRecord(models.Model):
    """Stores physical screen calibration, resolution, pixel density, and viewing distance."""

    STATUS_VALID = 'valid'
    STATUS_UNCALIBRATED = 'uncalibrated'
    STATUS_IMPLAUSIBLE = 'implausible'
    STATUS_INVALID = 'invalid'
    STATUS_CHOICES = [
        (STATUS_VALID, 'Card Calibrated & Valid'),
        (STATUS_UNCALIBRATED, 'Approximate (Uncalibrated)'),
        (STATUS_IMPLAUSIBLE, 'Implausible Pixel Density'),
        (STATUS_INVALID, 'Invalid Calibration'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='calibration',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='calibration_records',
    )
    px_per_mm = models.FloatField(validators=[MinValueValidator(1.0), MaxValueValidator(30.0)])
    distance_m = models.FloatField(validators=[MinValueValidator(0.5), MaxValueValidator(6.0)])
    screen_width_px = models.PositiveIntegerField(default=0)
    screen_height_px = models.PositiveIntegerField(default=0)
    device_pixel_ratio = models.FloatField(default=1.0)
    card_calibrated = models.BooleanField(default=False)
    is_plausible = models.BooleanField(default=True)
    calibration_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_VALID,
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def estimated_ppi(self):
        return round(self.px_per_mm * 25.4, 1)

    def __str__(self):
        return f'Calibration {self.session.exam_code}: {self.px_per_mm:.2f} px/mm @ {self.distance_m:.1f}m'


class VisualAcuityResult(models.Model):
    """Distance visual acuity results for an ExaminationSession."""

    MODE_TUMBLING_E = 'tumbling_e'
    MODE_SNELLEN = 'snellen'
    MODE_CHOICES = [
        (MODE_TUMBLING_E, 'Tumbling E Chart'),
        (MODE_SNELLEN, 'Snellen Optotype Chart'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='visual_acuity',
    )
    record = models.ForeignKey(
        Record,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='acuity_details',
    )
    chart_mode = models.CharField(max_length=20, choices=MODE_CHOICES, default=MODE_TUMBLING_E)
    glasses_worn = models.BooleanField(default=False)
    right_den = models.IntegerField(null=True, blank=True)
    left_den = models.IntegerField(null=True, blank=True)
    right_responses = models.JSONField(default=list)
    left_responses = models.JSONField(default=list)
    warnings = models.JSONField(default=list)
    follow_up_needed = models.BooleanField(default=False)
    follow_up_notes = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def right_label(self):
        return label(self.right_den)

    @property
    def left_label(self):
        return label(self.left_den)

    def __str__(self):
        return f'VA {self.session.exam_code}: R {self.right_label} / L {self.left_label}'


class NearVisionResult(models.Model):
    """Near reading vision screening result at calibrated reading distance."""

    LEVEL_CHOICES = [
        ('N5', 'N5 (Fine print)'),
        ('N6', 'N6 (Small book print)'),
        ('N8', 'N8 (Standard newsprint)'),
        ('N10', 'N10 (Medium print)'),
        ('N12', 'N12 (Large print)'),
        ('N18', 'N18 (Extra-large print)'),
        ('unable', 'Unable to read N18 clearly'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='near_vision',
    )
    viewing_distance_cm = models.PositiveSmallIntegerField(
        default=40,
        validators=[MinValueValidator(25), MaxValueValidator(60)],
    )
    right_eye_level = models.CharField(max_length=20, choices=LEVEL_CHOICES)
    left_eye_level = models.CharField(max_length=20, choices=LEVEL_CHOICES)
    both_eyes_level = models.CharField(max_length=20, choices=LEVEL_CHOICES, blank=True)
    right_verification_passed = models.BooleanField(default=False)
    left_verification_passed = models.BooleanField(default=False)
    responses = models.JSONField(default=dict)
    summary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Near {self.session.exam_code}: R {self.right_eye_level} / L {self.left_eye_level}'


class ColorVisionResult(models.Model):
    """Original Ishihara-style color plate screening result."""

    OUTCOME_TYPICAL = 'typical_screening'
    OUTCOME_REVIEW = 'review_suggested'
    OUTCOME_CHOICES = [
        (OUTCOME_TYPICAL, 'All screening plates identified as expected'),
        (OUTCOME_REVIEW, 'Some screening plates missed — clinical color vision check suggested'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='color_vision',
    )
    total_plates = models.PositiveSmallIntegerField(default=8)
    correct_count = models.PositiveSmallIntegerField(default=0)
    incorrect_count = models.PositiveSmallIntegerField(default=0)
    plate_responses = models.JSONField(default=list)
    screening_outcome = models.CharField(
        max_length=32,
        choices=OUTCOME_CHOICES,
        default=OUTCOME_TYPICAL,
    )
    summary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Color {self.session.exam_code}: {self.correct_count}/{self.total_plates}'


class AstigmatismResult(models.Model):
    """Radial fan / clock-dial astigmatism screening observation."""

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='astigmatism',
    )
    right_eye_uniform = models.BooleanField(default=True)
    right_darker_axis = models.CharField(max_length=60, blank=True)
    left_eye_uniform = models.BooleanField(default=True)
    left_darker_axis = models.CharField(max_length=60, blank=True)
    observations = models.JSONField(default=dict)
    summary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Astigmatism {self.session.exam_code}'


class EyeAlignmentResult(models.Model):
    """Guided cover/uncover alignment observation."""

    SHIFT_CHOICES = [
        ('none', 'No apparent shift observed'),
        ('inward', 'Apparent inward shift observed'),
        ('outward', 'Apparent outward shift observed'),
        ('vertical', 'Apparent vertical shift observed'),
        ('unsure', 'Unsure / Difficult to observe'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='alignment',
    )
    right_cover_shift = models.CharField(max_length=20, choices=SHIFT_CHOICES, default='none')
    left_cover_shift = models.CharField(max_length=20, choices=SHIFT_CHOICES, default='none')
    diplopia_reported = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    summary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Alignment {self.session.exam_code}'


class EyeMovementResult(models.Model):
    """Guided horizontal and vertical eye movement screening."""

    QUALITY_CHOICES = [
        ('smooth', 'Smooth tracking without discomfort'),
        ('jerky', 'Felt uneven or jerky'),
        ('limited', 'Felt restricted or hard to follow'),
        ('discomfort', 'Caused eye strain or pulling discomfort'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='movement',
    )
    horizontal_smoothness = models.CharField(max_length=20, choices=QUALITY_CHOICES, default='smooth')
    vertical_smoothness = models.CharField(max_length=20, choices=QUALITY_CHOICES, default='smooth')
    discomfort_or_pulling = models.BooleanField(default=False)
    double_vision_during_tracking = models.BooleanField(default=False)
    observations = models.JSONField(default=dict)
    summary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Movement {self.session.exam_code}'


class SymptomAssessment(models.Model):
    """Structured symptom frequency questionnaire."""

    FREQ_NEVER = 'never'
    FREQ_OCCASIONALLY = 'occasionally'
    FREQ_FREQUENTLY = 'frequently'
    FREQ_ALWAYS = 'always'
    FREQ_CHOICES = [
        (FREQ_NEVER, 'Never'),
        (FREQ_OCCASIONALLY, 'Occasionally'),
        (FREQ_FREQUENTLY, 'Frequently'),
        (FREQ_ALWAYS, 'Always'),
    ]
    FREQ_SCORE = {
        FREQ_NEVER: 0,
        FREQ_OCCASIONALLY: 1,
        FREQ_FREQUENTLY: 2,
        FREQ_ALWAYS: 3,
    }

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='symptoms',
    )
    blurred_vision = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    headaches = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    eye_strain = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    dryness = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    redness = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    double_vision = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    light_sensitivity = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    reading_difficulties = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    night_vision_difficulties = models.CharField(max_length=20, choices=FREQ_CHOICES, default=FREQ_NEVER)
    additional_notes = models.TextField(blank=True)
    severity_score = models.PositiveSmallIntegerField(default=0)
    summary_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def compute_severity_score(self):
        fields = [
            self.blurred_vision,
            self.headaches,
            self.eye_strain,
            self.dryness,
            self.redness,
            self.double_vision,
            self.light_sensitivity,
            self.reading_difficulties,
            self.night_vision_difficulties,
        ]
        return sum(self.FREQ_SCORE.get(val, 0) for val in fields)

    def __str__(self):
        return f'Symptoms {self.session.exam_code} (score {self.severity_score})'


class ExaminationReport(models.Model):
    """Formal compiled screening report linked to an ExaminationSession."""

    REC_ROUTINE = 'routine'
    REC_FOLLOW_UP = 'follow_up_recommended'
    REC_URGENT = 'urgent_care'
    REC_CHOICES = [
        (REC_ROUTINE, 'Routine periodic eye check-up'),
        (REC_FOLLOW_UP, 'In-person optometrist/ophthalmologist evaluation recommended'),
        (REC_URGENT, 'Prompt / urgent clinical eye evaluation advised'),
    ]

    session = models.OneToOneField(
        ExaminationSession,
        on_delete=models.CASCADE,
        related_name='report',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='examination_reports',
    )
    report_number = models.CharField(max_length=40, unique=True)
    overall_recommendation = models.CharField(
        max_length=32,
        choices=REC_CHOICES,
        default=REC_ROUTINE,
    )
    recommendations = models.JSONField(default=list)
    not_assessed_items = models.JSONField(default=list)
    generated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Report {self.report_number}'


class ScreeningModuleConfig(models.Model):
    """Admin-managed configuration for each examination module."""

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    step_order = models.PositiveSmallIntegerField(default=1)
    enabled = models.BooleanField(default=True)
    description = models.TextField(blank=True)
    limitations = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['step_order', 'pk']

    def __str__(self):
        return f'{self.step_order}. {self.name}'


class InstructionGuide(models.Model):
    """Admin-managed patient instructions and safety notices per module."""

    module_slug = models.SlugField(unique=True)
    title = models.CharField(max_length=150)
    steps_text = models.TextField()
    safety_notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class ContactMessage(models.Model):
    """Support/help inquiries submitted via Contact & Help page."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    topic = models.CharField(max_length=120)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    resolved = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.topic} ({self.email})'
