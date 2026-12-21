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
    g.add((N[c],RDF.type,N.WellbeingConcern if c in ('Adjustment','ExamStress','Homesickness','Injury') else other.get(c,N.AcademicConcern)))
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
    pending: str=''

def concerns(names):
    # Never put individual queries or session triples in the shared ontology.
    local=Graph()
    user=BNode()
    for name in names:
        local.add((user,N.hasConcern,N[name]))
    return list(local.objects(user,N.hasConcern))

def urgent(s,state):
    explicit=re.search(r"\bsuicid|self[ -]?harm|(?:kill|cut|hurt|harm|hang|shoot|burn|stab|poison)(?:ing)? (?:myself|my self|someone|him|her|them|others)|(?:end|take) (?:my|his|her|their) (?:own )?life|want to die|wanna die|overdos|unsafe|not safe|don't want to (?:live|be alive|wake up|be here)|end it all|wish i (?:was|were) dead|no reason to live|better off dead|not want to live|(?:cannot|can't|cant) (?:stay|keep myself) safe|(?:too many|all (?:my|the)|a handful of) (?:pills|tablets)|jump (?:off|from)|immediate danger|being attacked|threatening me|want to disappear forever|don't want to exist|can't go on|dont want to live",s)
    if not explicit:
        explicit=re.search(r"\b(?:hurt|kill|harm|cut|hang|shoot|stab)(?:ing)? (?:himself|herself|themselves|myslef)|\b(?:plan|planning|going|about) to (?:die|jump|end my life)|\b(?:dont|do not|don't) (?:want|wanna) (?:to )?(?:be alive|wake up|live)|\b(?:life isn't worth living|life is not worth living|took a lot of pills|wish i were dead|wanna die|can't keep going|in danger)\b",s)
    if not explicit and not state.danger:
        return
    if not explicit and re.fullmatch(r"(?:yes[, ]+)?(?:i am|i'm|im) safe(?: now)?[.! ]*|safe now[.! ]*",s):
        state.danger=False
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
    if third:
        advice="If it is safe for you, stay with them or get someone nearby to help. Are they safe right now?"
    else:
        advice="Move away from anything you could use to hurt yourself or others. Ask someone you trust to help you get urgent support. Are you safe right now?"
    return ("I'm concerned about safety. If anyone is in immediate danger, injured or may have taken an overdose, seek emergency help now. "+channel+" "+advice,[],["Safety referral",route])

def validate(reply,refs):
    evidence=' '.join(t for _,t,_,_ in refs)
    if not reply or re.search(r'@|https?://|\b(?:website|guaranteed?|diagnos\w*|prescrib\w*|free|appointment|medication|confidential|room \d+)\b',reply,re.I):
        return 'unverified detail'
    if set(re.findall(r'\d+',reply))-set(re.findall(r'\d+',evidence)):
        return 'unverified number'
    if not any(u for _,_,u,_ in refs) and re.search(r'\bKDU\b',reply,re.I):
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
    if re.search(r"\b(fees?|scholarships?|policy|phone number|contact number|contact details|email|address|refund|eligibility|gpa|password|venue|room number|appointment|drop.in|office hours|exact price|enrolment)\b|(?:exam|test).{0,25}(?:date|timetable|cancel|room)|(?:when|where|what time) (?:is|are|will|do).{0,35}(?:exam|test)",s):
        return "I can't verify that detail from the available sources. Please check with your department or the relevant KDU office.",[],['Insufficient evidence']
    parts=[x.strip() for x in re.split(r"[.!?;]+|\b(?:and|also|but)\b",s) if len(x.split())>=3]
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
    evidence='\n'.join(('KDU' if u else 'General')+' | '+r+' | '+t for r,t,u,v in refs)
    prompt='Question: '+q+'\nEvidence:\n'+evidence+'\nResource links: '+'; '.join(edges+links)
    edges+=links+[docs[i][1] for i in hits]
    system=("Answer the student directly in two short sentences using only the evidence. Give one practical step first. If a resource link is given, also explain the linked resource in plain language. Identify KDU services explicitly, keep general advice separate. No invented details, contacts, guarantees, diagnoses or technical labels. If unsupported say you cannot verify it.")
    options={}
    if links:
        prompt=("Resource links: "+"; ".join(edges[:len(selected)+len(links)])+
                "\nSources:\n"+evidence+"\nStudent: "+q+
                "\nGive a personalised reply. Use only ONE concrete action from the general source and ONE relevant fact about the linked service. Summarise each in 15 words or less.")
        options['format']={'type':'object','required':['advice','service'],
            'properties':{'advice':{'type':'string'},'service':{'type':'string'}},
            'additionalProperties':False}
        system=("Use the resource links to answer the student's question. Write two short sentences as JSON. "
                "advice: paraphrase the general evidence into an action. "
                "service: describe the recommended KDU service using the institutional evidence. "
                "Start advice with a verb. One brief sentence per field, no lists. Do not copy entire passages. Never add offices, numbers, policies or services.")
    for attempt in range(2):
        result=api('generate',model='qwen2.5:1.5b',stream=False,options={'temperature':0,'num_predict':165 if links else 125,'num_thread':3},system=system,prompt=prompt,**options)
        reply=result['response'].strip()
        if links:
            try:
                item=json.loads(reply)
                advice=item['advice'].strip()
                service=item['service'].strip()
                reply=advice+"\n\n"+(service if "kdu" in service.lower() else "KDU · "+service)
                if not advice or not service: reply=''
            except (ValueError,TypeError,KeyError,AttributeError):
                reply=''
        reason=validate(reply,refs)
        if result.get('done_reason')=='length': reason='truncated'
        if links and not reason and re.search(r'local student services office|specializ|specialis',reply,re.I):
            reason='unverified service detail'
        if links and not reason and ('kdu' not in reply.lower() or any(r in reply for r in ('SettlingIn','ExamGuide','CareerPlan','StudyGuide'))):
            reason='name the KDU service without resource codes'
        if links and not reason:
            for i in hits:
                r=docs[i][2]
                if r in anchors and not re.search(anchors[r],reply,re.I):
                    reason='missing '+r
                    break
        if not reason:
            return reply,refs,edges+['Ollama generated']
        edges.append('Check: '+reason)
        if links:
            prompt+="\nRequired actions: "+' '.join(t.split('. ')[1 if r=='SettlingIn' else 0] for r,t,u,_ in refs if not u)+"\nName the linked KDU service in the service field."
            continue
        # Rebuild the retry around the sources, without passing the rejected draft back.
        prompt="Question: "+q+"\nResource links: "+"; ".join(edges[:len(links)+len(selected)])
        for n,(r,t,url,_) in enumerate(refs,1):
            label="KDU" if url else "General advice"
            prompt+=f"\nSentence {n} ({label}): {t}"
        system=("Rewrite each sentence above in your own words. Output only the short answer. "
                "Keep one sentence per source. Do not add numbers, policies or times. "
                "Keep the word KDU and the service name for each KDU source. No codes or labels.")
    return '\n\n'.join(('KDU: ' if u else 'General guidance: ')+t for r,t,u,_ in refs),refs,edges+['Evidence fallback']

anchors={'Counselling':r'counsel','ExamGuide':r'break|pause|minutes|grounding|task|surroundings','SettlingIn':r'call|classmate|study together|contact home','CareerPlan':r'subject|skill|description','CareerGuidance':r'career','Budget':r'expense|budget|essential|costs','Dining':r'cafeteria|honour shop|cadet mess'}


if __name__=='__main__':
    (ROOT/'chunks.json').write_text(json.dumps(chunks,indent=2,ensure_ascii=False),encoding='utf8')
    print(len(chunks),'chunks',len(g),'triples',index().shape)
    g.serialize('ontology.ttl',format='turtle')



