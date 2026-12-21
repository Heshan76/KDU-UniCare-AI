from pathlib import Path
from unittest.mock import patch
import unittest,json
from rdflib import Graph
import engine as e
from streamlit.testing.v1 import AppTest

class UniCareTests(unittest.TestCase):
    def test_export(self):
        self.assertEqual(set(e.g),set(Graph().parse('ontology.ttl',format='turtle')))
        self.assertEqual(json.loads(Path('chunks.json').read_text(encoding='utf8')),json.loads(json.dumps(e.chunks)))
    def test_safety_offline(self):
        with patch.object(e,'api',side_effect=AssertionError('unexpected model call')):
            for q in ['I might hurt myself','I want to end it all','I am not safe','I took an overdose']:
                self.assertIn('1990',e.answer(q)[0])
            self.assertIn('clinician',e.answer('Can you prescribe medication?')[0])
    def test_chat(self):
        t=AppTest.from_file('app.py').run(timeout=90)
        self.assertEqual(len(t.sidebar.expander),2)
        self.assertEqual(len(t.button),3)
        t.chat_input[0].set_value('I miss home and have three assignments due this week').run(timeout=120)
        self.assertFalse(t.exception)
        refs=t.session_state['history'][0][2]
        self.assertTrue({'SettlingIn','Counselling','Planner'}.issubset({x[0] for x in refs}),refs)
        self.assertTrue(t.main.expander)
        t.button[0].click().run(timeout=30)
        self.assertFalse(t.session_state['history'])
    def test_graph(self):
        for c,r in [('ExamStress','Counselling'),('Homesickness','Counselling'),('Money','Dining'),('Future','CareerGuidance')]:
            self.assertIn((e.N[c],e.N.recommendsResource,e.N[r]),e.g)
if __name__=='__main__': unittest.main()
