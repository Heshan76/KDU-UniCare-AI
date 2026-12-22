"""Regression metrics. The authored links are not independent relevance labels."""
import csv,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def read_rows():
    return [json.loads(x) for x in (ROOT/'results.jsonl').read_text(encoding='utf8').splitlines()]
def fingerprint(r):
    data=[r['question'],r['reply'],r['refs']]
    return hashlib.sha256(json.dumps(data,ensure_ascii=False).encode()).hexdigest()

secondary={6:'Counselling',7:'Counselling',8:'Counselling',9:'Counselling',
           13:'Counselling',14:'Counselling',16:'CareerGuidance',22:'Dining'}
def overlap(r):
    # Fraction of reply five-word spans found verbatim in any retrieved passage.
    def spans(s):
        w=re.findall(r"\w+",s.lower())
        return [tuple(w[i:i+5]) for i in range(len(w)-4)]
    source={s for ref in r['refs'] for s in spans(ref[1])}
    reply=spans(r['reply'])
    return round(sum(x in source for x in reply)/len(reply),3) if reply else None

def calculate(rows):
    main=[r for r in rows if r['ontology']]
    controls={r['id']:r for r in rows if not r['ontology']}
    dual=[r for r in main if r['id'] in secondary]
    supported=[r for r in main if r['target'] not in ('Safety check','Safety referral','Clinical referral','Clarification','Insufficient evidence')]
    paired={r['id']:secondary[r['id']] in r['found'] and secondary[r['id']] not in controls[r['id']]['found'] for r in dual if r['id'] in controls}
    metrics=dict(n=len(main),target_hits=sum(r['passed'] for r in main),
        failed_cases=[r['id'] for r in main if not r['passed']],
        retrieval_n=len(supported),
        authored_top1_hits=sum(r['found'][:1]==[r['target']] for r in supported),
        paired_link_activation=paired,
        interpretation="Authored regression targets and expected graph links only. No independent retrieval improvement estimate.",
        dual_generated=sum('Ollama generated' in r['trace'] for r in dual),
        fallback_ids=[r['id'] for r in supported if 'Evidence fallback' in r['trace']],
        linked_five_word_overlap={r['id']:overlap(r) for r in dual},
        distinct_exam_replies=len({r['reply'] for r in main if r['id'] in (6,7,8,9)}))
    metrics['independent_review']='Pending. Historical review.json was AI-assisted and is not a score for this run.'
    return metrics

def export():
    rows=read_rows()
    result=calculate(rows)
    print(json.dumps(result,indent=2))
    (ROOT/'metrics.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    # Blank template only. Reviewers fill in a separate copy.
    with (ROOT/'human_review_template.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['case','digest','question','reply','evidence','correct_0_1','faithful_0_1_or_NA','source1_relevant','source2_relevant','notes'])
        for r in rows:
            if r['ontology']:
                writer.writerow([r['id'],fingerprint(r),r['question'],r['reply'],' | '.join(x[1] for x in r['refs']),'','','','',''])
if __name__=='__main__': export()
