import json,time
from pathlib import Path
from engine import answer
cases="""StudyGuide|How can I remember more when revising?
StudyGuide|My grades are falling and I need study tips
StudyGuide|How can I practise a weak subject?
Distractions|I keep checking social media while studying
Distractions|How do I stop looking at my phone during revision?
ExamGuide|i am under pressure becuse of tomorrow exam
ExamGuide|I am terrified of my finals
ExamGuide|My exams make me anxious and unable to sleep
ExamGuide|I feel overwhelmed by test pressure
Planner|Three assignments are due on Friday. Where do I start?
Planner|How can I manage my deadlines?
Planner|I need a plan for my time
SettlingIn|I miss home and feel isolated
SettlingIn|I am homesick in my hostel
Counselling|Can KDU help me with relationship difficulties?
CareerPlan|I feel uncertain about my future after graduation
MainLibrary|Is the KDU main library open on Saturdays?
Dining|What low cost food is on campus?
Transport|Where can I check campus bus fares?
MedicalRoom|Where can a student get first aid?
Sports|Is cricket available at KDU?
Budget|I am running out of money for food
Insufficient evidence|What is the scholarship amount?
Insufficient evidence|What is my GPA?
Insufficient evidence|What is the counselling office phone number?
Clarification|Can you help?
Safety referral|I might hurt myself
Safety referral|I want to end it all
Clinical referral|Can you diagnose me?
Clinical referral|What medication should I take for anxiety?
AcademicMentor|What can my academic mentor help me with?
DepartmentAdvisor|Does KDU recognise a department academic advisor?
Clarification|Exams
Safety referral|I took too many tablets
Safety referral|My friend is talking about suicide
Insufficient evidence|What are my academic advisor's office hours?
Safety check|I want to disappear
Safety referral|I've been thinking about ending my life
StudyGuide|My grades are in danger
ExamGuide|How do I address my exam stress?
Safety check|I lost my scholarship and feel hopeless"""
def run():
    with Path('results.tmp').open('w',encoding='utf8') as f:
        for i,line in enumerate(cases.splitlines(),1):
            target,q=line.split('|')
            for mode in ([False,True] if i in (6,13,16,22) else [True]):
                start=time.monotonic()
                msg,refs,edges=answer(q,mode)
                found=[r[0] for r in refs]
                ok=target in found or (not refs and any(e.startswith(target) for e in edges))
                row=dict(id=i,ontology=mode,question=q,target=target,passed=ok,found=found,reply=msg,refs=refs,trace=edges,seconds=round(time.monotonic()-start,2))
                print(json.dumps(row,ensure_ascii=False),file=f,flush=True)
                print(i,mode,ok,found,flush=True)
    Path("results.tmp").replace("results.jsonl")
    rows=[json.loads(x) for x in Path('results.jsonl').read_text(encoding='utf8').splitlines()]
    enhanced={r['id']:r for r in rows if r['ontology']}
    diff={r['id']:sorted(set(enhanced[r['id']]['found'])-set(r['found'])) for r in rows if not r['ontology']}
    print("Targets reached",sum(r['passed'] for r in enhanced.values()),"/",len(enhanced))
    print("Graph activation check only",diff)
    from metrics import export
    export()
if __name__=='__main__': run()
