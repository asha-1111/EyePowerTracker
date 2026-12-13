"""Digital screening modules: Near Vision, Color Vision (original algorithmic plates),
Astigmatism radial fan, Eye Alignment, Eye Movement, and Symptom Assessment.

Every module strictly respects clinical screening boundaries: no diagnosis, no prescription,
and explicit digital/screen limitations.
"""
import math
import random

# ---------------- Near Vision ----------------

NEAR_LEVELS = [
    {'code': 'N18', 'pt': 18, 'label': 'N18 — Extra-large print', 'sample': 'Focus gently on the bright morning horizon.'},
    {'code': 'N12', 'pt': 12, 'label': 'N12 — Large print', 'sample': 'Clear reading comfort depends on even lighting.'},
    {'code': 'N10', 'pt': 10, 'label': 'N10 — Medium print', 'sample': 'Keep a steady 40 cm distance from the display.'},
    {'code': 'N8', 'pt': 8, 'label': 'N8 — Standard newsprint', 'sample': 'Hold your palm lightly over the non-tested eye.'},
    {'code': 'N6', 'pt': 6, 'label': 'N6 — Small book print', 'sample': 'Balanced screen contrast supports crisp letters.'},
    {'code': 'N5', 'pt': 5, 'label': 'N5 — Fine print', 'sample': 'Verify tiny details without leaning closer.'},
]
NEAR_CODE_ORDER = [item['code'] for item in NEAR_LEVELS] + ['unable']

NEAR_VERIFICATION_WORDS = {
    'right': {'prompt': 'BLUE HARBOR 47', 'answer': '47'},
    'left': {'prompt': 'GREEN MEADOW 83', 'answer': '83'},
}


def interpret_near_vision(right_level, left_level, viewing_distance_cm, right_verified, left_verified):
    """Return human-readable summary for near reading screening."""
    fine_levels = {'N5', 'N6', 'N8'}
    notes = []
    if right_level == 'unable' or left_level == 'unable':
        notes.append(
            'Difficulty reading even the largest near-print size (N18) was reported. '
            'Check reading lighting, lenses, and viewing distance, and consider an optometry visit.'
        )
    elif right_level in fine_levels and left_level in fine_levels:
        notes.append(
            f'Both eyes reported comfortable near reading down to {right_level} (right) and '
            f'{left_level} (left) at {viewing_distance_cm} cm.'
        )
    else:
        notes.append(
            f'Near reading threshold was recorded as {right_level} (right eye) and '
            f'{left_level} (left eye) at {viewing_distance_cm} cm. Consider a near-vision evaluation '
            'with an eye-care professional if reading smaller print feels straining.'
        )
    if not (right_verified and left_verified):
        notes.append('One or both near-reading verification numbers were not confirmed accurately.')
    notes.append(
        'Limitation: Screen size, pixel density, font antialiasing, and exact viewing distance '
        'affect browser-based near text rendering.'
    )
    return ' '.join(notes)


# ---------------- Original Algorithmic Color Vision Plates ----------------
# Original 7x5 bitmap digits for rendering non-copyrighted dot-mosaic screening plates.
DIGIT_BITMAPS = {
    '2': [
        '01110',
        '10001',
        '00001',
        '00110',
        '01000',
        '10000',
        '11111',
    ],
    '3': [
        '11110',
        '00001',
        '00001',
        '01110',
        '00001',
        '00001',
        '11110',
    ],
    '5': [
        '11111',
        '10000',
        '10000',
        '11110',
        '00001',
        '00001',
        '11110',
    ],
    '6': [
        '01110',
        '10000',
        '10000',
        '11110',
        '10001',
        '10001',
        '01110',
    ],
    '7': [
        '11111',
        '00001',
        '00010',
        '00100',
        '01000',
        '01000',
        '01000',
    ],
    '8': [
        '01110',
        '10001',
        '10001',
        '01110',
        '10001',
        '10001',
        '01110',
    ],
    '9': [
        '01110',
        '10001',
        '10001',
        '01111',
        '00001',
        '00001',
        '01110',
    ],
    '4': [
        '10001',
        '10001',
        '10001',
        '11111',
        '00001',
        '00001',
        '00001',
    ],
}

# Original plate specifications (control + red-green & blue-yellow contrast pairs).
COLOR_PLATES = [
    {
        'id': 'plate_ctrl',
        'title': 'Demonstration Plate',
        'category': 'control',
        'expected': '8',
        'fg_palette': ['#e76f51', '#f4a261', '#e07a5f'],
        'bg_palette': ['#2a9d8f', '#48cae4', '#52b788'],
    },
    {
        'id': 'plate_rg_1',
        'title': 'Red-Green Screening Plate A',
        'category': 'red_green',
        'expected': '5',
        'fg_palette': ['#c95b4b', '#d9725b', '#b84a39'],
        'bg_palette': ['#6f9c5b', '#87ad6d', '#7da465'],
    },
    {
        'id': 'plate_rg_2',
        'title': 'Red-Green Screening Plate B',
        'category': 'red_green',
        'expected': '3',
        'fg_palette': ['#7aa35b', '#8ab069', '#6c9451'],
        'bg_palette': ['#cc6d52', '#db8063', '#bd5f47'],
    },
    {
        'id': 'plate_rg_3',
        'title': 'Red-Green Screening Plate C',
        'category': 'red_green',
        'expected': '6',
        'fg_palette': ['#d0674e', '#de7a5e', '#bf5640'],
        'bg_palette': ['#7c9d67', '#8fae78', '#6e8d5b'],
    },
    {
        'id': 'plate_rg_4',
        'title': 'Red-Green Screening Plate D',
        'category': 'red_green',
        'expected': '9',
        'fg_palette': ['#729c5c', '#82aa6c', '#638b4f'],
        'bg_palette': ['#cb6c54', '#d87e66', '#ba5d47'],
    },
    {
        'id': 'plate_rg_5',
        'title': 'Red-Green Screening Plate E',
        'category': 'red_green',
        'expected': '2',
        'fg_palette': ['#c8634a', '#d7775c', '#b7523c'],
        'bg_palette': ['#7b9e6a', '#8dae7b', '#6d8e5d'],
    },
    {
        'id': 'plate_by_1',
        'title': 'Blue-Yellow Screening Plate A',
        'category': 'blue_yellow',
        'expected': '7',
        'fg_palette': ['#5b7ec9', '#6e90d9', '#4a6db8'],
        'bg_palette': ['#b8a556', '#c7b568', '#a89447'],
    },
    {
        'id': 'plate_by_2',
        'title': 'Blue-Yellow Screening Plate B',
        'category': 'blue_yellow',
        'expected': '4',
        'fg_palette': ['#c2aa55', '#d0b968', '#b09746'],
        'bg_palette': ['#6182c4', '#7596d4', '#5070b2'],
    },
]

PLATE_BY_ID = {plate['id']: plate for plate in COLOR_PLATES}


def _digit_mask(digit_char, x_norm, y_norm):
    """Map normalized plate coordinates [-1, 1] onto the 7x5 digit bitmap."""
    rows = DIGIT_BITMAPS[digit_char]
    # Fit digit comfortably inside [-0.52, 0.52] x [-0.62, 0.62]
    col_f = (x_norm + 0.45) / 0.90 * 5.0
    row_f = (y_norm + 0.58) / 1.16 * 7.0
    col = int(math.floor(col_f))
    row = int(math.floor(row_f))
    if 0 <= row < 7 and 0 <= col < 5:
        return rows[row][col] == '1'
    return False


def render_color_plate_svg(plate_id, size=280):
    """Generate an original pseudoisochromatic dot-mosaic SVG plate on the fly."""
    plate = PLATE_BY_ID.get(plate_id)
    if not plate:
        raise ValueError('Unknown color plate id')

    rng = random.Random(f'ept-plate-{plate_id}')
    radius_outer = size * 0.47
    cx = cy = size / 2.0

    dots = []
    # Deterministic jittered concentric/hex grid so dots never overlap heavily
    step = size / 24.0
    for gy in range(-11, 12):
        for gx in range(-11, 12):
            px = cx + gx * step + rng.uniform(-step * 0.24, step * 0.24)
            py = cy + gy * step + rng.uniform(-step * 0.24, step * 0.24)
            dx = px - cx
            dy = py - cy
            dist = math.hypot(dx, dy)
            r_dot = rng.uniform(step * 0.30, step * 0.44)
            if dist + r_dot > radius_outer:
                continue
            x_norm = dx / radius_outer
            y_norm = dy / radius_outer
            in_digit = _digit_mask(plate['expected'], x_norm, y_norm)
            color = rng.choice(plate['fg_palette'] if in_digit else plate['bg_palette'])
            dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r_dot:.1f}" fill="{color}"/>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-label="Color screening dot mosaic plate">'
        f'<circle cx="{cx}" cy="{cy}" r="{radius_outer + 4:.1f}" fill="#f8fafc" stroke="#e2e8f0" stroke-width="2"/>'
        f'{"".join(dots)}</svg>'
    )


def randomized_plate_order(seed=None):
    """Return control plate first followed by randomized screening plates."""
    ctrl = [COLOR_PLATES[0]['id']]
    rest = [p['id'] for p in COLOR_PLATES[1:]]
    rng = random.Random(seed) if seed is not None else random
    rng.shuffle(rest)
    return ctrl + rest


def evaluate_color_vision(submitted_map):
    """Validate submitted answers dict {plate_id: answer_str} and summarize screening."""
    plate_responses = []
    correct_count = 0
    for plate in COLOR_PLATES:
        pid = plate['id']
        raw = str(submitted_map.get(pid, '')).strip()
        is_correct = raw == plate['expected']
        if is_correct:
            correct_count += 1
        plate_responses.append({
            'plate_id': pid,
            'title': plate['title'],
            'category': plate['category'],
            'submitted': raw or 'Not entered',
            'correct': is_correct,
        })
    total = len(COLOR_PLATES)
    incorrect_count = total - correct_count
    if incorrect_count == 0:
        outcome = 'typical_screening'
        summary = (
            f'Identified all {total} digital color-screening plates as expected. '
            'Note: Digital screens vary in color calibration and gamut, so this cannot rule out subtle color-vision deficiencies.'
        )
    else:
        outcome = 'review_suggested'
        summary = (
            f'Identified {correct_count} of {total} digital color-screening plates ({incorrect_count} missed). '
            'Consider a standardized physical Ishihara or anomaloscope color-vision test with an eye-care professional, '
            'as screen color reproduction and blue-light filters can also affect digital results.'
        )
    return {
        'total_plates': total,
        'correct_count': correct_count,
        'incorrect_count': incorrect_count,
        'plate_responses': plate_responses,
        'screening_outcome': outcome,
        'summary_text': summary,
    }


# ---------------- Astigmatism Radial Fan SVG ----------------

ASTIGMATISM_AXIS_CHOICES = [
    ('', 'All lines look equally sharp and dark'),
    ('vertical_12_6', 'Vertical lines (12 to 6 o\'clock / ~90°) appear darker'),
    ('horizontal_3_9', 'Horizontal lines (3 to 9 o\'clock / ~180°) appear darker'),
    ('diagonal_1_7', 'Diagonal lines (1 to 7 o\'clock / ~60°) appear darker'),
    ('diagonal_2_8', 'Diagonal lines (2 to 8 o\'clock / ~30°) appear darker'),
    ('diagonal_10_4', 'Diagonal lines (10 to 4 o\'clock / ~150°) appear darker'),
    ('diagonal_11_5', 'Diagonal lines (11 to 5 o\'clock / ~120°) appear darker'),
    ('multiple', 'Multiple groups appear uneven or blurry'),
]


def render_astigmatism_dial_svg(size=320):
    """Generate a crisp radial fan / clock-dial SVG chart for astigmatism screening."""
    cx = cy = size / 2.0
    r_inner = size * 0.08
    r_outer = size * 0.39
    r_label = size * 0.45
    lines = []
    labels = []
    for hour in range(12):
        angle_deg = hour * 30 - 90
        rad = math.radians(angle_deg)
        x1 = cx + r_inner * math.cos(rad)
        y1 = cy + r_inner * math.sin(rad)
        x2 = cx + r_outer * math.cos(rad)
        y2 = cy + r_outer * math.sin(rad)
        lines.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="#0f172a" stroke-width="2.4" stroke-linecap="round"/>'
        )
        lx = cx + r_label * math.cos(rad)
        ly = cy + r_label * math.sin(rad) + 4
        clock_num = 12 if hour == 0 else hour
        labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" '
            f'font-family="sans-serif" font-size="12" font-weight="700" fill="#475569">{clock_num}</text>'
        )
    # Add intermediate 15-degree rays in the upper semicircle fan for finer comparison
    for deg in range(-75, 90, 30):
        rad = math.radians(deg - 90)
        x1 = cx + r_inner * math.cos(rad)
        y1 = cy + r_inner * math.sin(rad)
        x2 = cx + r_outer * math.cos(rad)
        y2 = cy + r_outer * math.sin(rad)
        lines.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="#0f172a" stroke-width="1.8" stroke-linecap="round"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-label="Astigmatism radial clock-dial chart">'
        f'<circle cx="{cx}" cy="{cy}" r="{r_outer + 6:.1f}" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>'
        f'{"".join(lines)}'
        f'<circle cx="{cx}" cy="{cy}" r="5" fill="#18a69e"/>'
        f'{"".join(labels)}</svg>'
    )


def summarize_astigmatism(right_uniform, right_axis, left_uniform, left_axis):
    parts = []
    if right_uniform:
        parts.append('Right eye: all radial lines reported as equally sharp.')
    else:
        parts.append(f'Right eye: uneven line contrast reported ({right_axis or "axis noted"}).')
    if left_uniform:
        parts.append('Left eye: all radial lines reported as equally sharp.')
    else:
        parts.append(f'Left eye: uneven line contrast reported ({left_axis or "axis noted"}).')
    if not right_uniform or not left_uniform:
        parts.append(
            'Uneven line sharpness on a radial chart can occur with uncorrected astigmatism or screen viewing angles; '
            'clinical refraction is needed to determine whether cylindrical correction is required.'
        )
    parts.append('Limitation: This is not a refraction test and cannot determine cylinder (CYL) power or axis.')
    return ' '.join(parts)


def summarize_alignment(right_shift, left_shift, diplopia):
    parts = []
    if right_shift == 'none' and left_shift == 'none' and not diplopia:
        parts.append('No self-observed eye shift or double vision reported during the guided cover/uncover check.')
    else:
        if right_shift != 'none':
            parts.append(f'Right-eye cover observation noted: {right_shift}.')
        if left_shift != 'none':
            parts.append(f'Left-eye cover observation noted: {left_shift}.')
        if diplopia:
            parts.append('Double vision (diplopia) was reported during alignment check.')
        parts.append('Consider an in-person binocular vision and cover-test assessment by an optometrist or orthoptist.')
    parts.append(
        'Limitation: Reliable cover/uncover alignment assessment requires trained clinical observation and cannot be measured by a browser.'
    )
    return ' '.join(parts)


def summarize_movement(horizontal, vertical, discomfort, diplopia):
    parts = []
    if horizontal == 'smooth' and vertical == 'smooth' and not discomfort and not diplopia:
        parts.append('Horizontal and vertical tracking were reported as smooth without discomfort or double vision.')
    else:
        parts.append(f'Horizontal tracking: {horizontal}; Vertical tracking: {vertical}.')
        if discomfort:
            parts.append('Eye strain or pulling discomfort was reported during movement.')
        if diplopia:
            parts.append('Double vision was reported while tracking.')
        parts.append('A clinical ocular motility examination is recommended if movement symptoms persist.')
    parts.append(
        'Limitation: A browser cannot track eye muscles objectively or diagnose ocular motility disorders.'
    )
    return ' '.join(parts)


def summarize_symptoms(assessment):
    score = assessment.compute_severity_score()
    frequent_items = []
    labels = {
        'blurred_vision': 'blurred vision',
        'headaches': 'headaches',
        'eye_strain': 'eye strain',
        'dryness': 'eye dryness',
        'redness': 'redness',
        'double_vision': 'double vision',
        'light_sensitivity': 'light sensitivity',
        'reading_difficulties': 'reading difficulties',
        'night_vision_difficulties': 'night vision difficulties',
    }
    for field, title in labels.items():
        val = getattr(assessment, field)
        if val in ('frequently', 'always'):
            frequent_items.append(f'{title} ({val})')

    if score == 0:
        return 'No recurring ocular symptoms reported across the 9-item questionnaire.'
    if frequent_items:
        return (
            f'Symptom severity score: {score}/27. Frequent or constant symptoms reported: '
            + ', '.join(frequent_items)
            + '. Discuss persistent symptoms with an eye-care professional.'
        )
    return (
        f'Symptom severity score: {score}/27. Mild or occasional visual comfort symptoms reported; '
        'monitor comfort and mention ongoing symptoms at your next eye exam.'
    )
