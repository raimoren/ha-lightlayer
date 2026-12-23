from datetime import datetime, timezone
from unittest import TestCase
from zoneinfo import ZoneInfo
from test_runtime import DEFAULTS
from lightlayer_runtime_test.schedule import effective_day, normalize_schedule, resolve_schedule


def period(name, clock, level, **extra):
    return dict(name=name,time=clock,brightness=level,kelvin=3000,**extra)


class EffectiveDayTests(TestCase):
    def test_solar_offset_tie_and_runtime(self):
        raw = dict(schedule_periods=[period('Rise','08:00',85,anchor='sunrise',offset=-30),
                                     period('Manual','05:30',45),period('Night','21:00',10)])
        now = datetime(2026,12,23,10,tzinfo=timezone.utc)
        solar=lambda a,d: datetime(d.year,d.month,d.day,6,tzinfo=timezone.utc)
        result=effective_day(raw,now,now.weekday(),solar)
        self.assertTrue(result['rows'][0]['shadowed'])
        self.assertEqual(result['active']['name'],'Manual')
        self.assertEqual(result['upcoming']['name'],'Night')
        fallback=effective_day(raw,now,now.weekday(),lambda *_:None)
        self.assertTrue(fallback['rows'][1]['fallback'])
        self.assertEqual(fallback['active']['name'],'Rise')

    def test_elapsed_time_and_interpolation_follow_runtime(self):
        raw=dict(schedule_periods=[period('A','01:00',10),period('B','05:00',90)],
                 schedule_interpolation='linear')
        for month,day,hours in [(3,29,23),(10,25,25)]:
            now=datetime(2026,month,day,3,tzinfo=ZoneInfo('Europe/Prague'))
            result=effective_day(raw,now,6,lambda *_:None)
            self.assertEqual(result['seconds'],hours*3600)
            self.assertEqual(result['active']['brightness'],
                             resolve_schedule(normalize_schedule(raw),now).brightness)
            self.assertEqual(result['points'][-1][0],hours*3600)
            self.assertEqual(result['ticks'][1]['elapsed'],(hours-18)*3600)

    def test_offset_from_next_date_and_invalid_day(self):
        raw=dict(schedule_periods=[period('Night','21:00',10),
                                  period('Rise','08:00',90,anchor='sunrise',offset=-120)])
        now=datetime(2026,12,23,22,tzinfo=timezone.utc)
        solar=lambda a,d: datetime(d.year,d.month,d.day,1,tzinfo=timezone.utc)
        result=effective_day(raw,now,now.weekday(),solar)
        self.assertEqual(result['upcoming']['at'], '2026-12-23T23:00:00+00:00')
        self.assertEqual(result['rows'][-1]['elapsed'],23*3600)
        with self.assertRaises(ValueError):
            effective_day(raw,now,7,solar)

    def test_explain_absent_periods(self):
        now = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        raw = dict(schedule_periods=[
            period('Evening', '20:00', 40),
            period('Weekend', '09:00', 80, weekdays=[5, 6]),
            period('Early', '07:00', 65, weekdays=[now.weekday()], anchor='sunrise', offset=-120)])
        result = effective_day(raw, now, now.weekday(),
                               lambda anchor, d: datetime(d.year, d.month, d.day, 1, tzinfo=timezone.utc))
        self.assertEqual(result['omitted'], [{'name': 'Weekend', 'reason': 'weekday'},
                                              {'name': 'Early', 'reason': 'offset'}])
