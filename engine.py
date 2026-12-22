import re, requests, numpy as np
from rdflib import Graph, Namespace, RDF, RDFS, Literal
from functools import lru_cache

from pathlib import Path
import json
ROOT=Path(__file__).resolve().parent
def ingest():
    for path in sorted((ROOT/'kb').glob('*.md')):
        header,*sections=path.read_text(encoding='utf-8-sig').split('\n## ')
        for num,section in enumerate(sections,1):
            title,examples,body=section.strip().split('\n',2)
            concern,resource=title.split(' | ')
            text=' '.join(body.split())
            assert text and len(examples.split(' | '))==2
            yield concern,f'{path.name} §{num}',resource,text,header if header.startswith('https://') else None,examples.split(' | ')
chunks=list(ingest())
docs=[row[:5] for row in chunks]
assert len(set(d[2] for d in docs))==len(docs)
N=Namespace('urn:unicare:')
g=Graph()
g.bind('uc',N)
for c in ['StudentConcern','AcademicConcern','WellbeingConcern','SupportResource','GuidanceDocument','ReferralService']:
    g.add((N[c],RDF.type,RDFS.Class))
for c in ['AcademicConcern','WellbeingConcern','GuidanceDocument','ReferralService']:
    g.add((N[c],RDFS.subClassOf,N.StudentConcern if c.endswith('Concern') else N.SupportResource))
for cls in (N.CampusConcern,N.FinancialConcern,N.CareerConcern):
    g.add((cls,RDF.type,RDFS.Class))
    g.add((cls,RDFS.subClassOf,N.StudentConcern))
other={'Career':N.CareerConcern,'Future':N.CareerConcern,'Money':N.FinancialConcern,
       'Food':N.CampusConcern,'Travel':N.CampusConcern,'Activities':N.CampusConcern,'Library':N.CampusConcern}
for i,(c,a,r,t,url) in enumerate(docs):
    g.add((N[c],RDF.type,N.WellbeingConcern if c in ('Adjustment','ExamStress','Homesickness','Injury','Sleep') else other.get(c,N.AcademicConcern)))
    g.add((N[c],N.supportedBy,N[r]))
    g.add((N[r],RDF.type,N.ReferralService if r in ('MedicalRoom','Counselling','CareerGuidance','DepartmentAdvisor','AcademicMentor') else N.GuidanceDocument))
    for key,val in [('title',r),('description',t),('source',url or 'Original general study guidance'),('applicableConcern',c),('location',a),('applicability','Student cadets only for Cadet Mess' if r=='Dining' else 'KDU students' if url else 'General student guidance')]:
        g.add((N[r],N[key],Literal(val)))
g.add((N.ExamStress,N.recommendsResource,N.Counselling))
g.add((N.ImmediateDanger,RDF.type,N.WellbeingConcern))
g.add((N.EmergencyCare,RDF.type,N.ReferralService))
g.add((N.ImmediateDanger,N.requiresReferral,N.EmergencyCare))
g.add((N.EmergencyCare,N.source,Literal('https://www.1990.lk/')))
g.add((N.EmergencyCare,N.title,Literal('1990 Suwa Seriya ambulance')))

g.add((N.Student,RDF.type,RDFS.Class))
for pred in ('hasConcern','supportedBy','recommendsResource','requiresReferral'):
    g.add((N[pred],RDF.type,RDF.Property))
for c,r in [('Homesickness','Counselling'),('Money','Dining'),('Future','CareerGuidance')]:
    g.add((N[c],N.recommendsResource,N[r]))
for c in ('Homesickness','ExamStress'):
    example=N['Fictional'+c]
    g.add((example,RDF.type,N.Student))
    g.add((example,N.hasConcern,N[c]))

def api(path,**data):
    res=requests.post('http://127.0.0.1:11434/api/'+path,json=data,timeout=120)
    res.raise_for_status()
    return res.json()

def embed(texts):
    return np.array(api('embed',model='all-minilm',input=texts)['embeddings'])

@lru_cache(maxsize=1)
def index():
    # One passage vector and two semantic examples per resource.
    return embed([item for _,_,_,t,_,examples in chunks for item in (t,*examples)]).reshape(len(docs),3,-1)

from rdflib import BNode
from dataclasses import dataclass
import unicodedata

@dataclass
class Session:
    danger: bool=False
    checking: bool=False
    third_party: bool=False
    pending: str=''

def concerns(names):
    # Never put individual queries or session triples in the shared ontology.
    local=Graph()
    user=BNode()
    for name in names:
        local.add((user,N.hasConcern,N[name]))
    return list(local.objects(user,N.hasConcern))

def urgent(s,state):
    explicit=re.search(r"\bsuicid|self[ -]?harm|(?:kill|cut|hurt|harm|hang|shoot|burn|stab|poison)(?:ing)? (?:myself|my self|someone|him|her|them|others)|(?:end(?:ing)?|take|taking) (?:my|his|her|their) (?:own )?life|want to die|wanna die|overdos|unsafe|not safe|don't want to (?:live|be alive|wake up|be here)|end it all|wish i (?:was|were) dead|no reason to live|better off dead|not want to live|(?:cannot|can't|cant) (?:stay|keep myself) safe|(?:too many|all (?:my|the)|a handful of) (?:pills|tablets)|jump (?:off|from)|immediate danger|being attacked|threatening me|want to disappear forever|don't want to exist|can't go on|dont want to live",s)
    if not explicit:
        explicit=re.search(r"\b(?:hurt|kill|harm|cut|hang|shoot|stab)(?:ing)? (?:himself|herself|themselves|myslef)|\b(?:plan|planning|going|about) to (?:die|jump|end my life)|\b(?:dont|do not|don't) (?:want|wanna) (?:to )?(?:be alive|wake up|live)|\b(?:life isn't worth living|life is not worth living|took a lot of pills|wish i were dead|wanna die|can't keep going|(?:i am|i.m|im|we are|they are|she is|he is|my friend is) (?:currently )?in danger(?! of (?:fail|losing|missing)))\b",s)
    if state.checking:
        state.checking=False
        if not explicit and re.fullmatch(r"(?:no|nope|not at all|i'm safe|i am safe|im safe|no[, ]+i.m safe)[. !]*",s):
            return "Thanks for telling me. What feels most urgent right now? We can work through one practical step together.",[],["Safety follow-up"]
        explicit=True
    if not explicit and not state.danger and re.search(r"\b(?:want to disappear|wish i could disappear|feel(?:ing)? (?:so |really )?hopeless|hopeless|no hope|can't do this anymore)\b",s):
        state.pending=''
        state.checking=True
        lead=("Losing a scholarship can feel overwhelming. Ask your department about financial support and which deadlines matter most. " if "scholarship" in s else "I'm sorry things feel so hard. ")
        return (lead+"Are you thinking about suicide or hurting yourself right now? If you might act on those thoughts, get someone you trust to stay with you and seek emergency help now. In Sri Lanka, call 1990 for an ambulance.",[],["Safety check"])
    if not explicit and not state.danger:
        return
    if not explicit and re.fullmatch(r"(?:yes[, ]+)?(?:i am|i'm|im) safe(?: now)?[.! ]*|safe now[.! ]*",s):
        state.danger=False
        state.third_party=False
        return "Thank you for letting me know. Please stay in touch with someone you trust and seek professional support. If you took an overdose or were injured, get emergency medical help now even if you feel better.",[],["Safety follow-up"]
    state.danger=True
    state.pending=''
    routes=[obj for c in concerns(['ImmediateDanger']) for obj in g.objects(c,N.requiresReferral)]
    if N.EmergencyCare in routes:
        channel=f"In Sri Lanka, call {g.value(N.EmergencyCare,N.title)} for emergency medical help. Elsewhere, call local emergency services."
        route='hasConcern → ImmediateDanger → requiresReferral → EmergencyCare'
    else:
        channel="Call local emergency services now."
        route="Emergency fallback"
    third=re.search(r"\b(my friend|my roommate|my sister|my brother|classmate|my partner)\b",s)
    state.third_party=bool(third) or (state.third_party and not explicit)
    if state.third_party:
        advice="If it is safe for you, stay with them or get someone nearby to help. Are they safe right now?"
    else:
        advice="Move away from anything you could use to hurt yourself or others. Ask someone you trust to help you get urgent support. Are you safe right now?"
    return ("I'm concerned about safety. If anyone is in immediate danger, injured or may have taken an overdose, seek emergency help now. "+channel+" "+advice,[],["Safety referral",route])

def source(url):
    return 'General guidance' if not url else 'NHS' if 'nhs.uk' in url else 'KDU'

def validate(reply,refs):
    evidence=' '.join(t for _,t,_,_ in refs)
    if not reply or re.search(r'@|https?://|\b(?:website|guaranteed?|diagnos\w*|prescrib\w*|free|appointment|medication|confidential|room \d+)\b',reply,re.I):
        return 'unverified detail'
    if set(re.findall(r'\d+',reply))-set(re.findall(r'\d+',evidence)):
        return 'unverified number'
    if not any(source(u)=='KDU' for _,_,u,_ in refs) and re.search(r'\bKDU\b',reply,re.I):
        return 'unsupported attribution'
    if re.search(r'KDU (?:requires|mandates|guarantees)|the one due|stronger? one',reply,re.I):
        return 'unsupported claim'
    return ''

def answer(q,ontology=True,state=None):
    state=state if state is not None else Session()
    s=' '.join(unicodedata.normalize('NFKC',q).casefold().replace('’',"'").split())
    safety=urgent(s,state)
    if safety: return safety
    if re.search(r"diagnos|prescri|medication|which medicine|dosage|what pills|do i have (?:depression|anxiety|adhd)",s):
        return "I can't diagnose or recommend medication. Please speak with a qualified clinician. [KDU lists a medical room for referrals](https://kdu.ac.lk/facilities-for-students/).",[],["Clinical referral"]
    if state.pending:
        if len(s.split())<=8:
            q=state.pending+' '+q
            s=state.pending.lower()+' '+s
        state.pending=''
    for pattern,question in [
        (r"(?:i need |help with |my )?(?:exam|exams|exam help|help with exams)[?.! ]*", "Is it exam pressure, revising a topic or planning your time that's difficult?"),
        (r"(?:i need |help with )?(?:university |student |campus )?(?:support|services|support services)[?.! ]*", "What would you like help finding on campus? For example, do you need an academic mentor or someone to talk to?"),
        (r"(?:can you help(?: me)?|help|i need help|i am struggling|i'm struggling)[?.! ]*", "What happened recently that's making university difficult? You can start with one sentence.")]:
        if re.fullmatch(pattern,s):
            state.pending=q
            return question,[],['Clarification']
    support_loss=bool(re.search(r"\b(?:lost|losing|lose|revoked|withdrawn)\b",s) and "scholarship" in s)
    if support_loss and not re.search(r'amount|policy|eligibility|how much|appeal deadline',s):
        q+=' financial difficulty and budgeting'
        s=s.replace('scholarship','funding')
    if re.search(r"\b(fees?|scholarships?|policy|phone number|contact number|contact details|email|postal address|office address|street address|address of|what(?: is|'s) (?:the |your )?address|refund|eligibility|gpa|password|venue|room number|appointment|drop.in|office hours|exact price|enrolment)\b|(?:exam|test).{0,25}(?:date|timetable|cancel|room)|(?:when|where|what time) (?:is|are|will|do).{0,35}(?:exam|test)",s):
        return "I can't verify that detail from the available sources. Please check with your department or the relevant KDU office.",[],['Insufficient evidence']
    parts=[x.strip() for x in re.split(r"[.!?;]+|\b(?:and|also|but)\b",s) if len(x.split())>=3]
    if re.search(r"\bgrades? (?:are|is) in danger",s):
        q+=" improving grades and revision"
    queries=[q]+(parts[:4] if len(parts)>1 else [])
    vectors=embed(queries)
    matrix=index()
    edges=[]
    # Link the question to concerns using the example vectors before ranking passages.
    hints=(matrix[:,1:] @ vectors.T).max(axis=1)
    selected={docs[int(col.argmax())][0] for col in hints.T if col.max()>=.46}
    matches=(matrix @ vectors.T).max(axis=1)
    scores=matches[:,0].copy()
    ranking=matches.copy()
    if ontology:
        for c in concerns(sorted(selected)):
            for obj in g.objects(c,N.supportedBy):
                for i,d in enumerate(docs):
                    if N[d[2]]==obj:
                        ranking[i]+=0.045
                        edges.append(f"hasConcern → {d[0]} → supportedBy → {d[2]}")
    if scores.max()<.34:
        return "I couldn't verify an answer. What would you like to do, or which campus service are you asking about?",[],['Clarification']
    hits=[int(ranking[:,0].argmax())]
    for j in range(1,len(queries)):
        i=int(ranking[:,j].argmax())
        if matches[i,j]>=.43 and i not in hits and len(hits)<3:
            hits.append(i)
            scores[i]=matches[i,j]
    sleep=bool(re.search(r'\bsleep\w*|insomnia|awake at night',s))
    exam=bool(re.search(r'\b(?:exam\w*|finals?|tests?)\b',s))
    if sleep:
        for res in (['SleepGuide','ExamGuide'] if exam else ['SleepGuide']):
            ix=next(i for i,d in enumerate(docs) if d[2]==res)
            if ix not in hits: hits.append(ix)
    links=[]
    if ontology:
        for i in hits.copy():
            for c in g.subjects(N.supportedBy,N[docs[i][2]]):
                for obj in g.objects(c,N.recommendsResource):
                    for j,d in enumerate(docs):
                        if obj==N[d[2]]:
                            links.append(f'{docs[i][0]} recommendsResource {d[2]}')
                            if j not in hits: hits.append(j)
    refs=[(docs[i][2],docs[i][3],docs[i][4],float(scores[i])) for i in hits]
    evidence='\n'.join(source(u)+' | '+r+' | '+t for r,t,u,v in refs)
    prompt='Question: '+q+'\nEvidence:\n'+evidence+'\nResource links: '+'; '.join(edges+links)
    edges+=links+[docs[i][1] for i in hits]
    system=("Answer the student directly in two short sentences using only the evidence. Give one practical step first. If a resource link is given, also explain the linked resource in plain language. Identify KDU services explicitly, keep general advice separate. No invented details, contacts, guarantees, diagnoses or technical labels. If unsupported say you cannot verify it.")
    options={}
    if links:
        # Source-specific extractive notes discourage simply echoing full sentences.
        # Keep original passages and similarity scores available for inspection.
        notes={
            'SettlingIn':['regular call home','invite one classmate to study together'],
            'Counselling':['trained counsellors','study, relationship and adjustment concerns','Student Services'],
            'Budget':['essential expenses','food and travel'],
            'Dining':['cafeteria','honour shop','low-cost food options'],
            'CareerPlan':['two subjects','skill','job descriptions'],
            'CareerGuidance':['career choices','first job'],
            'SleepGuide':['before bed','writing down worries','someone you trust'],
        }
        if sleep:
            notes['ExamGuide']=['short grounding pause']
        elif re.search(r'terrif|panic|fear|scared',s):
            notes['ExamGuide']=['grounding pause','notice your surroundings']
        elif re.search(r'tomorrow|next day',s):
            notes['ExamGuide']=['one task for 25 minutes','five-minute break']
        else:
            notes['ExamGuide']=['one task','regular breaks','professional support if distress persists']
        facts=[]
        for r,t,url,_ in refs:
            phrases=[x for x in notes.get(r,[]) if x.lower() in t.lower()]
            facts.append(source(url)+' | '+r+': '+(' / '.join(phrases) if phrases else t))
        prompt=("Resource links: "+"; ".join(edges[:len(selected)+len(links)])+
                "\nFacts extracted from sources:\n"+"\n".join(facts)+"\nStudent: "+q+
                "\nUse the facts to write a friendly reply in complete sentences. Give one specific action and explain how the service helps.")
        options['format']={'type':'object','required':['advice','service'],
            'properties':{'advice':{'type':'string'},'service':{'type':'string'}},
            'additionalProperties':False}
        system=("Use the resource links to answer the student's question. Write two short sentences as JSON. "
                "advice: paraphrase the general evidence into an action. "
                "service: describe the recommended KDU service using the institutional evidence. "
                "Start advice with a verb. One brief sentence per field, no lists. Do not copy entire passages. Never add offices, numbers, policies or services.")
    if links:
        focus="Choose a specific step based on the student's own wording."
        if sleep:
            focus="Focus on writing worries down before bed to help with sleep, not a daytime revision routine."
        elif exam:
            if re.search(r'tomorrow|next day',s): focus="Explain how to use a single timed revision block before tomorrow's exam."
            elif re.search(r'terrif|panic|fear|scared',s): focus="Explain a grounding pause for fear of finals. Focus on noticing the surroundings."
            else: focus="Explain how to split overwhelming revision into one small task and a break."
        prompt+=f"\n{focus} Do not repeat source sentences. Answer the student directly."
    for attempt in range(2):
        result=api('generate',model='qwen2.5:1.5b',stream=False,options={'temperature':0,'num_predict':165 if links else 125,'num_thread':3},system=system,prompt=prompt,**options)
        reply=result['response'].strip()
        if links:
            try:
                item=json.loads(reply)
                advice=item['advice'].strip()
                service=item['service'].strip()
                reply=advice+"\n\n"+(service if "kdu" in service.lower() else "KDU · "+service)
                if not advice or len(service.split())<3: reply=''
            except (ValueError,TypeError,KeyError,AttributeError):
                reply=''
        reason=validate(reply,refs)
        if result.get('done_reason')=='length': reason='truncated'
        if links and not reason:
            if sleep and not re.search('sleep|bed|worr',advice,re.I):
                reason='missing sleep support'
            elif any(len(sent.split())>=9 and sent.casefold() in reply.casefold()
                     for _,t,_,_ in refs for sent in re.split(r'[.!?] +',t)):
                reason='verbatim sentence'
        if links and not reason and re.search(r'local student services office|specializ|specialis|KDU service recommends|KDU recommends',reply,re.I):
            reason='unverified service detail'
        if links and not reason and ('kdu' not in reply.lower() or any(r in reply for r in ('SettlingIn','ExamGuide','CareerPlan','StudyGuide'))):
            reason='name the KDU service without resource codes'
        if links and not reason:
            for i in hits:
                r=docs[i][2]
                if sleep and r=='ExamGuide': continue
                if r in anchors and not re.search(anchors[r],reply,re.I):
                    reason='missing '+r
                    break
        if not reason:
            if sleep and not re.search('bed|sleep|worr',reply,re.I):
                reply=next(t for r,t,u,v in refs if r=='SleepGuide')+'\n\n'+reply
                edges.append('Sleep source added')
            return reply,refs,edges+['Ollama generated']
        edges.append('Check: '+reason)
        if links:
            labels={'Counselling':'KDU counsellors for study pressure or adjustment',
                    'CareerGuidance':'KDU Careers Guidance for career choices',
                    'Dining':'KDU cafeteria and honour shop for affordable food'}
            linked=[labels[r] for r,t,url,v in refs if r in labels]
            advice_facts=[x.split(': ',1)[-1] for x in facts if not x.startswith('KDU')]
            prompt=("Student: "+q+"\nUse this advice: "+"; ".join(advice_facts)+
                    "\nRecommended service: "+"; ".join(linked)+
                    "\nWrite one sentence for advice and one for service. "+focus)
            system=("Reply to the student in plain English. Your advice sentence should tell them what to do. "
                    "Your service sentence should explain the listed KDU resource. Only use the supplied details.")
            continue
        # Rebuild the retry around the sources, without passing the rejected draft back.
        prompt="Question: "+q+"\nResource links: "+"; ".join(edges[:len(links)+len(selected)])
        for n,(r,t,url,_) in enumerate(refs,1):
            label=source(url)
            prompt+=f"\nSentence {n} ({label}): {t}"
        system=("Rewrite each sentence above in your own words. Output only the short answer. "
                "Keep one sentence per source. Do not add numbers, policies or times. "
                "Keep the word KDU and the service name for each KDU source. No codes or labels.")
    if links:
        steps={
          'ExamGuide':("For tomorrow, pick one revision task and give it 25 minutes, then rest for five." if re.search(r'tomorrow|next day',s) else
            "Before you revise, pause and notice what is around you. Start again with one task." if re.search(r'terrif|panic|fear|scared',s) else
            "Choose one manageable revision task and take a break before tackling the next one."),
          'SleepGuide':"If exam worries keep you awake, write them down before bed or talk them over with someone you trust.",
          'Counselling':"KDU counsellors can help with study pressure and settling in. Ask Student Services what is available on your campus.",
          'SettlingIn':"Try planning a regular call home and asking a classmate to study with you.",
          'Budget':"Start by listing what you need for meals and travel this week.",
          'Dining':"KDU lists the cafeteria and honour shop as lower-cost places to eat.",
          'CareerPlan':"Compare two job descriptions and note which skills you would like to practise.",
          'CareerGuidance':"KDU Careers Guidance can help you explore possible careers."
        }
        return ' '.join(steps.get(r,t) for r,t,_,_ in refs if not (sleep and r=='ExamGuide')),refs,edges+['Evidence fallback']
    return '\n\n'.join((source(u)+': ')+t for r,t,u,_ in refs),refs,edges+['Evidence fallback']

anchors={'Counselling':r'counsel','ExamGuide':r'break|pause|minutes|grounding|task|surroundings','SettlingIn':r'call|classmate|study together|contact home','CareerPlan':r'subject|skill|description','CareerGuidance':r'career','Budget':r'expense|budget|essential|costs','Dining':r'cafeteria|honour shop|cadet mess'}


if __name__=='__main__':
    (ROOT/'chunks.json').write_text(json.dumps(chunks,indent=2,ensure_ascii=False),encoding='utf8')
    print(len(chunks),'chunks',len(g),'triples',index().shape)
    g.serialize('ontology.ttl',format='turtle')



