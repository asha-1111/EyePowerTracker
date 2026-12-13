"""Pure screening logic (no database, no request objects) so it is easy to unit-test."""
import math

LINES = [60, 36, 24, 18, 12, 9, 6]     # Snellen denominators, largest symbols first
PASS_MARK = 3                           # a line is passed with at least 3 of 5 correct
LINE_SYMBOLS = 5
MIN_PX = 10                             # smallest symbol (in CSS px) we trust the screen to draw

DEFAULT_THRESHOLD_DEN = 12              # "worse than 6/12" suggests an eye examination
DEFAULT_EYE_DIFF_LINES = 2              # difference between eyes (in lines) that is flagged
DEFAULT_MIN_TOP_LINE_CORRECT = 4        # fewer correct on the largest symbols = inconsistent

PX_RANGE = (1, 30)                      # accepted CSS px per mm
DIST_RANGE = (0.5, 6)                   # accepted viewing distance in metres
PLAUSIBLE_PX_PER_MM = (2.5, 9.0)        # typical real screens; outside this we warn


def valid_setup(dist_m, px_per_mm):
    """True when calibration and distance are inside the accepted ranges (NaN fails)."""
    return (PX_RANGE[0] <= px_per_mm <= PX_RANGE[1]
            and DIST_RANGE[0] <= dist_m <= DIST_RANGE[1])


def plausible_calibration(px_per_mm):
    return PLAUSIBLE_PX_PER_MM[0] <= px_per_mm <= PLAUSIBLE_PX_PER_MM[1]


def symbol_size_mm(den, dist_m):
    """Height of a 6/den symbol at dist_m: 5 arcminutes for 6/6, scaled by den/6."""
    five_arcmin = math.radians(5 / 60)
    return 2 * dist_m * 1000 * math.tan(five_arcmin / 2) * den / 6


def line_sizes(dist_m, px_per_mm):
    out = []
    for den in LINES:
        px = symbol_size_mm(den, dist_m) * px_per_mm
        out.append({'den': den, 'size_px': round(px, 1), 'drawable': px >= MIN_PX})
    return out


def finest_drawable(sizes):
    drawable = [s['den'] for s in sizes if s['drawable']]
    return drawable[-1] if drawable else None


def clean_eye(rows):
    """Validate one eye's responses exactly as the test produces them.

    The test shows lines from largest to smallest and only moves on after a pass,
    so every row except the last must be a pass and rows must be consecutive.
    """
    if not isinstance(rows, list) or not rows:
        raise ValueError('no data')
    clean, seen = [], set()
    for r in rows:
        den, correct = int(r['den']), int(r['correct'])
        if den not in LINES or den in seen or not 0 <= correct <= LINE_SYMBOLS:
            raise ValueError('bad data')
        seen.add(den)
        clean.append({'den': den, 'correct': correct})
    clean.sort(key=lambda r: LINES.index(r['den']))
    if [r['den'] for r in clean] != LINES[:len(clean)]:
        raise ValueError('lines out of sequence')
    if any(r['correct'] < PASS_MARK for r in clean[:-1]):
        raise ValueError('test cannot continue after a failed line')
    return clean


def check_rows_for_screen(rows, dist_m, px_per_mm):
    """Reject responses for lines the screen could not draw, or a test that stopped early."""
    sizes = line_sizes(dist_m, px_per_mm)
    drawable = [s['den'] for s in sizes if s['drawable']]
    if not drawable:
        raise ValueError('screen cannot draw any line')
    if any(r['den'] not in drawable for r in rows):
        raise ValueError('line not drawable on this screen')
    last = rows[-1]
    if last['correct'] >= PASS_MARK and last['den'] != drawable[-1]:
        raise ValueError('test ended early')


def best_line(rows):
    best = None
    for den in LINES:
        row = next((r for r in rows if r['den'] == den), None)
        if row is None or row['correct'] < PASS_MARK:
            break
        best = den
    return best


def top_line_correct(rows):
    return rows[0]['correct'] if rows else None


def inconsistent_eyes(responses, min_top_correct=DEFAULT_MIN_TOP_LINE_CORRECT):
    """Eyes whose answers look unreliable: too many mistakes on the largest symbols."""
    out = []
    for eye in ('right', 'left'):
        top = top_line_correct(responses.get(eye, []))
        if top is not None and top < min_top_correct:
            out.append(eye)
    return tuple(out)


def limited_by_screen(den, sizes):
    """True if the eye passed every line this screen can draw, but finer lines exist."""
    finest = finest_drawable(sizes)
    has_undrawable = any(not s['drawable'] for s in sizes)
    return has_undrawable and den is not None and den == finest


def label(den):
    return f'6/{den}' if den else 'worse than 6/60'


def rank(den):
    return LINES.index(den) if den else len(LINES)


def explain(den):
    if den is None:
        return ('You could not reliably read even the largest symbols at this distance. '
                'This can be caused by a set-up problem, so please check the set-up and try again.')
    text = (f'6/{den} means that at 6 metres you saw what a person with typical vision '
            f'can see at {den} metres. 6/6 is considered typical. '
            'A bigger second number means the symbols had to be bigger for you to see them.')
    return text


def follow_up(right, left, threshold=DEFAULT_THRESHOLD_DEN,
              diff_lines=DEFAULT_EYE_DIFF_LINES, inconsistent=()):
    worse = lambda d: d is None or d > threshold
    notes = []
    if worse(right) or worse(left):
        notes.append(f'At least one eye is worse than 6/{threshold}. Consider an eye examination.')
    if abs(rank(right) - rank(left)) >= diff_lines:
        notes.append('There is a large difference between your eyes. Consider an eye examination.')
    if inconsistent:
        eyes = ' and '.join(inconsistent)
        notes.append(f'Your answers for the {eyes} eye were inconsistent (many mistakes on the '
                     'largest symbols), so the result may not be reliable. Try again carefully; '
                     'if it keeps happening, consider an eye examination.')
    needs = bool(notes)
    if not needs:
        notes.append('Within the screening threshold. Regular eye check-ups are still recommended.')
    return needs, notes
