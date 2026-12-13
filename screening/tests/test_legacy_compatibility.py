import json

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .. import engine, logic
from ..models import ContentBlock, Record, ScreeningRule, UrgentSymptom
from ..views import GUEST_KEY, RUN_KEY, SESSION_OK

PX = 3.78       # roughly a 96 dpi desktop screen (CSS px per mm)
DIST = 2


def rows(*pairs):
    return [{'den': d, 'correct': c} for d, c in pairs]


class SymbolSizeTests(SimpleTestCase):
    def test_6_6_symbol_at_6m_is_about_8_7mm(self):
        self.assertAlmostEqual(logic.symbol_size_mm(6, 6), 8.727, places=2)

    def test_size_scales_with_line_and_distance(self):
        self.assertAlmostEqual(logic.symbol_size_mm(60, 2), 10 * logic.symbol_size_mm(6, 2))
        self.assertAlmostEqual(logic.symbol_size_mm(6, 4), 2 * logic.symbol_size_mm(6, 2))

    def test_all_lines_drawable_at_2m(self):
        self.assertTrue(all(s['drawable'] for s in logic.line_sizes(2, PX)))

    def test_finest_lines_not_drawable_at_1m(self):
        sizes = logic.line_sizes(1, PX)
        self.assertEqual([s['den'] for s in sizes if not s['drawable']], [9, 6])
        self.assertEqual(logic.finest_drawable(sizes), 12)

    def test_valid_setup_ranges(self):
        self.assertTrue(logic.valid_setup(2, 3.78))
        self.assertFalse(logic.valid_setup(99, 3.78))
        self.assertFalse(logic.valid_setup(2, -5))
        self.assertFalse(logic.valid_setup(2, float('nan')))


class ScoringTests(SimpleTestCase):
    def test_best_line_stops_at_first_failed_line(self):
        self.assertEqual(logic.best_line(rows((60, 5), (36, 4), (24, 3), (18, 2))), 24)

    def test_best_line_none_when_first_line_failed(self):
        self.assertIsNone(logic.best_line(rows((60, 2))))

    def test_best_line_full_marks(self):
        self.assertEqual(logic.best_line(rows(*[(d, 5) for d in logic.LINES])), 6)

    def test_labels(self):
        self.assertEqual(logic.label(12), '6/12')
        self.assertEqual(logic.label(None), 'worse than 6/60')

    def test_clean_eye_accepts_test_output(self):
        self.assertEqual(len(logic.clean_eye(rows((60, 5), (36, 3), (24, 1)))), 3)

    def test_clean_eye_rejects_bad_data(self):
        bad = [
            [], 'x', rows((7, 3)), rows((60, 6)), rows((60, -1)),
            rows((60, 5), (60, 5)),                 # duplicate line
            rows((36, 5)),                          # skipped the first line
            rows((60, 2), (36, 5)),                 # continued after a failed line
        ]
        for case in bad:
            with self.assertRaises((ValueError, TypeError), msg=str(case)):
                logic.clean_eye(case)

    def test_rows_for_screen_rejects_undrawable_line(self):
        r = logic.clean_eye(rows(*[(d, 5) for d in logic.LINES]))
        with self.assertRaises(ValueError):
            logic.check_rows_for_screen(r, 1, PX)   # 6/9 and 6/6 cannot be drawn at 1 m

    def test_rows_for_screen_rejects_test_that_ended_early(self):
        with self.assertRaises(ValueError):
            logic.check_rows_for_screen(rows((60, 5), (36, 4)), DIST, PX)

    def test_rows_for_screen_accepts_failed_last_line(self):
        logic.check_rows_for_screen(rows((60, 5), (36, 2)), DIST, PX)

    def test_limited_by_screen(self):
        sizes = logic.line_sizes(1, PX)
        self.assertTrue(logic.limited_by_screen(12, sizes))
        self.assertFalse(logic.limited_by_screen(24, sizes))
        self.assertFalse(logic.limited_by_screen(6, logic.line_sizes(2, PX)))


class FollowUpTests(SimpleTestCase):
    def test_good_result_needs_no_follow_up(self):
        needs, notes = logic.follow_up(6, 9)
        self.assertFalse(needs)
        self.assertIn('Within the screening threshold', notes[0])

    def test_worse_than_threshold(self):
        needs, notes = logic.follow_up(18, 6)
        self.assertTrue(needs)
        self.assertIn('worse than 6/12', notes[0])

    def test_none_counts_as_worse(self):
        self.assertTrue(logic.follow_up(None, 6)[0])

    def test_large_difference_between_eyes(self):
        needs, notes = logic.follow_up(6, 12)           # 6 -> 12 is two lines apart
        self.assertTrue(needs)
        self.assertTrue(any('large difference' in n for n in notes))

    def test_threshold_is_configurable(self):
        self.assertFalse(logic.follow_up(18, 18, threshold=24)[0])

    def test_inconsistent_answers_flag(self):
        resp = {'right': rows((60, 2)), 'left': rows((60, 5), (36, 5))}
        self.assertEqual(logic.inconsistent_eyes(resp), ('right',))
        needs, notes = logic.follow_up(6, 6, inconsistent=('right',))
        self.assertTrue(needs)
        self.assertTrue(any('inconsistent' in n for n in notes))

    def test_explain_mentions_distance(self):
        self.assertIn('12 metres', logic.explain(12))
        self.assertIn('set-up', logic.explain(None))


class SequenceRng:
    """Stand-in for `random`: returns the given directions in order (for repeatable tests)."""
    def __init__(self, *dirs):
        self.dirs = list(dirs)

    def choice(self, options):
        return self.dirs.pop(0) if self.dirs else options[0]


def play_line(run, n_correct):
    """Answer the five symbols of the current line with n_correct right answers."""
    for i in range(5):
        wrong = engine.DIRS[(engine.DIRS.index(run['target']) + 1) % 4]
        engine.answer(run, run['target'] if i < n_correct else wrong)


class EngineTests(SimpleTestCase):
    def fresh(self, dist=DIST):
        return engine.begin_trials(engine.new_run(dist, PX, True, False))

    def test_new_run_waits_for_the_user_to_cover_an_eye(self):
        run = engine.new_run(DIST, PX)
        self.assertEqual(run['phase'], engine.BETWEEN)
        self.assertIsNone(run['target'])
        self.assertEqual(engine.current_eye(run), 'right')
        self.assertEqual(engine.other_eye(run), 'left')

    def test_cannot_answer_before_starting_or_with_a_bad_direction(self):
        with self.assertRaises(ValueError):
            engine.answer(engine.new_run(DIST, PX), 'up')
        with self.assertRaises(ValueError):
            engine.answer(self.fresh(), 'sideways')

    def test_correct_and_wrong_answers_are_counted(self):
        run = engine.begin_trials(engine.new_run(DIST, PX), SequenceRng('up', 'up', 'up'))
        engine.answer(run, 'up', SequenceRng('up'))
        engine.answer(run, 'left', SequenceRng('up'))
        self.assertEqual((run['shown'], run['correct']), (2, 1))

    def test_status_text(self):
        self.assertEqual(engine.status(self.fresh()), 'RIGHT eye \u2013 symbol 1 of 5')

    def test_passing_a_line_moves_to_the_next_line(self):
        run = self.fresh()
        play_line(run, 3)
        self.assertEqual((run['phase'], run['line']), (engine.TRIAL, 1))
        self.assertEqual(run['results']['right'], rows((60, 3)))

    def test_failing_a_line_ends_that_eye(self):
        run = self.fresh()
        play_line(run, 5)
        play_line(run, 2)
        self.assertEqual(run['phase'], engine.BETWEEN)
        self.assertEqual((run['eye'], run['line'], run['target']), (1, 0, None))
        self.assertEqual(run['results']['right'], rows((60, 5), (36, 2)))

    def test_full_test_for_both_eyes(self):
        run = self.fresh()
        play_line(run, 5); play_line(run, 4); play_line(run, 1)         # right eye -> 6/36
        engine.begin_trials(run)
        play_line(run, 5); play_line(run, 5); play_line(run, 5); play_line(run, 2)   # left eye -> 6/24
        self.assertEqual(run['phase'], engine.DONE)
        data = engine.finish_data(run)
        self.assertEqual((data['right_den'], data['left_den']), (36, 24))
        self.assertTrue(data['calibrated'])
        self.assertFalse(data['glasses'])

    def test_test_stops_at_finest_line_the_screen_can_draw(self):
        run = self.fresh(dist=1)                       # 6/9 and 6/6 cannot be drawn at 1 m
        for _ in range(5):                             # 6/60, 36, 24, 18, 12
            play_line(run, 5)
        self.assertEqual(run['phase'], engine.BETWEEN)
        self.assertEqual(run['results']['right'][-1]['den'], 12)

    def test_finish_data_needs_a_finished_test(self):
        with self.assertRaises(ValueError):
            engine.finish_data(self.fresh())

    def test_symbol_size_follows_the_current_line(self):
        run = self.fresh()
        self.assertAlmostEqual(engine.symbol_px(run), logic.symbol_size_mm(60, DIST) * PX)
        play_line(run, 5)
        self.assertAlmostEqual(engine.symbol_px(run), logic.symbol_size_mm(36, DIST) * PX)

    def test_svg_rotation_and_size(self):
        for d, angle in (('right', 0), ('down', 90), ('left', 180), ('up', 270)):
            svg = engine.render_e_svg(d, 40)
            self.assertIn(f'rotate({angle} ', svg)
            self.assertEqual(svg.count('<rect'), 4)            # spine + 3 prongs
        self.assertIn('width="60.00"', engine.render_e_svg('up', 40))   # box is 1.5 x symbol
        with self.assertRaises(ValueError):
            engine.render_e_svg('diagonal', 40)


class FlowTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('nadiya', password='Xk29!pqLmz')

    def allow_test(self):
        s = self.client.session
        s[SESSION_OK] = True
        s.save()

    def start(self, dist=DIST, cal='1', glasses='1'):
        self.allow_test()
        data = {'px': PX, 'dist': dist, 'cal': cal}
        if glasses:
            data['glasses'] = glasses
        return self.client.post(reverse('test_start'), data)

    def play(self, plan, **start_kw):
        """Play a whole test through the real views. plan maps (eye, line) -> correct answers (0-5)."""
        self.start(**start_kw)
        for _ in range(300):
            run = self.client.session.get(RUN_KEY)
            if not run:
                return
            if run['phase'] == engine.BETWEEN:
                self.client.post(reverse('test_next'))
                continue
            eye, den = engine.EYES[run['eye']], logic.LINES[run['line']]
            right_answer = run['shown'] < plan.get((eye, den), 0)
            target = run['target']
            direction = target if right_answer else engine.DIRS[(engine.DIRS.index(target) + 1) % 4]
            self.client.post(reverse('test_answer'), {'direction': direction, 'trial': run['trial']})
        self.fail('test never finished')


class HomeAndSafetyTests(FlowTestCase):
    def test_urgent_symptom_stops_the_flow(self):
        r = self.client.post(reverse('home'), {'urgent': ['1'], 'consent': '1'})
        self.assertContains(r, 'seek professional eye care')
        self.assertNotIn(SESSION_OK, self.client.session)

    def test_consent_required(self):
        r = self.client.post(reverse('home'), {})
        self.assertEqual(r.status_code, 400)
        self.assertNotIn(SESSION_OK, self.client.session)

    def test_ok_flow_sets_session_and_redirects(self):
        r = self.client.post(reverse('home'), {'consent': '1'})
        self.assertRedirects(r, reverse('calibrate'))
        self.assertTrue(self.client.session[SESSION_OK])

    def test_calibrate_and_test_cannot_skip_safety_check(self):
        self.assertRedirects(self.client.get(reverse('calibrate')), reverse('home'))
        self.assertRedirects(self.client.get(reverse('test'), {'px': 3.7, 'dist': 2}), reverse('home'))
        self.assertRedirects(self.client.post(reverse('test_start'), {'px': 3.7, 'dist': 2}), reverse('home'))
        self.assertNotIn(RUN_KEY, self.client.session)

    def test_symptoms_come_from_admin_and_fall_back_to_defaults(self):
        UrgentSymptom.objects.create(text='Custom symptom X')
        self.assertContains(self.client.get(reverse('home')), 'Custom symptom X')
        UrgentSymptom.objects.all().delete()
        self.assertContains(self.client.get(reverse('home')), 'Severe eye pain')


class TestStartTests(FlowTestCase):
    def test_start_page_without_login(self):
        self.allow_test()
        r = self.client.get(reverse('test'), {'px': 3.7, 'dist': 2, 'cal': 1})
        self.assertEqual(r.status_code, 200)

    def test_start_page_warns_about_undrawable_lines(self):
        self.allow_test()
        r = self.client.get(reverse('test'), {'px': PX, 'dist': 1, 'cal': 1})
        self.assertContains(r, '6/9, 6/6')

    def test_bad_calibration_redirects(self):
        self.allow_test()
        for q in ({'px': 99, 'dist': 2}, {'px': 3.7, 'dist': 50}, {'px': 'abc', 'dist': 2},
                  {'px': 1, 'dist': 0.5},            # symbols would be too small to draw at all
                  {}):
            self.assertRedirects(self.client.get(reverse('test'), q), reverse('calibrate'))
            self.assertRedirects(self.client.post(reverse('test_start'), q), reverse('calibrate'))
        self.assertNotIn(RUN_KEY, self.client.session)

    def test_start_creates_server_side_run(self):
        r = self.start(glasses='1')
        self.assertRedirects(r, reverse('test_run'))
        run = self.client.session[RUN_KEY]
        self.assertEqual((run['phase'], run['glasses'], run['calibrated']), (engine.BETWEEN, True, True))

    def test_uncalibrated_start_is_recorded(self):
        self.start(cal='0')
        self.assertFalse(self.client.session[RUN_KEY]['calibrated'])


class ServerSideTestTests(FlowTestCase):
    def go_to_first_symbol(self):
        self.start()
        self.client.post(reverse('test_next'))
        return self.client.session[RUN_KEY]

    def test_run_page_without_run_redirects(self):
        self.allow_test()
        self.assertRedirects(self.client.get(reverse('test_run')), reverse('calibrate'))
        self.assertRedirects(self.client.post(reverse('test_next')), reverse('calibrate'))
        self.assertRedirects(self.client.post(reverse('test_answer'), {'direction': 'up', 'trial': 1}),
                             reverse('calibrate'))

    def test_between_panel_names_the_eye_to_cover(self):
        self.start()
        r = self.client.get(reverse('test_run'))
        self.assertContains(r, 'Testing your right eye')
        self.assertContains(r, 'Cover your left eye')

    def test_correct_answer_is_never_sent_to_the_browser(self):
        run = self.go_to_first_symbol()
        r = self.client.get(reverse('test_run'))
        self.assertNotIn('target', r.context)
        self.assertNotIn('run', r.context)
        self.assertNotIn('target', r.content.decode())

    def test_symbol_image_is_drawn_by_python(self):
        run = self.go_to_first_symbol()
        r = self.client.get(reverse('test_symbol'), {'t': run['trial']})
        self.assertEqual(r['Content-Type'], 'image/svg+xml')
        self.assertEqual(r['Cache-Control'], 'no-store')
        self.assertIn(f"rotate({engine.ANGLE[run['target']]} ", r.content.decode())

    def test_symbol_image_unavailable_when_not_in_a_trial_or_stale(self):
        self.start()
        self.assertEqual(self.client.get(reverse('test_symbol'), {'t': 0}).status_code, 404)
        run = self.go_to_first_symbol()
        self.assertEqual(self.client.get(reverse('test_symbol'), {'t': run['trial'] + 5}).status_code, 404)
        self.assertEqual(self.client.get(reverse('test_symbol')).status_code, 404)

    def test_answer_advances_and_double_click_is_ignored(self):
        run = self.go_to_first_symbol()
        data = {'direction': run['target'], 'trial': run['trial']}
        self.client.post(reverse('test_answer'), data)
        after = self.client.session[RUN_KEY]
        self.assertEqual((after['shown'], after['correct']), (1, 1))
        self.client.post(reverse('test_answer'), data)            # same trial number again
        again = self.client.session[RUN_KEY]
        self.assertEqual((again['shown'], again['correct']), (1, 1))

    def test_invalid_direction_is_ignored(self):
        run = self.go_to_first_symbol()
        self.client.post(reverse('test_answer'), {'direction': 'sideways', 'trial': run['trial']})
        self.assertEqual(self.client.session[RUN_KEY]['shown'], 0)
        self.client.post(reverse('test_answer'), {'direction': 'up', 'trial': 'abc'})
        self.assertEqual(self.client.session[RUN_KEY]['shown'], 0)

    def test_client_cannot_post_a_result_directly(self):
        self.allow_test()
        self.assertEqual(self.client.post('/submit/', {}).status_code, 404)

    def test_logged_in_test_saves_record_and_clears_run(self):
        self.client.force_login(self.user)
        self.play({('right', 60): 5, ('right', 36): 5, ('right', 24): 4, ('right', 18): 2,
                   ('left', 60): 5, ('left', 36): 2})
        rec = Record.objects.get(user=self.user)
        self.assertEqual((rec.right_den, rec.left_den), (24, 60))
        self.assertTrue(rec.calibrated)
        self.assertTrue(rec.glasses)
        self.assertEqual(rec.responses['right'], rows((60, 5), (36, 5), (24, 4), (18, 2)))
        self.assertNotIn(RUN_KEY, self.client.session)
        page = self.client.get(reverse('result', args=[rec.pk]))
        self.assertContains(page, '6/24')
        self.assertContains(page, 'large difference between your eyes')

    def test_guest_result_not_saved_until_login(self):
        self.play({('right', 60): 5, ('left', 60): 5})
        self.assertEqual(Record.objects.count(), 0)
        self.assertContains(self.client.get(reverse('guest_result')), 'not saved yet')
        self.assertIn(GUEST_KEY, self.client.session)

    def test_save_guest_after_login_creates_record(self):
        self.play({('right', 60): 5, ('left', 60): 5})
        self.client.post(reverse('login'), {'username': 'nadiya', 'password': 'Xk29!pqLmz'})
        self.assertEqual(Record.objects.count(), 0)
        r = self.client.post(reverse('save_guest'))
        self.assertEqual(Record.objects.filter(user=self.user).count(), 1)
        self.assertEqual(r.status_code, 302)

    def test_register_after_guest_test_returns_to_result(self):
        self.play({('right', 60): 5, ('left', 60): 5})
        r = self.client.post(reverse('register'), {
            'username': 'newuser', 'password1': 'Xk29!pqLmz', 'password2': 'Xk29!pqLmz'})
        self.assertRedirects(r, reverse('guest_result'))

    def test_screen_limited_test_warns_on_result_page(self):
        self.client.force_login(self.user)
        plan = {(eye, den): 5 for eye in ('right', 'left') for den in logic.LINES}
        self.play(plan, dist=1)
        rec = Record.objects.get(user=self.user)
        self.assertEqual((rec.right_den, rec.left_den), (12, 12))
        self.assertContains(self.client.get(reverse('result', args=[rec.pk])), 'could not be drawn accurately')

    def test_uncalibrated_test_is_flagged_on_result_page(self):
        self.client.force_login(self.user)
        self.play({('right', 60): 5, ('left', 60): 5}, cal='0')
        rec = Record.objects.get(user=self.user)
        self.assertFalse(rec.calibrated)
        self.assertContains(self.client.get(reverse('result', args=[rec.pk])), 'not confirmed with a card')

    def test_urgent_symptom_clears_a_test_in_progress(self):
        self.start()
        self.client.post(reverse('home'), {'urgent': ['1']})
        self.assertNotIn(RUN_KEY, self.client.session)


class ResultPageTests(FlowTestCase):
    def make(self, **kw):
        base = dict(user=self.user, distance_m=2, px_per_mm=PX, calibrated=True, glasses=False,
                    right_den=6, left_den=6,
                    responses={'right': rows(*[(d, 5) for d in logic.LINES]),
                               'left': rows(*[(d, 5) for d in logic.LINES])})
        base.update(kw)
        return Record.objects.create(**base)

    def test_uncalibrated_warning(self):
        self.client.force_login(self.user)
        rec = self.make(calibrated=False)
        self.assertContains(self.client.get(reverse('result', args=[rec.pk])), 'not confirmed with a card')

    def test_screen_limit_warning(self):
        self.client.force_login(self.user)
        rec = self.make(distance_m=1, right_den=12, left_den=12,
                        responses={'right': rows(*[(d, 5) for d in logic.LINES[:5]]),
                                   'left': rows(*[(d, 5) for d in logic.LINES[:5]])})
        self.assertContains(self.client.get(reverse('result', args=[rec.pk])),
                            'could not be drawn accurately')

    def test_inconsistent_warning(self):
        self.client.force_login(self.user)
        rec = self.make(right_den=None, responses={'right': rows((60, 1)),
                                                   'left': rows(*[(d, 5) for d in logic.LINES])})
        self.assertContains(self.client.get(reverse('result', args=[rec.pk])), 'inconsistent')

    def test_admin_rule_changes_follow_up(self):
        self.client.force_login(self.user)
        rec = self.make(right_den=18, left_den=18)
        url = reverse('result', args=[rec.pk])
        self.assertContains(self.client.get(url), 'worse than 6/12')
        rule = ScreeningRule.current()
        rule.threshold_den = 24
        rule.save()
        self.assertNotContains(self.client.get(url), 'worse than 6/')

    def test_admin_content_block_is_shown(self):
        self.client.force_login(self.user)
        ContentBlock.objects.update_or_create(key='result_notes', defaults={'body': 'Reviewed note ABC'})
        rec = self.make()
        self.assertContains(self.client.get(reverse('result', args=[rec.pk])), 'Reviewed note ABC')

    def test_seeded_defaults_exist(self):
        self.assertTrue(ScreeningRule.objects.exists())
        self.assertEqual(UrgentSymptom.objects.filter(active=True).count(), 4)
        self.assertTrue(ContentBlock.text('setup_notes'))


class PrivacyAndAccessTests(FlowTestCase):
    def make(self, user):
        return Record.objects.create(user=user, distance_m=2, px_per_mm=PX, right_den=6, left_den=6,
                                     responses={'right': rows((60, 5)), 'left': rows((60, 5))})

    def test_history_requires_login(self):
        r = self.client.get(reverse('history'))
        self.assertEqual(r.status_code, 302)
        self.assertIn('/accounts/login/', r['Location'])

    def test_other_user_cannot_view_or_delete(self):
        other = User.objects.create_user('other', password='Xk29!pqLmz')
        rec = self.make(self.user)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('result', args=[rec.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete', args=[rec.pk])).status_code, 404)
        self.assertTrue(Record.objects.filter(pk=rec.pk).exists())

    def test_delete_record(self):
        rec = self.make(self.user)
        self.client.force_login(self.user)
        self.client.post(reverse('delete', args=[rec.pk]))
        self.assertFalse(Record.objects.filter(pk=rec.pk).exists())

    def test_csv_export_only_own_records(self):
        other = User.objects.create_user('other', password='Xk29!pqLmz')
        self.make(self.user)
        self.make(other)
        self.client.force_login(self.user)
        r = self.client.get(reverse('export'))
        lines = r.content.decode().strip().splitlines()
        self.assertEqual(r['Content-Type'], 'text/csv')
        self.assertEqual(len(lines), 2)           # header + this user's one record

    def test_delete_account_needs_confirmation(self):
        self.make(self.user)
        self.client.force_login(self.user)
        r = self.client.post(reverse('delete_account'), {'confirm': 'nope'})
        self.assertEqual(r.status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_delete_account_removes_user_and_records(self):
        self.make(self.user)
        self.client.force_login(self.user)
        r = self.client.post(reverse('delete_account'), {'confirm': 'DELETE'})
        self.assertRedirects(r, reverse('home'))
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(Record.objects.count(), 0)

    def test_privacy_page_public(self):
        self.assertContains(self.client.get(reverse('privacy')), 'Privacy and your data')

