"""Calculate retrieval metrics and aggregate an answer review tied to exact outputs."""
import hashlib,json
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parent
def read_rows():
    return [json.loads(x) for x in (ROOT/'results.jsonl').read_text(encoding='utf8').splitlines()]

def fingerprint(r):
    return hashlib.sha256(json.dumps([r['question'],r['reply'],r['refs']],ensure_ascii=False).encode()).hexdigest()

secondary={6:'Counselling',7:'Counselling',8:'Counselling',9:'Counselling',
           13:'Counselling',14:'Counselling',16:'CareerGuidance',22:'Dining'}
def calculate(rows):
    main=[r for r in rows if r['ontology']]
    supported=[r for r in main if r['id'] in (*range(1,23),31,32)]
    dual=[r for r in supported if r['id'] in secondary]
    def precision(r,k):
        gold={r['target'],secondary.get(r['id'])}
        return len(set(r['found'][:k]) & gold)/k
    metrics=dict(n=len(main),target_hits=sum(r['passed'] for r in main),
        retrieval_n=len(supported),precision_at_1=mean(precision(r,1) for r in supported),
        two_resource_n=len(dual),precision_at_2_dual=mean(precision(r,2) for r in dual),
        generated=sum('Ollama generated' in r['trace'] for r in supported),
        dual_generated=sum('Ollama generated' in r['trace'] for r in dual),
        fallback_ids=[r['id'] for r in supported if 'Evidence fallback' in r['trace']])
    paired={r['id']:r for r in rows if not r['ontology']}
    for label,group in [('without',paired.values()),('with',[r for r in dual if r['id'] in paired])]:
        metrics['paired_p2_'+label]=mean(precision(r,2) for r in group)
    metrics['dual_exact_after_normalization']=[r['id'] for r in dual if
        ''.join(c for c in r['reply'].lower() if c.isalnum())==
        ''.join(c for ref in r['refs'] for c in ref[1].lower() if c.isalnum())]
    review=ROOT/'review.json'
    if review.exists():
        by_digest={x['digest']:x for x in json.loads(review.read_text(encoding='utf8'))['ratings']}
        rated=[by_digest.get(fingerprint(r)) for r in main]
        for key in ('correct','faithful'):
            values=[x[key] for x in rated if x and x[key] is not None]
            metrics[key+'_reviewed']=len(values)
            metrics[key+'_passes']=sum(values)
    return metrics
if __name__=='__main__':
    result=calculate(read_rows())
    print(json.dumps(result,indent=2))
    (ROOT/'metrics.json').write_text(json.dumps(result,indent=2),encoding='utf8')
