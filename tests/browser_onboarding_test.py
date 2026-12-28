"""First-run, empty and configured controller checks against mocked HA."""
from frontend_test_helpers import frontend_script
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
root = Path(__file__).resolve().parents[1]
js = frontend_script()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width':1360,'height':900})
    page.set_default_timeout(6000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_content('<html><body style="margin:0"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>')
    page.add_script_tag(content=js)
    entry={'id':'demo','title':'LightLayer','managed_lights':[],'shared_behaviors':[],'lighting_schemes':[],'home_mode':'home','revision':'x','visibility_policy':{'default':'visible','overrides':{}}}
    entry['initial_setup']={'version':1,'state':'new','step':'welcome'}
    page.evaluate("""entry=>{
      window.calls=[];window.confirm=()=>true;
      const p=window.panel=document.querySelector('lightlayer-panel');
      p.hass={states:{'sensor.sunlight':{attributes:{device_class:'illuminance'}}},callWS:async msg=>{
        calls.push(msg);
        if(msg.type.endsWith('/initial_setup'))entry.initial_setup=msg.progress;
        return structuredClone({entries:[entry],defaults:{lighting_type:'auto'}});
      }};
    }""",entry)
    def action(name):
        page.locator('[data-action="setup-'+name+'"]').press('Enter')
    page.set_viewport_size({'width':390,'height':844})
    action('next')
    action('skip')
    page.get_by_role('heading',name='Create your first light').wait_for()
    page.evaluate("()=>{panel._loaded=false;return panel._load()}")
    assert not page.locator('#setup-guide').count()
    page.locator('[data-global=controllers] + [data-action=setup-open]').click()
    page.locator('[data-action="choose-backup"]').wait_for()
    action('next')
    assert page.locator('#vis-default').input_value()=='visible'
    assert not page.locator('#starter-preset').count()
    page.locator('#starter-policy').select_option('custom')
    action('next')
    preset=page.locator('#starter-preset')
    preset.select_option('1')
    assert '65%' in page.locator('#setup-guide').inner_text()
    preset.select_option('custom')
    def chart(key):
        return page.locator(f'[data-chart=starter] [data-track={key}]')
    def times(selector):
        return page.locator(selector).evaluate_all('xs=>xs.map(x=>x.value)')
    def compare_editors():
        # Render the same draft through the shared scheme editor and compare
        # options, units, constraints and chart controls without mutating it.
        actual,expected=page.evaluate("""()=>{
          const draft=panel._starter(), old=panel._editPreset;
          panel._editPreset=panel._sharedProfiles.push({settings:structuredClone(draft),name:'Check',targets:[]})-1;
          try {
            const other=document.createElement('div');
            other.innerHTML=panel._profilesView();
            const signature=root=>Array.from(root.querySelectorAll('input,select,button[data-action],button[data-interpolation],button[data-node],button[data-schedule-op]'),x=>[
              x.dataset.startKey||x.dataset.presetField||x.dataset.periodField||x.dataset.interpolation||
              x.dataset.luxField||x.dataset.feedback||x.dataset.action,x.type,x.min,x.max,x.step,x.value,
              x.checked,x.disabled,x.getAttribute('aria-pressed'),x.options&&Array.from(x.options,o=>o.value)
            ]);
            const a=signature(panel.shadowRoot.querySelector('[data-scheme-controls=starter]'));
            const b=signature(other.querySelector('[data-scheme-controls=shared]'));
            return [a,b];
          }finally{panel._sharedProfiles.pop();panel._editPreset=old;}
        }""")
        assert len(actual)>10 and actual==expected, (len(actual),len(expected),next(((x,y) for x,y in zip(actual,expected) if x!=y),None))
    compare_editors()
    page.locator('[data-start-key=set_color_temperature]').uncheck()
    assert not page.locator('[data-start-key=day_kelvin]').count()
    compare_editors()
    page.locator('[data-start-key=set_color_temperature]').check()
    page.locator('[data-start-key=fade_strategy]').select_option('instant')
    assert page.locator('[data-fade-key=fade_in] button').is_disabled()
    page.locator('[data-start-key=fade_strategy]').select_option('auto')
    basic='[data-start-key$="_start"]'
    night=page.locator('[data-start-key=night_start]')
    old=night.input_value()
    smooth=page.locator('[data-chart=starter] [data-interpolation=linear]')
    step=page.locator('[data-chart=starter] [data-interpolation=step]')
    assert step.get_attribute('aria-pressed')=='true'
    smooth.press('Enter')
    assert smooth.get_attribute('aria-pressed')=='true'
    assert times(basic)==sorted(times(basic)) and len(times(basic))==3
    assert page.evaluate('panel._starter().schedule_periods.length')==0
    assert ' L' in chart('brightness').locator('path').get_attribute('d')
    step.click()
    assert ' H' in chart('brightness').locator('path').get_attribute('d')
    chart('brightness').locator('[data-node="2"]').press('Enter')
    page.locator('.ll-point-editor [name=time]').fill('01:30')
    page.locator('.ll-point-editor [type=submit]').click()
    assert times(basic)[0]=='01:30'
    night.fill(old)
    point=page.locator('.ll-point-editor')
    page.locator('[data-point-add]').click()
    point.locator('[name=time]').fill('07:00')
    point.locator('button[type=submit]').click()
    assert point.locator('[role=alert]').inner_text()
    page.keyboard.press('Escape')
    assert page.evaluate('panel._starter().schedule_periods.length')==0
    chart('brightness').click(position={'x':90,'y':55})
    point.locator('[name=time]').fill('11:45')
    point.locator('[name=brightness]').fill('0')
    point.locator('button[type=submit]').click()
    assert point.is_visible()
    point.locator('[name=brightness]').fill('45')
    point.locator('[name=kelvin]').fill('3500')
    point.locator('button[type=submit]').click()
    assert chart('kelvin').locator('[data-node]').count()==4
    if page.locator('#ll-points-starter:not([open])').count():
        page.locator('#ll-points-starter summary').click()
    fields='[data-period-field=time]'
    assert times(fields)==sorted(times(fields)) and times(fields)[1]=='11:45'
    node=chart('brightness').locator('[data-node="3"]')
    b=node.bounding_box()
    x,y=b['x']+b['width']/2,b['y']+b['height']/2
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x-chart('brightness').bounding_box()['width']*0.32,y-25,steps=4)
    page.mouse.up()
    assert page.evaluate("()=>{const p=panel._starter().schedule_periods[3];return p.brightness>45&&p.time!=='11:45'&&p.kelvin===3500}")
    assert times(fields)[0]==page.evaluate('panel._starter().schedule_periods[3].time')
    assert not point.count()
    assert node.evaluate('n=>n.style.left')==chart('kelvin').locator('[data-node="3"]').evaluate('n=>n.style.left')
    chart('kelvin').locator('[data-node="3"]').press('Enter')
    point.locator('[name=kelvin]').fill('3100')
    point.locator('button[type=submit]').click()
    assert page.evaluate('panel._starter().schedule_periods[3].kelvin')==3100
    assert times(fields)==sorted(times(fields))
    page.locator('[data-period="3"][data-period-field=time]').fill('00:15')
    assert times(fields)[0]=='00:15'
    assert page.locator('[data-period-field=kelvin]').first.input_value()=='3100'
    for _ in range(3):
        page.locator('[data-action=add-period]').click()
    page.locator('[data-period="3"][data-period-field=time]').fill('23:58')
    assert times(fields)==['23:58']
    page.locator('[data-action=remove-period][data-index="3"]').click()
    assert len(times(fields))==6 and '23:58' not in times(fields)
    page.locator('[data-action=basic-schedule]').click()
    fade=page.locator('[data-fade-key=fade_out] button')
    def fill(key):
        return page.locator(f'[data-fade-key={key}] .ll-fill').evaluate('e=>[e.style.clipPath,getComputedStyle(e).backgroundImage]')
    assert '40% 0' in fill('fade_in')[0] and 'linear-gradient' in fill('fade_in')[1]
    fade.press('ArrowRight')
    assert '14% 100%' in fill('fade_out')[0]
    assert page.evaluate('panel._starter().fade_out')==0.7
    fade_plot=page.locator('[data-fade-key=fade_out]')
    fade_plot.click(position={'x':round(fade_plot.bounding_box()['width']/2),'y':35})
    assert page.evaluate('panel._starter().fade_out')==2.5
    assert '50% 100%' in fill('fade_out')[0]
    assert page.locator('[data-start-key=fade_out]').input_value()=='2.5'
    mode=page.locator('[data-start-key=schedule_mode]')
    # Controller in Prague, browser in UTC. No sun.sun entity is supplied.
    page.evaluate("""()=>{
      panel._solar={weekday:0,zone:'Europe/Prague',days:Array.from({length:11},(_,i)=>{
        const date=new Date(Date.UTC(2026,11,12+i)).toISOString().slice(0,10);
        return {date,sunrise:Date.parse(date+'T06:00:00Z'),sunset:Date.parse(date+'T16:00:00Z')};
      })};
    }""")
    mode.select_option('sun')
    assert page.locator('[data-point-add]').is_visible()
    for anchor,offset,expected in [('sunrise','+1:10','08:10'),('sunset','-0:30','16:30')]:
        page.locator('[data-point-add]').click()
        point.locator('[name=anchor]').select_option(anchor)
        point.locator('[name=offset]').fill(offset)
        point.locator('button[type=submit]').click()
        assert not point.count()
        assert chart('brightness').locator(f'[data-node][title*="{expected}"]').count()==1
    assert page.evaluate('panel._starter().schedule_periods.map(p=>p.offset)')==[0,0,0,70,-30]
    page.locator('[data-season]').select_option('auto')
    node=chart('brightness').locator('[data-node="3"]')
    node.press('Enter')
    point.locator('[name=anchor]').select_option('daylight')
    point.locator('[name=percent]').fill('50')
    point.locator('[name=winter-brightness]').fill('100')
    point.locator('[name=summer-brightness]').fill('40')
    point.locator('button[type=submit]').click()
    assert '12:00' in node.get_attribute('title') and '85 %' in node.get_attribute('title')
    page.locator('[data-season]').select_option('summer')
    assert '40 %' in node.get_attribute('title')
    page.locator('[data-season]').select_option('off')
    def create(days, label=''):
        page.locator('[data-schedule-op=new]').click()
        point.locator('[name=label]').fill(label)
        if isinstance(days,str):
            point.locator('[data-preset='+days+']').click()
        else:
            for d in days:
                point.locator(f'[name=dest][value="{d}"]').check()
        point.locator('[type=submit]').click()

    def periods():
        return page.evaluate('panel._starter().schedule_periods')

    def on_day(d):
        return [p for p in periods() if d in p['weekdays']]

    before=periods()
    # RC2 points with different names but identical settings are one schedule.
    legacy=[dict(p, weekdays=[0,1,2,3,4,5]) for p in before]+[dict(p, weekdays=[6],name=p['name']+' (Sun)') for p in before]
    for p in legacy:
        p.pop('schedule_group', None)
    page.evaluate('(rows)=>{panel._starter().schedule_periods=rows;panel._render()}',legacy)
    assert page.locator('[data-schedule-tab]').count()==1 and periods()==legacy
    page.evaluate('(rows)=>{panel._starter().schedule_periods=rows;panel._render()}',before)
    tabs=page.locator('[data-schedule-tab]')
    assert tabs.count()==1 and not page.locator('[data-compare]').count()
    page.locator('[data-schedule-op=new]').click()
    point.locator('[data-preset=end]').click()
    page.keyboard.press('Escape')
    assert periods()==before
    create([2],'Studio')
    assert tabs.count()==2 and 'Studio' in tabs.nth(1).inner_text()
    monday=on_day(0)
    assert len(monday)==5 and all(on_day(i)==monday for i in [1,3,4,5,6])
    page.evaluate('panel._starter().schedule_periods=structuredClone(panel._starter().schedule_periods);panel._render()')
    assert tabs.count()==2
    chart('brightness').locator('[data-node="8"]').press('Enter')
    point.locator('[name=brightness]').fill('63')
    point.locator('[type=submit]').click()
    assert on_day(2)[3]['brightness']==63 and on_day(0)==monday
    assert on_day(2)[3]['winter']=={'brightness':100}
    page.locator('[data-compare]').check()
    assert chart('brightness').locator('.ll-overlay').count()==1
    assert chart('brightness').locator('[data-node]').count()==5
    chart('brightness').hover(position={'x':40,'y':20})
    assert 'Studio' in page.locator('[data-comparison]').inner_text()
    page.locator('[data-schedule-op=manage]').click()
    point.locator('[name=dest][value="5"]').check()
    point.locator('[name=dest][value="6"]').check()
    point.locator('[type=submit]').click()
    assert on_day(2)==on_day(5)==on_day(6)
    assert on_day(5)[3]['anchor']=='daylight' and on_day(5)[3]['offset']==50
    # Solar date is deliberately different from the weekday being edited.
    page.evaluate('''()=>{
      panel._liveCalendar=panel._solar;
      const original=panel._ws;
      panel._ws=function(type,args){
        if(type==='preview_sun'){
          const calendar=structuredClone(this._liveCalendar);
          calendar.days[2].date=args.date;
          calendar.days[2].sunrise=Date.parse(args.date+'T08:00:00Z');
          calendar.days[2].sunset=Date.parse(args.date+'T13:00:00Z');
          return Promise.resolve(calendar);
        }
        return original.call(this,type,args);
      };
    }''')
    page.locator('[data-sun-date]').fill('2026-12-21')
    assert tabs.nth(1).get_attribute('aria-pressed')=='true'
    assert '11:30' in chart('brightness').locator('[data-node="8"]').get_attribute('title')
    page.locator('[data-sun-reset]').click()
    create('end')
    assert tabs.count()==3
    if page.locator('#ll-points-starter:not([open])').count():
        page.locator('#ll-points-starter summary').click()
    field=page.locator('[data-period-field=brightness]').first
    field.fill('37')
    field.press('Tab')
    assert on_day(5)[0]['brightness']==37 and on_day(6)==on_day(5)
    assert on_day(2)[0]['brightness']==monday[0]['brightness']
    page.locator('[data-schedule-op=manage]').click()
    point.locator('[name=label]').fill('Rest')
    point.locator('[type=submit]').click()
    assert 'Rest' in tabs.nth(2).inner_text()
    page.set_viewport_size({'width':360,'height':820})
    assert page.locator('.ll-week').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
    page.set_viewport_size({'width':1360,'height':900})
    for _ in range(2):
        page.locator('[data-schedule-op=manage]').click()
        point.locator('[data-next=merge]').click()
        point.locator('[type=submit]').click()
    assert tabs.count()==1
    assert all(on_day(d)==on_day(0) for d in range(7))
    create([1,3])
    page.locator('[data-point-add]').click()
    point.locator('[name=time]').fill('13:17')
    point.locator('[type=submit]').click()
    assert periods()[-1]['weekdays']==[1,3]
    page.locator('[data-action=remove-period][data-index="%d"]'%(len(periods())-1)).click()
    assert len(on_day(1))==len(before)
    page.evaluate('(rows)=>{panel._starter().schedule_periods=rows;panel._render()}',before)
    basis=page.locator('[data-basis=starter]')
    basis.select_option('fixed')
    assert page.evaluate("panel._starter().schedule_periods.every(p=>p.anchor==='clock')")
    basis.select_option('sun')
    assert page.evaluate('panel._starter().schedule_periods.at(-1).offset')==-30
    page.locator('[data-action=basic-schedule]').click()
    page.evaluate('panel._solar=null')
    for m in ['sun','sun_binary','illuminance']:
        mode.select_option(m)
        assert page.evaluate('panel._starter().schedule_mode')==m
    compare_editors()
    assert not smooth.count()
    action('guided')
    assert page.locator('[data-lux-field=schedule_sensor]').is_visible()
    page.locator('[data-lux-field=schedule_sensor]').select_option('sensor.sunlight')
    mode.select_option('sun')
    page.locator('[data-action=named-schedule]').click()
    page.locator('[data-interpolation=linear]').click()
    page.locator('[data-start-key=profile_apply_mode]').select_option('continuous')
    page.locator('#lux-feedback summary').click()
    page.locator('[data-feedback=sensor]').select_option('sensor.sunlight')
    page.locator('[data-feedback=target]').fill('450')
    page.locator('[data-feedback=target]').press('Tab')
    assert page.evaluate('panel._starter().lux_control.target')==450
    page.locator('[data-feedback=band]').fill('450')
    page.locator('[data-feedback=band]').press('Tab')
    action('guided')
    assert page.locator('#setup-guide').is_visible()
    assert 'lux deadband' in page.evaluate('panel._error')
    page.locator('[data-feedback=band]').fill('20')
    page.locator('[data-feedback=band]').press('Tab')
    page.locator('[data-start-key=set_color_temperature]').uncheck()
    action('back')
    action('next')
    assert page.locator('[data-interpolation=linear]').get_attribute('aria-pressed')=='true'
    assert page.evaluate("panel._starter().schedule_periods[1].brightness===65")
    assert not page.locator('[data-start-key=evening_brightness]').count()
    assert not page.locator('[data-period-field=kelvin]').count()
    assert page.locator('#starter-preview [data-action=effective-day]').count()==1
    compare_editors()
    # Keep the original three-period values as a fallback.
    assert page.evaluate("panel._starter().evening_brightness===65")
    before=page.locator('#starter-curve').get_attribute('d')
    page.locator('[data-fade-key=fade_in] button').press('ArrowRight')
    assert page.locator('#starter-curve').get_attribute('d')!=before
    assert page.locator('#setup-guide').evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    assert page.evaluate("""()=>{
      const backup={managed_lights:[],initial_setup:{starter:{schedule_sensor:'sensor.old',lux_control:{sensor:'sensor.old'}}}};
      const mapped=panel._restoreMapped(backup,new Map([['sensor.old','sensor.new']]),new Map());
      const a=mapped.initial_setup.starter;
      return a.schedule_sensor==='sensor.new'&&a.lux_control.sensor==='sensor.new';
    }""")
    action('later')
    assert page.evaluate("panel._entry.initial_setup.state==='skipped'")
    def reload_panel():
        page.evaluate("()=>{panel._starterData=null;panel._mode='dashboard';panel._loaded=false;panel._dirty=false;return panel._load()}")
    reload_panel()
    assert not page.locator('#setup-guide').count()
    page.locator('[data-global=controllers] + [data-action=setup-open]').click()
    assert page.locator('#starter-preset').input_value()=='custom'
    action('normal')
    assert page.evaluate("panel._draft.fade_in===2.1&&panel._entry.initial_setup.state==='active'")
    reload_panel()
    assert page.locator('#starter-preset').input_value()=='custom'
    assert page.evaluate("panel._starter().policy==='custom'&&panel._starter().fade_in===2.1")
    action('guided')
    assert page.evaluate("panel._draft.fade_in===2.1&&panel._starterPolicy==='custom'&&panel._draft.evening_brightness===65")
    assert page.evaluate("panel._draft.schedule_periods[0].anchor==='sunrise'&&panel._draft.schedule_interpolation==='linear'&&!panel._draft.set_color_temperature&&panel._draft.profile_apply_mode==='continuous'")
    page.locator('[data-field=name]').fill('Desk')
    action('tour')
    action('tour')
    assert page.locator('[data-field=name]').input_value()=='Desk'
    page.evaluate("()=>{panel._draft.lights=['light.desk'];panel._wizardStep=3;panel._render()}")
    page.locator('#scheme-help summary').first.click()
    page.locator('[data-example="1"]').click()
    assert page.evaluate('panel._draft.evening_brightness')==65
    assert page.evaluate("panel._entry.initial_setup.state==='active'")
    assert page.evaluate("""()=>{
      const saved=panel._entry.initial_setup;
      panel._entries.push({id:'other',managed_lights:[]});
      panel._entryId='other';
      const other=panel._starter();
      panel._entryId='demo';
      return !('entry' in saved.starter)&&other.policy==='review'&&panel._starter().policy==='custom';
    }""")
    reload_panel()
    action('finish')
    assert page.evaluate("panel._entry.initial_setup.state==='completed'&&!panel._entry.initial_setup.starter")
    assert not page.evaluate("calls.some(c=>/save_|turn_on|turn_off/.test(c.type))")
    assert not errors,errors
    browser.close()
