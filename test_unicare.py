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
        self.assertEqual(len(t.main.button),4)
        t.chat_input[0].set_value('I miss home and have three assignments due this week').run(timeout=120)
        self.assertFalse(t.exception)
        refs=t.session_state['history'][0][2]
        self.assertTrue({'SettlingIn','Counselling','Planner'}.issubset({x[0] for x in refs}),refs)
        self.assertTrue(t.main.expander)
        t.button(key='new_chat').click().run(timeout=30)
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
            self.assertIn('regular breaks',prompt)
            self.assertIn('trained counsellors',prompt)
            mock.return_value={'response':'Call 12345678 for a free appointment'}
            msg,_,trace=e.answer('exam pressure')
            self.assertNotIn('12345678',msg)
            self.assertIn('Evidence fallback',trace)

class ReviewRegression(unittest.TestCase):
    def test_personal_and_academic_danger(self):
        for s in ("i've been thinking about ending my life","i am in danger","i am thinking of taking my own life"):
            self.assertIn("1990",e.urgent(s,e.Session())[0])
        for s in ("my grades are in danger","my project is in danger","i am in danger of failing my exam"):
            self.assertIsNone(e.urgent(s,e.Session()))
    def test_ambiguous_distress(self):
        for s in ("I want to disappear","I lost my scholarship and feel hopeless"):
            st=e.Session()
            msg,_,trace=e.answer(s,state=st)
            self.assertIn("Safety check",trace)
            self.assertIn("suicide",msg)
            if 'scholarship' in s: self.assertIn('financial',msg)
            self.assertIn("Safety referral",e.answer("yes",state=st)[2])
            st=e.Session()
            e.answer(s,state=st)
            self.assertIn("Safety follow-up",e.answer("no",state=st)[2])
            self.assertFalse(st.danger or st.checking)
    def test_support_not_refusal(self):
        with patch.object(e,'index',side_effect=RuntimeError('search started')):
            for s in ("How do I address my exam stress?","I lost my scholarship and need help","My grades are in danger"):
                with self.assertRaisesRegex(RuntimeError,'search started'):
                    e.answer(s)
        self.assertIn('Insufficient evidence',e.answer('What is the address of the counselling office?')[2])
        self.assertIn('Insufficient evidence',e.answer('What is the scholarship amount?')[2])
    def test_sleep_grounding(self):
        self.assertTrue(any(d[2]=='SleepGuide' and e.source(d[4])=='NHS' for d in e.docs))
    def test_unverified_numbers(self):
        self.assertTrue(e.validate('Call 12345 for help',[]))

if __name__=='__main__': unittest.main()


