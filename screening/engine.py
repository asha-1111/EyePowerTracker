"""Server-side test engine.

The whole guided distance visual-acuity test runs in Python. The browser only shows the
symbol image and sends back the user's response. The correct answer is kept in the server
session and is never sent to the browser, so answers cannot be faked from the client.

Supports Tumbling E and the ten Sloan letters (C, D, H, K, N, O, R, S, V, Z).
The 5x5 bitmap renderer is a digital approximation, not a clinically validated
standardized optotype font. The 6/60..6/6 progression and 3-of-5 threshold are preserved.
"""
import random

from .logic import (
    LINE_SYMBOLS,
    LINES,
    PASS_MARK,
    best_line,
    check_rows_for_screen,
    clean_eye,
    line_sizes,
    symbol_size_mm,
)

DIRS = ['right', 'down', 'left', 'up']
ANGLE = {'right': 0, 'down': 90, 'left': 180, 'up': 270}
EYES = ('right', 'left')

BETWEEN, TRIAL, DONE = 'between', 'trial', 'done'

MODE_TUMBLING_E = 'tumbling_e'
MODE_SNELLEN = 'snellen'

# 5x5 bitmap approximations for the ten Sloan letters (not a validated optotype font).
SNELLEN_GRIDS = {
    'C': ['01110', '10001', '10000', '10001', '01110'],
    'D': ['11110', '10001', '10001', '10001', '11110'],
    'H': ['10001', '10001', '11111', '10001', '10001'],
    'K': ['10001', '10010', '11100', '10010', '10001'],
    'N': ['10001', '11001', '10101', '10011', '10001'],
    'O': ['01110', '10001', '10001', '10001', '01110'],
    'R': ['11110', '10001', '11110', '10100', '10010'],
    'S': ['01111', '10000', '01110', '00001', '11110'],
    'V': ['10001', '10001', '10001', '01010', '00100'],
    'Z': ['11111', '00010', '00100', '01000', '11111'],
}
# Canonical Sloan letter inventory; keep this order stable for tests and UI.
SNELLEN_LETTERS = ('C', 'D', 'H', 'K', 'N', 'O', 'R', 'S', 'V', 'Z')


def new_run(dist_m, px_per_mm, calibrated=False, glasses=False, mode=MODE_TUMBLING_E):
    if mode not in (MODE_TUMBLING_E, MODE_SNELLEN):
        mode = MODE_TUMBLING_E
    return {
        'dist': float(dist_m),
        'px': float(px_per_mm),
        'calibrated': bool(calibrated),
        'glasses': bool(glasses),
        'mode': mode,
        'phase': BETWEEN,
        'eye': 0,
        'line': 0,
        'shown': 0,
        'correct': 0,
        'target': None,
        'choices': [],
        'trial': 0,
        'results': {'right': [], 'left': []},
    }


def current_eye(run):
    return EYES[min(run['eye'], len(EYES) - 1)]


def other_eye(run):
    return EYES[1 - min(run['eye'], len(EYES) - 1)]


def status(run):
    return f"{current_eye(run).upper()} eye \u2013 symbol {run['shown'] + 1} of {LINE_SYMBOLS}"


def _new_target(run, rng):
    mode = run.get('mode', MODE_TUMBLING_E)
    if mode == MODE_SNELLEN:
        target = rng.choice(SNELLEN_LETTERS)
        others = [letter for letter in SNELLEN_LETTERS if letter != target]
        distractors = rng.sample(others, 3) if hasattr(rng, 'sample') else others[:3]
        choices = [target] + distractors
        if hasattr(rng, 'shuffle'):
            rng.shuffle(choices)
        run['target'] = target
        run['choices'] = choices
    else:
        run['target'] = rng.choice(DIRS)
        run['choices'] = list(DIRS)
    run['trial'] += 1


def begin_trials(run, rng=random):
    """The user pressed OK after covering the other eye."""
    if run['phase'] != BETWEEN:
        raise ValueError('not waiting to start an eye')
    run['phase'] = TRIAL
    _new_target(run, rng)
    return run


def answer(run, response_value, rng=random):
    """Check one answer and move the test on. Returns the same (updated) dict."""
    mode = run.get('mode', MODE_TUMBLING_E)
    valid_options = SNELLEN_LETTERS if mode == MODE_SNELLEN else DIRS
    if run['phase'] != TRIAL or response_value not in valid_options:
        raise ValueError('no symbol is waiting for an answer')
    if mode == MODE_SNELLEN and run.get('choices') and response_value not in run['choices']:
        raise ValueError('choice not among current options')

    if response_value == run['target']:
        run['correct'] += 1
    run['shown'] += 1
    if run['shown'] < LINE_SYMBOLS:
        _new_target(run, rng)
        return run

    sizes = line_sizes(run['dist'], run['px'])
    run['results'][current_eye(run)].append({'den': LINES[run['line']], 'correct': run['correct']})
    passed = run['correct'] >= PASS_MARK
    run['shown'], run['correct'] = 0, 0
    nxt = run['line'] + 1
    if passed and nxt < len(LINES) and sizes[nxt]['drawable']:
        run['line'] = nxt
        _new_target(run, rng)
    else:
        run['eye'] += 1
        run['line'] = 0
        run['target'] = None
        run['choices'] = []
        run['phase'] = DONE if run['eye'] >= len(EYES) else BETWEEN
    return run


def symbol_px(run):
    """Size in CSS pixels of the symbol on the current line (from distance and calibration)."""
    return symbol_size_mm(LINES[run['line']], run['dist']) * run['px']


def render_e_svg(direction, size_px):
    """SVG of a tumbling E whose bars are size_px / 5 thick, pointing in `direction`."""
    if direction not in DIRS:
        raise ValueError('bad direction')
    s = float(size_px)
    box = s * 1.5
    c = box / 2
    u = s / 5
    x0 = y0 = c - s / 2
    rects = [(x0, y0, u, s)] + [(x0, y0 + k * u, s, u) for k in (0, 2, 4)]
    body = ''.join(
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}"/>'
        for x, y, w, h in rects
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{box:.2f}" height="{box:.2f}" '
        f'viewBox="0 0 {box:.2f} {box:.2f}"><g fill="#0f172a" '
        f'transform="rotate({ANGLE[direction]} {c:.2f} {c:.2f})">{body}</g></svg>'
    )


def render_snellen_svg(letter, size_px):
    """SVG of a 5x5 Sloan-letter bitmap approximation scaled to `size_px`."""
    if letter not in SNELLEN_GRIDS:
        raise ValueError('bad optotype letter')
    s = float(size_px)
    box = s * 1.5
    c = box / 2
    u = s / 5
    x0 = y0 = c - s / 2
    rects = []
    for row_idx, row in enumerate(SNELLEN_GRIDS[letter]):
        for col_idx, cell in enumerate(row):
            if cell == '1':
                rects.append(
                    f'<rect x="{x0 + col_idx * u:.2f}" y="{y0 + row_idx * u:.2f}" '
                    f'width="{u + 0.25:.2f}" height="{u + 0.25:.2f}"/>'
                )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{box:.2f}" height="{box:.2f}" '
        f'viewBox="0 0 {box:.2f} {box:.2f}"><g fill="#0f172a">{"".join(rects)}</g></svg>'
    )


def render_current_symbol_svg(run):
    mode = run.get('mode', MODE_TUMBLING_E)
    size = symbol_px(run)
    if mode == MODE_SNELLEN:
        return render_snellen_svg(run['target'], size)
    return render_e_svg(run['target'], size)


def finish_data(run):
    """Turn a finished run into the fields of a Record (re-validated before saving)."""
    if run['phase'] != DONE:
        raise ValueError('test not finished')
    right = clean_eye(run['results']['right'])
    left = clean_eye(run['results']['left'])
    check_rows_for_screen(right, run['dist'], run['px'])
    check_rows_for_screen(left, run['dist'], run['px'])
    return dict(
        distance_m=run['dist'],
        px_per_mm=run['px'],
        glasses=run['glasses'],
        calibrated=run['calibrated'],
        right_den=best_line(right),
        left_den=best_line(left),
        responses={'right': right, 'left': left, 'mode': run.get('mode', MODE_TUMBLING_E)},
    )
