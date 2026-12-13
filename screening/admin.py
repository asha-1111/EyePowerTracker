from django.contrib import admin

from .models import (
    AstigmatismResult,
    CalibrationRecord,
    ColorVisionResult,
    ContactMessage,
    ContentBlock,
    ExaminationReport,
    ExaminationSession,
    EyeAlignmentResult,
    EyeMovementResult,
    InstructionGuide,
    NearVisionResult,
    PatientProfile,
    Record,
    ScreeningModuleConfig,
    ScreeningRule,
    SymptomAssessment,
    UrgentSymptom,
    VisualAcuityResult,
)

admin.site.site_header = 'EyePowerTracker Clinical Administration'
admin.site.site_title = 'EyePowerTracker Admin'
admin.site.index_title = 'Screening Configuration & Patient Records'


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'lens_type', 'wears_corrective_lenses', 'last_eye_exam_period', 'preferred_distance_m', 'updated_at')
    list_filter = ('wears_corrective_lenses', 'lens_type', 'last_eye_exam_period')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(ExaminationSession)
class ExaminationSessionAdmin(admin.ModelAdmin):
    list_display = ('exam_code', 'user', 'patient_name', 'status', 'current_step', 'urgent_symptoms_flagged', 'started_at', 'completed_at')
    list_filter = ('status', 'urgent_symptoms_flagged', 'uses_glasses', 'consent_accepted')
    search_fields = ('exam_code', 'patient_name', 'user__username')
    readonly_fields = ('exam_code', 'started_at', 'updated_at', 'completed_at', 'consent_timestamp')


@admin.register(CalibrationRecord)
class CalibrationRecordAdmin(admin.ModelAdmin):
    list_display = ('session', 'user', 'distance_m', 'px_per_mm', 'card_calibrated', 'calibration_status', 'created_at')
    list_filter = ('calibration_status', 'card_calibrated', 'is_plausible')
    search_fields = ('session__exam_code', 'user__username')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(VisualAcuityResult)
class VisualAcuityResultAdmin(admin.ModelAdmin):
    list_display = ('session', 'chart_mode', 'right_label', 'left_label', 'glasses_worn', 'follow_up_needed', 'created_at')
    list_filter = ('chart_mode', 'glasses_worn', 'follow_up_needed')
    search_fields = ('session__exam_code', 'session__user__username')
    readonly_fields = ('created_at',)


@admin.register(NearVisionResult)
class NearVisionResultAdmin(admin.ModelAdmin):
    list_display = ('session', 'viewing_distance_cm', 'right_eye_level', 'left_eye_level', 'created_at')
    search_fields = ('session__exam_code',)
    readonly_fields = ('created_at',)


@admin.register(ColorVisionResult)
class ColorVisionResultAdmin(admin.ModelAdmin):
    list_display = ('session', 'correct_count', 'total_plates', 'screening_outcome', 'created_at')
    list_filter = ('screening_outcome',)
    search_fields = ('session__exam_code',)
    readonly_fields = ('created_at',)


@admin.register(AstigmatismResult)
class AstigmatismResultAdmin(admin.ModelAdmin):
    list_display = ('session', 'right_eye_uniform', 'left_eye_uniform', 'created_at')
    list_filter = ('right_eye_uniform', 'left_eye_uniform')
    readonly_fields = ('created_at',)


@admin.register(EyeAlignmentResult)
class EyeAlignmentResultAdmin(admin.ModelAdmin):
    list_display = ('session', 'right_cover_shift', 'left_cover_shift', 'diplopia_reported', 'created_at')
    list_filter = ('diplopia_reported',)
    readonly_fields = ('created_at',)


@admin.register(EyeMovementResult)
class EyeMovementResultAdmin(admin.ModelAdmin):
    list_display = ('session', 'horizontal_smoothness', 'vertical_smoothness', 'discomfort_or_pulling', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(SymptomAssessment)
class SymptomAssessmentAdmin(admin.ModelAdmin):
    list_display = ('session', 'severity_score', 'blurred_vision', 'headaches', 'eye_strain', 'created_at')
    search_fields = ('session__exam_code',)
    readonly_fields = ('severity_score', 'created_at')


@admin.register(ExaminationReport)
class ExaminationReportAdmin(admin.ModelAdmin):
    list_display = ('report_number', 'session', 'user', 'overall_recommendation', 'generated_at')
    list_filter = ('overall_recommendation',)
    search_fields = ('report_number', 'session__exam_code', 'user__username')
    readonly_fields = ('report_number', 'generated_at', 'updated_at')


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    list_display = ('user', 'created', 'right_label', 'left_label', 'distance_m', 'glasses', 'calibrated')
    list_filter = ('glasses', 'calibrated')
    search_fields = ('user__username',)
    readonly_fields = ('created',)


@admin.register(ScreeningRule)
class ScreeningRuleAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'threshold_den', 'eye_difference_lines', 'min_top_line_correct', 'updated')
    readonly_fields = ('updated',)

    def has_add_permission(self, request):
        return not ScreeningRule.objects.exists()


@admin.register(UrgentSymptom)
class UrgentSymptomAdmin(admin.ModelAdmin):
    list_display = ('text', 'active', 'order')
    list_editable = ('active', 'order')
    search_fields = ('text',)


@admin.register(ContentBlock)
class ContentBlockAdmin(admin.ModelAdmin):
    list_display = ('key', 'updated')
    readonly_fields = ('updated',)


@admin.register(ScreeningModuleConfig)
class ScreeningModuleConfigAdmin(admin.ModelAdmin):
    list_display = ('step_order', 'name', 'slug', 'enabled', 'updated_at')
    list_editable = ('enabled',)
    search_fields = ('name', 'slug')


@admin.register(InstructionGuide)
class InstructionGuideAdmin(admin.ModelAdmin):
    list_display = ('title', 'module_slug', 'updated_at')
    search_fields = ('title', 'module_slug')


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('topic', 'name', 'email', 'resolved', 'created_at')
    list_filter = ('resolved',)
    list_editable = ('resolved',)
    search_fields = ('name', 'email', 'topic', 'message')
    readonly_fields = ('created_at',)
