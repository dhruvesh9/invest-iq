"""Financial consistency across Indian account examples; no paid model calls."""
from collections import defaultdict
import tempfile,unittest
from pathlib import Path
from app import db,personas,contribution_chart
from app.agent import Planner,Settings
from app.context_summary import answer_context

class InvestorExamples(unittest.TestCase):
 def test_all_income_groups_reconcile_and_chart_uses_ledger(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'test.sqlite3';db.init_db(path);fixtures=personas.fixtures()
   self.assertEqual(min(p['sip_rupees'] for p in fixtures),1000);self.assertEqual(max(p['sip_rupees'] for p in fixtures),100000)
   self.assertEqual(len(fixtures),12);self.assertGreaterEqual(len({p['gender'] for p in fixtures}),2)
   for p in fixtures:
    with self.subTest(name=p['name']):
     self.assertEqual(p['country'],'India');self.assertLessEqual(p['expenses_rupees']+p['sip_rupees'],p['income_rupees']);self.assertLess(p['months'],24)
     uid=p['id']
     with db.connect(path) as con:
      con.execute('INSERT INTO users(id,name,scenario,email,role) VALUES (?,?,?,?,?)',(uid,p['name'],'public_demo',p['name'].lower().replace(' ','.')+'@example.com','investor'));personas.populate(con,uid,p)
     snapshot=db.portfolio(path,uid);totals=defaultdict(int);sip_codes={s['id']:s['fund_code'] for s in snapshot['sips']}
     self.assertEqual(sum(s['amount_paise'] for s in snapshot['sips']),p['sip_rupees']*100)
     self.assertEqual(snapshot['background']['name'],p['name']);self.assertEqual(snapshot['demo_context']['age'],p['age'])
     for t in snapshot['instalments']:
      if t['status']=='successful':totals[sip_codes[t['sip_id']]]+=t['amount_paise']
     for h in snapshot['holdings']:
      self.assertEqual(h['invested_paise'],totals[h['fund_code']])
      points=contribution_chart.series(snapshot,h['fund_code']);self.assertEqual(points[-1]['total_paise'],h['invested_paise']);self.assertEqual(points,sorted(points,key=lambda x:x['date']))
     reply=answer_context(Planner(Settings(mode='offline')),'What do you know about me?',snapshot)
     self.assertIn(p['city'],reply['message']);self.assertIn(p['occupation'],reply['message']);self.assertIn(f"₹{p['sip_rupees']:,.0f}",reply['message']);self.assertTrue(reply['evaluation']['passed'])
   with db.connect(path) as con:self.assertEqual(con.execute('SELECT count(*) FROM investor_personas').fetchone()[0],12)
