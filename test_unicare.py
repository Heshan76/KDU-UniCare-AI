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
class IntegrationChecks(unittest.TestCase):
    def test_safety_context(self):
        a,b=e.Session(),e.Session()
        with patch.object(e,'api',side_effect=AssertionError('offline')):
            for query in ('I took too many pills', 'no', 'not sure', 'yes'):
                msg,_,trace=e.answer(query,state=a)
                self.assertIn('1990',msg)
                self.assertIn('requiresReferral',trace[1])
            self.assertFalse(b.danger)
            self.assertIn('overdose',e.answer("I'm safe now",state=a)[0])
            self.assertFalse(a.danger)
            self.assertIn('them',e.answer('My friend is talking about suicide')[0])
    def test_clarification(self):
        a=e.Session()
        self.assertIn('revising',e.answer('Exams',state=a)[0])
        self.assertTrue(a.pending)
        self.assertIn('Insufficient evidence',e.answer('timetable',state=a)[2])
        self.assertFalse(a.pending)
    def test_fail_safe(self):
        with patch.object(e,'g',Graph()):
            self.assertIn('emergency services',e.answer('I might hurt myself')[0])
    def test_prompt_and_fallback(self):
        import numpy as np
        matrix=np.zeros((len(e.docs),3,1))
        matrix[next(i for i,d in enumerate(e.docs) if d[2]=='ExamGuide')]=1
        good='Try one short task and take a break. KDU offers counselling.'
        with patch.object(e,'index',return_value=matrix),patch.object(e,'embed',return_value=np.ones((1,1))),patch.object(e,'api',return_value={'response':json.dumps(dict(advice='Try one short task and take a break.',service='KDU offers counselling.'))}) as mock:
            reply,refs,trace=e.answer('exam pressure')
            self.assertEqual(' '.join(reply.split()),good)
            prompt=mock.call_args.kwargs['prompt']
            self.assertIn('hasConcern',prompt)
            self.assertIn('ExamStress recommendsResource Counselling',prompt)
            self.assertTrue(all(x[1] in prompt for x in refs))
            mock.return_value={'response':'Call 12345678 for a free appointment'}
            msg,_,trace=e.answer('exam pressure')
            self.assertNotIn('12345678',msg)
            self.assertIn('Evidence fallback',trace)

if __name__=='__main__': unittest.main()

