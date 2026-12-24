"""Append and undo only views created from managed lights."""
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from test_runtime import FakeHA
from lightlayer_runtime_test.dashboard_views import make_view, change_view
from lightlayer_runtime_test.panel_api import ws_dashboard_view


class Views(IsolatedAsyncioTestCase):
    def setUp(self):
        self.board = Mock()
        self.config = {'views':[{'title':'Original'}], 'theme':'dark'}
        self.board.async_load = AsyncMock(return_value=self.config)
        self.board.async_save = AsyncMock(side_effect=self.config.update)
        self.view = make_view('c',dict(title='Room',dynamic=True,compact=True,floor='/floor-layer/home'),{})

    async def test_preserve_other_edits_and_reject_modified_view(self):
        receipt = await change_view(self.board,self.view)
        self.assertEqual(receipt['cards'][0]['controller'],'c')
        self.config['views'][0]['title']='Renamed'
        self.config['views'][1]['title']='Changed'
        with self.assertRaises(ValueError):
            await change_view(self.board,receipt,True)
        self.board.async_save.assert_awaited_once()
        self.config['views'][1]['title']='Room'
        await change_view(self.board,receipt,True)
        self.assertEqual(self.config,{'views':[{'title':'Renamed'}],'theme':'dark'})

    def test_explicit_and_untrusted_inputs(self):
        self.assertEqual(make_view('c',dict(title='a',keys=['x']),{'x':'light.a'})['cards'][0]['entities'],['light.a'])
        for args in [dict(keys=['absent']),dict(dynamic=True,floor='//bad'),dict(dynamic=True,floor='/../path')]:
            with self.assertRaises(ValueError):
                make_view('c',dict(title='a',**args),{})

    async def test_permission_and_stale_preview(self):
        h,c=FakeHA(),Mock()
        h.entry.data={'managed_lights':[]}
        msg=dict(id=1,entry_id='demo',dashboard='board',operation='create',
                 options=dict(title='A',dynamic=True),preview=self.view,confirmed=True)
        with patch('lightlayer_runtime_test.dashboard_views.dashboards',return_value={'board':self.board}):
            await ws_dashboard_view(h,c,msg)
            self.board.async_save.assert_not_awaited()
            msg['preview']=make_view('demo',msg['options'],{})
            self.board.async_save.side_effect=PermissionError()
            with self.assertLogs(level='ERROR'):
                await ws_dashboard_view(h,c,msg)
            c.send_result.assert_not_called()
            self.assertNotIn('dashboard_receipt',h.entry.options)
