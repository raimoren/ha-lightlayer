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
    page.set_viewport_size({'width':390,'height':844})
    page.evaluate("""entry=>{
      const p=window.panel=document.querySelector('lightlayer-panel');
      entry.managed_lights=[{name:'Desk',key:'desk',lights:['light.desk']}];
      entry.light_entity_ids={desk:'light.virtual'};
      window.calls=[];window.board={theme:'dark',views:[{title:'Original',cards:[{entity:'light.virtual'}]}]};window.confirm=()=>false;
      const light={state:'on',attributes:{lightlayer_controller:'demo',observed_state:'on',channel:'desk',
        brightness:100,supported_color_modes:['brightness'],scheme_resume_policy:'next_on'}};
      p.hass={user:{is_admin:true},states:{'light.virtual':light},callWS:async msg=>{
        calls.push(msg);
        if(msg.type==='lovelace/dashboards/list')return [{mode:'storage',url_path:'room'},{mode:'yaml',url_path:'skip'}];
        if(msg.type==='lovelace/config'){
          if(window.editOnRead && --window.editOnRead===0)window.board.views[0].title='Concurrent edit';
          return structuredClone(window.board);
        }
        if(msg.type==='config/entity_registry/list')return [];
        if(msg.type==='lovelace/config/save'){window.board=structuredClone(msg.config);return;}
        if(msg.operation==='list')return {receipt:window.receipt};
        if(msg.operation==='preview')return {view:{title:'Home lighting',cards:[{type:'custom:lightlayer-household-card',controller:'demo',compact:msg.options.compact}]}};
        if(msg.operation==='remember')return {receipt:window.receipt={dashboard:'room',view:msg.preview}};
        if(msg.operation==='forget')return {receipt:window.receipt=null};
        return structuredClone({entries:[entry]});
      }};
    }""",entry)
    def btn(key):
        return page.locator('[data-action="builder-'+key+'"]')
    page.locator('#settings-nav summary').click()
    btn('open').click()
    refs=page.evaluate("panel._boardReferences({manual:[]},'light.virtual')")
    assert refs['manual']==[dict(source='Dashboard: room',location='/views/0/cards/0/entity',reason='light.virtual')]

    page.locator('[data-builder=dynamic]').uncheck()
    field=page.locator('[data-multi=dashboard]')
    field.get_by_role('combobox').press('ArrowDown')
    field.get_by_role('combobox').press('Enter')
    assert field.locator('[data-remove=desk]').count()==1
    assert page.evaluate('panel._builder.options.keys')==['desk']
    field.get_by_role('combobox').press('Backspace')
    assert not page.evaluate('panel._builder.options.keys')
    field.get_by_role('combobox').press('Escape')
    page.locator('[data-builder=dynamic]').check()
    btn('preview').click()
    assert btn('create').is_disabled()
    assert btn('export').is_enabled()
    page.add_script_tag(content='(()=>{'+frontend_script('household-card.js')+'})()')
    btn('preview').click()
    page.locator('#view-demo input[type=range]').wait_for()
    page.evaluate("""()=>{const card=panel.shadowRoot.querySelector('lightlayer-household-card');
      const l=panel._hass.states['light.virtual'];
      card.hass={...panel._hass,states:{'light.virtual':l,'light.second':l,
        'light.other':{...l,attributes:{...l.attributes,lightlayer_controller:'other'}}}}}""")
    assert page.locator('#view-demo article').count()==2
    page.locator('[data-builder=compact]').check()
    btn('preview').click()
    assert not page.locator('#view-demo input[type=range]').count()
    btn('create').click()
    assert not page.evaluate("calls.some(c=>c.type==='lovelace/config/save')")
    page.evaluate("window.confirm=()=>true;window.editOnRead=2")
    btn('create').click()
    assert page.evaluate("board.views[0].title==='Concurrent edit' && !calls.some(c=>c.type==='lovelace/config/save')")
    page.evaluate("board.views[0].cards.push({entity:'light.missing'})")
    refs=page.evaluate("""async()=>{
      const card=board.views[0].cards.at(-1);
      card.content=["{{ states.light.missing.state }}","{{ states.light.missing.attributes.rgb_color }}",
                    "{{ states('light.missing') }}","states.light.missing_2.state","otherlight.missing"];
      return (await panel._boardReferences({manual:[]},'light.missing')).manual.map(x=>x.location.split('/').pop());
    }""")
    assert refs==['entity','0','1','2'],refs
    audit=page.evaluate("panel._boardReferences({items:[],total:0,warnings:[]})")
    assert audit['total']==1 and audit['items'][0]['entity_id']=='light.missing'
    btn('create').click()
    btn('undo').wait_for()
    assert page.evaluate('board.views.length')==2
    page.evaluate("board.views[1].title='Edited'")
    btn('undo').click()
    assert page.evaluate('board.views.length')==2
    page.evaluate("board.views[1].title='Home lighting';board.views[0].title='Edited original'")
    page.evaluate("""()=>{
      const view=board.views[1];
      const reverse=obj=>Object.fromEntries(Object.entries(obj).reverse());
      view.cards=view.cards.map(reverse);
      board.views[1]=reverse(view);
    }""")
    btn('undo').click()
    assert page.evaluate('board.views.length===1 && board.views[0].title==="Edited original" && board.theme==="dark"')
    assert not btn('undo').count()
    assert not errors,errors
    browser.close()
