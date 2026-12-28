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


class DaylightTests(TestCase):
    def test_calendar_seasons_and_round_trip(self):
        import json
        raw = dict(schedule_season='auto', schedule_periods=[
            period('Midday','12:00',60,anchor='daylight',offset=50,
                   winter={'brightness':100},summer={'brightness':40,'kelvin':4000}),
            period('Night','21:00',5)])
        settings = normalize_schedule(raw)
        self.assertEqual(normalize_schedule(json.loads(json.dumps(settings))), settings)
        for zone, month, hours, expected in [
            ('Europe/Prague',12,8,100), ('Europe/Prague',6,16,40),
            ('Australia/Sydney',12,16,40), ('Australia/Sydney',6,8,100),
            ('Europe/Prague',3,12,70)]:
            now = datetime(2026,month,21,12,tzinfo=ZoneInfo(zone))
            def solar(anchor, day):
                h = 12 + (-1 if anchor=='sunrise' else 1)*hours//2
                return datetime.combine(day,now.time(),tzinfo=now.tzinfo).replace(hour=h)
            result = resolve_schedule(settings,now,solar=solar)
            self.assertEqual(result.brightness, expected)
            self.assertEqual(result.kelvin, {8:3000,12:3500,16:4000}[hours])
            self.assertEqual(effective_day(settings,now,now.weekday(),solar)['active']['brightness'],expected)
        for mode, expected in [('auto',60),('winter',100),('summer',40),('off',60)]:
            value = resolve_schedule(dict(settings,schedule_season=mode),now)
            self.assertEqual(value.brightness, expected)
            self.assertTrue(value.note)
        for change in [dict(offset=101),dict(winter={'brightness':0}),dict(summer={'kelvin':0})]:
            with self.assertRaises(ValueError):
                normalize_schedule(dict(schedule_periods=[dict(raw['schedule_periods'][0],**change)]))

    def test_short_day_and_dst(self):
        for day in [(3,29),(10,25)]:
            now = datetime(2026,*day,12,tzinfo=ZoneInfo('Europe/Prague'))
            def solar(anchor,date):
                return datetime.combine(date,now.time(),tzinfo=now.tzinfo).replace(hour=9 if anchor=='sunrise' else 14)
            raw = dict(schedule_periods=[
                period('A','10:00',10,anchor='sunrise',offset=180),
                period('B','13:00',20,anchor='sunset',offset=-180),
                period('C','11:30',30,anchor='daylight',offset=50),
                period('D','11:30',40)])
            rows = effective_day(raw,now,now.weekday(),solar)['rows']
            self.assertEqual([p['name'] for p in rows],['B','C','D','A'])
            self.assertTrue(rows[1]['shadowed'])
            self.assertEqual(rows[1]['at'][11:16],'11:30')
            raw['schedule_periods'] = [period(str(i),'12:00',i+1,anchor='daylight',offset=i*50) for i in range(3)]
            raw['schedule_interpolation']='linear'
            self.assertEqual(resolve_schedule(normalize_schedule(raw),now.replace(hour=11,minute=30),solar=solar).brightness,2)
