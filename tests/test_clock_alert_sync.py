"""Clock diagnostics and API throttling over HTTPS with isolated databases."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent.core import Agent, AgentError
from tests.integration.enforcement import FakeActivity
from tests.integration.secure_network import SecureLab


class ClockAlertSyncTests(unittest.TestCase):
    def test_clock_history_retries_once_and_is_erased_with_child_data(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=SecureLab(folder)
            try:
                lab.start('server')
                parent=lab.parent
                parent.csrf=parent.call('/api/setup','POST',{'password':'coursework-pass-123'})['csrf']
                with patch.dict(os.environ,{'MMT_SERVER_CA':str(lab.ca),
                        'MMT_SERVER_CERT_SHA256':lab.environment['MMT_SERVER_CERT_SHA256']}):
                    path=Path(folder)/'agent.db'
                    agent=Agent(path,parent.url,mode='windows',activity=FakeActivity())
                    agent.pair(parent.pair_code('Con')['code'],True)
                    with patch.object(agent.trusted_clock,'suspect',return_value=True):
                        agent.tick_windows()
                        agent.tick_windows()
                    with agent.db.connect() as c:
                        self.assertEqual(c.execute('SELECT COUNT(*) FROM clock_alert_outbox').fetchone()[0],1)
                    original=agent.http
                    def lose_heartbeat(route,*args,**kwargs):
                        result=original(route,*args,**kwargs)
                        if route=='/api/agent/heartbeat':
                            raise AgentError('Lost heartbeat receipt')
                        return result
                    with patch.object(agent,'http',side_effect=lose_heartbeat):
                        agent.sync()
                    # Restart with the pending alert, then replay the acknowledged upload.
                    agent=Agent(path,parent.url,mode='windows',activity=FakeActivity())
                    self.assertTrue(agent.sync())
                    with agent.db.connect() as c:
                        self.assertEqual(c.execute('SELECT COUNT(*) FROM clock_alert_outbox').fetchone()[0],0)
                    history=parent.call('/api/parent/audit')['items']
                    self.assertEqual(sum(r['action']=='clock_anomaly' for r in history),1)
                    self.assertEqual(sum(r['action']=='clock_anomaly' for r in agent.snapshot()['audit']),1)
                    child=parent.call('/api/parent/overview')['devices'][0]['child_id']
                    parent.call('/api/parent/children/'+child+'/data','DELETE',{})
                    agent.sync()
                    with agent.db.connect() as c:
                        self.assertEqual(c.execute('SELECT COUNT(*) FROM clock_alert_outbox').fetchone()[0],0)
                    self.assertFalse(any(r['action']=='clock_anomaly' for r in parent.call('/api/parent/audit')['items']))
                    for _ in range(120):
                        parent.call('/api/reports/summary')
                    result=parent.call('/api/reports/summary',status=429)
                    self.assertIn('detail',result)
                    # Throttling reports does not interrupt device management.
                    parent.call('/api/parent/overview')
            finally:
                lab.close()


if __name__=='__main__':
    unittest.main()
