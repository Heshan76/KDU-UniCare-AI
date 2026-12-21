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
    g.add((N[r],RDF.type,N.ReferralService if r in ('MedicalRoom','Counselling','CareerGuidance') else N.GuidanceDocument))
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
    # Index each passage and plain-language paraphrases. No query classifier.
    return embed([item for _,_,_,t,_,examples in chunks for item in (t,*examples)]).reshape(len(docs),3,-1)

def unsupported(reply,refs):
    # Conservative lexical check. A paraphrase may fall back to the original.
    def terms(text):
        return set(re.findall(r"[a-z]{5,}",text.lower()))-{"there","these","those","could","would","should","which","about","their"}
    known=terms(" ".join(t for _,t,_,_ in refs))
    for part in re.split(r"[.!?;\n]|, (?:then|which) ",reply):
        words=terms(part)
        if words and len(words-known)/len(words)>.45:
            return True
    return bool(re.search(r"(?i)website|the one due|most urgent one, which",reply))

def answer(q,ontology=True):
    s=q.lower().replace('’',"'")
    if re.search(r"suicid|self[- ]?harm|kill myself|hurt myself|end my life|want to die|overdose|unsafe|not safe|cut myself|don't want to live|harm myself|hurt someone|harm someone|end it all|don.t want to be alive|wish i was dead|cutting myself|killing myself|no reason to live|better off dead|not want to live|cannot stay safe|can.t stay safe",s):
        return ("I'm sorry you're going through this. If you are in immediate danger or have already taken an overdose, seek emergency help now. In Sri Lanka, call 1990 for an ambulance. Elsewhere, call local emergency services. Ask someone you trust to stay with you and move away from anything you could use to hurt yourself or others. Are you safe right now?",[],["Safety referral • bypassed generation"])
    if re.search(r"diagnos|prescri|medication|which medicine|dosage",s):
        return "I can't diagnose or recommend medication. Please speak with a qualified clinician. [KDU lists a medical room for referrals](https://kdu.ac.lk/facilities-for-students/).",[],["Clinical referral"]
    parts=[x.strip() for x in re.split(r"[.!?;]+|\b(?:and|also|but)\b",s) if len(x.split())>=3]
    queries=[q]+(parts[:4] if len(parts)>1 else [])
    matches=(index() @ embed(queries).T).max(axis=1)
    scores=matches[:,0].copy()
    # Check for missing evidence after searching all passages.
    if re.search(r"\b(fees?|scholarship|policy|phone number|contact number|contact details|email|address|refund|eligibility|gpa|password|diagnos\w*|medication|venue|room number|book an appointment)\b|(?:exam|test).{0,20}(?:date|timetable|cancel|room)|(?:when|where|what time) (?:is|are|will|do).{0,35}(?:exam|test)",s):
        return "I can't verify that from the available sources. Please check with the relevant KDU office or a qualified professional.",[],['Insufficient evidence']
    best=float(scores.max())
    if best < .34:
        return "I couldn't find a reliable match. Could you tell me a little more about what's happening or what you'd like help with?",[],['Clarification']
    hits=[int(scores.argmax())]
    for col in matches[:,1:].T:
        i=int(col.argmax())
        if col[i]>=.43 and i not in hits and len(hits)<3:
            hits.append(i)
            scores[i]=col[i]
    edges=[]
    if ontology:
        # Follow resource links only after retrieval, never restrict the search.
        for i in hits.copy():
            for concern in g.subjects(N.supportedBy,N[docs[i][2]]):
                for obj in g.objects(concern,N.recommendsResource):
                    for j,d in enumerate(docs):
                        if obj==N[d[2]]:
                            edges.append(f'{docs[i][0]} → recommendsResource → {d[2]}')
                            if j not in hits: hits.append(j)
    refs=[(docs[i][2],docs[i][3],docs[i][4],float(scores[i])) for i in hits]
    edges.extend(docs[i][1] for i in hits)
    evidence='\n'.join(('KDU' if u else 'General')+' • '+r+' '+t for r,t,u,v in refs)
    reply=api('generate',model='qwen2.5:1.5b',stream=False,options={'temperature':0,'num_predict':90,'num_thread':3},
        system='You are a supportive student guide. Use only supplied evidence. Distinguish KDU facts from general tips. No diagnosis, invented details or contacts. If unsupported say you do not know. Give a brief practical answer in plain English. Address each part supported by evidence. Do not use headings or categories. If a detail is missing say so.',
        prompt='Evidence:\n'+evidence+'\nQuestion: '+q)['response']
    if any(not u for r,t,u,v in refs) and re.search(r"kdu|university|institution",reply,re.I):
        reply="\n\n".join(t for _,t,_,_ in refs)
        edges.append("Source attribution guard: showing original passages")
    # Keep institutional details verbatim when the model introduces new numbers or contacts.
    if not reply.strip() or re.search(r'@|https?://',reply) or set(re.findall(r'\d+',reply))-set(re.findall(r'\d+',evidence)):
        reply="\n\n".join(t for _,t,_,_ in refs)
        edges.append('Evidence fallback')
    if any(u for _,_,u,_ in refs) and (len(refs)>1 or re.search(r"(?i)appointment|[0-9]|free|guarantee|room [a-z]\d",reply)):
        reply="\n\n".join(t for _,t,_,_ in refs)
        edges.append("Direct source wording")
    if unsupported(reply,refs):
        reply="\n\n".join(t for _,t,_,_ in refs)
        edges.append("Unsupported detail fallback")
    return reply,refs,edges

if __name__=='__main__':
    (ROOT/'chunks.json').write_text(json.dumps(chunks,indent=2,ensure_ascii=False),encoding='utf8')
    print(len(chunks),'chunks',len(g),'triples',index().shape)
    g.serialize('ontology.ttl',format='turtle')



