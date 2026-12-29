"""Append and undo only views created from managed lights."""
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock
from test_runtime import FakeHA
from lightlayer_runtime_test.dashboard_views import make_view
from lightlayer_runtime_test.panel_api import ws_dashboard_view


class Views(IsolatedAsyncioTestCase):
    def test_explicit_and_untrusted_inputs(self):
        self.assertEqual(make_view('c',dict(title='a',keys=['x']),{'x':'light.a'})['cards'][0]['entities'],['light.a'])
        for args in [dict(keys=['absent']),dict(dynamic=True,floor='//bad'),dict(dynamic=True,floor='/../path')]:
            with self.assertRaises(ValueError):
                make_view('c',dict(title='a',**args),{})

    async def test_permission_and_stale_preview(self):
        h,c=FakeHA(),Mock()
        h.entry.data={'managed_lights':[]}
        options=dict(title='A',dynamic=True)
        view=dict(make_view('demo',options,{}),path='lightlayer-'+'a'*32)
        msg=dict(id=1,entry_id='demo',dashboard='board',operation='remember',
                 options=options,preview=view,confirmed=True)
        for override in [dict(confirmed=False),dict(operation='create'),dict(preview=dict(view,cards=[])),
                         dict(dashboard='//external'),dict(preview=dict(view,path='existing'))]:
            await ws_dashboard_view(h,c,{**msg,**override})
            self.assertNotIn('dashboard_receipt',h.entry.options)
            c.send_result.assert_not_called()
        await ws_dashboard_view(h,c,msg)
        self.assertEqual(h.entry.options['dashboard_receipt']['view'],view)
        await ws_dashboard_view(h,c,{**msg,'operation':'forget'})
        self.assertNotIn('dashboard_receipt',h.entry.options)
