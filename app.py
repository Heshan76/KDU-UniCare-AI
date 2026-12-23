from pathlib import Path
from time import monotonic
from html import escape
from base64 import b64encode
import json
import streamlit as st
import requests
from engine import answer, Session, docs, g, N, source

root=Path(__file__).resolve().parent
logo=str(root/'assets/kdu.png')
st.set_page_config(page_title='UniCare AI • KDU Student Support',page_icon=logo,initial_sidebar_state='auto')
def html(text):
    st.markdown(text,unsafe_allow_html=True)
def asset(name,mime):
    return f'data:image/{mime};base64,'+b64encode((root/'assets'/name).read_bytes()).decode()
html('<style>'+(root/'assets/unicare.css').read_text(encoding='utf-8-sig')+'</style>')
ss=st.session_state
h=ss.setdefault('history',[])
nav=['Student Chat','Resource Library','Knowledge Base','Ontology Explorer','Retrieval Inspector','Evaluation & Metrics']
icons=['chat_bubble_outline','local_library','folder_open','hub','search','bar_chart']
ss.setdefault('view',0)
starters=[
    ('Exam preparation','My exam is tomorrow and I feel overwhelmed. Where do I start?','edit'),
    ('Study planning','I have three assignments due this week. How can I plan my time?','calendar_month'),
    ('Wellbeing & adjustment','I miss home and feel isolated adjusting to campus life.','eco'),
    ('Academic support & services','How can my KDU academic mentor help me?','school')]
def select(i):
    ss.view=i
    ss.nav_change=True

def reset_view_scroll():
    if not ss.pop('nav_change',False):
        return
    # Only navigation resets scroll. Normal chat reruns keep their position.
    ss.nav_serial=ss.get('nav_serial',0)+1
    st.html("""<script>
    (() => {
      const top = () => {
        for (const id of ['stMain','stSidebarContent']) {
          const panel = document.querySelector('[data-testid="'+id+'"]');
          if (panel) panel.scrollTo({top:0,behavior:'instant'});
        }
      };
      requestAnimationFrame(() => requestAnimationFrame(top));
    })();
    </script>"""+f"<!-- navigation {ss.nav_serial} -->",unsafe_allow_javascript=True)

def fill(text):
    ss.message=text
def connection():
    try:
        r=requests.get('http://127.0.0.1:11434/api/tags',timeout=(2,5))
        r.raise_for_status()
        models={m['name'] for m in r.json()['models']}
        if 'qwen2.5:1.5b' in models and any(m.startswith('all-minilm:') for m in models):
            return '#489667','Connected to Ollama (qwen2.5:1.5b)'
        return '#aa6722','Ollama connected · check models'
    except requests.Timeout:
        return '#aa6722','Ollama slow to respond · retrying'
    except (requests.RequestException,KeyError,ValueError):
        return '#a65038','Ollama unavailable'
@st.fragment(run_every=15)
def show_status():
    dot,status=connection()
    html(f'<div class="status"><i class="dot" style="background:{dot}"></i>{status}<small>Ontology-enhanced RAG</small></div>')
with st.sidebar:
    html(f'<div class="brand"><img width="62" alt="KDU" src="{asset("kdu.png","png")}"><div><b>UniCare AI</b><small>KDU · Student Support</small></div></div>')
    show_status()
    for i,title in enumerate(nav):
        if i in (0,2):
            with st.container(key=f"navsection{i}"):
                st.caption("WORKSPACE" if i==0 else "RESEARCH TOOLS")
        st.button(title,icon=f':material/{icons[i]}:',key=f'nav{i}',width='stretch',type='primary' if ss.view==i else 'secondary',on_click=select,args=(i,))
    html('<div class="navlabel">WHAT IS UNICARE?</div><div class="info box">UniCare helps KDU undergraduates with study challenges, exam stress, wellbeing and campus services.</div><div class="navlabel">WHERE MY HELP ENDS</div><div class="info">I can’t access grades, make official decisions or diagnose conditions. This chat is not monitored for emergencies.</div><div class="navlabel">SUPPORT</div>')
    with st.expander('See example questions',icon=':material/help_outline:'):
        for _,question,_ in starters: st.caption(question)
    with st.expander('When to get human support',icon=':material/favorite_border:'):
        st.write('For personal support, contact [KDU student services](https://kdu.ac.lk/facilities-for-students/). For medical emergencies in Sri Lanka, call [1990](https://www.1990.lk/).')


def detail(refs,edges,duration):
    for r,t,url,v in refs:
        st.markdown(f'**{r}** · '+(f'[{source(url)}]({url})' if url else 'General guidance'))
        st.write(t)
        st.caption(f'Similarity {v:.3f}')
    st.caption(' · '.join(edges+[f'{duration:.1f} s']))

if ss.view:
    st.title(nav[ss.view])
    if ss.view in (1,2):
        library=ss.view==1
        st.caption('Browse student guidance and official sources.' if library else f'{len(docs)} passages loaded from local Markdown files')
        term=st.text_input('Search resources',placeholder='Search by keyword…').strip().casefold()
        matches=[d for d in docs if term in ' '.join(d[:4]).casefold()]
        if not matches: st.info('No matching passages. Try a shorter search.')
        for concern,section,name,body,url in matches:
            with st.expander(f'{name} · {source(url)}' if library else f'{section} — {name}'):
                st.write(body)
                if url: st.markdown(f'[{source(url)} source ↗]({url})')
                if not library: st.caption(f'{concern} → supportedBy → {name}')
    elif ss.view==3:
        st.caption(f'Live RDF graph · {len(g)} triples')
        triples=sorted((str(a).split(':')[-1],str(b).split(':')[-1],str(c).split(':')[-1]) for a,b,c in g if b in (N.hasConcern,N.supportedBy,N.recommendsResource,N.requiresReferral))
        pred=st.selectbox('Relationship',['All']+sorted({b for _,b,_ in triples}))
        st.table([dict(Subject=a,Relationship=b,Object=c) for a,b,c in triples if pred in ('All',b)])
        with st.expander('Turtle representation'): st.code(g.serialize(format='turtle'),language='turtle')
    elif ss.view==4:
        st.caption('Inspect the evidence used in this chat session.')
        if h:
            idx=st.selectbox('Student message',list(reversed(range(len(h)))),format_func=lambda j:f'{j+1}. {h[j][0][:90]}')
            question,msg,refs,edges,duration=h[idx]
            st.write(question)
            detail(refs,edges,duration)
            st.subheader('Reply')
            st.write(msg)
        else:
            st.info('Send a message in Student Chat to inspect its sources and decision trace.')
            st.button('Open Student Chat',on_click=select,args=(0,))
    elif ss.view==5:
        m=json.loads((root/'metrics.json').read_text(encoding='utf8'))
        st.caption('Saved regression results · fictional questions')
        a,b,c=st.columns(3)
        a.metric('Expected targets',f"{m['target_hits']}/{m['n']}")
        b.metric('First matches',f"{m['authored_top1_hits']}/{m['retrieval_n']}")
        links=m['paired_link_activation']
        c.metric('Graph links added',f'{sum(links.values())}/{len(links)}')
        st.write(m['interpretation'])
        st.caption(m['independent_review'])
        for line in (root/'results.jsonl').read_text(encoding='utf8').splitlines():
            row=json.loads(line)
            if row['ontology']:
                with st.expander(f"{row['id']}. {row['question']}"):
                    st.write(row['reply'])
                    detail(row['refs'],row['trace'],row['seconds'])
    reset_view_scroll()
    st.stop()

student=root/'student.local.txt'
if student.exists():
    credit=' · '.join(student.read_text(encoding='utf-8-sig').splitlines()[:2])
    html(f'<div class="notice">{escape(credit)} · Intake 41</div>')
html(f"""<div class="hero{' active-chat' if h else ''}"><div><div class="hello">✧ &nbsp; Welcome to UniCare AI</div><div class="big">How can I <br>help you today?</div><div class="intro">Let’s talk about your studies, exam preparation, wellbeing or campus services.</div></div><img alt="Illustrated university campus" src="{asset('campus.svg','svg+xml')}"></div>""")
if not h:
    html('<div class="starters">Conversation starters</div>')
    for offset in (0,2):
        for i,col in enumerate(st.columns(2,gap='small'),offset):
            title,text,icon=starters[i]
            col.button(f'**{title}**  \n{text}',icon=f':material/{icon}:',key=f'starter{i}',width='stretch',on_click=fill,args=(text,))
else:
    if st.button('New chat',key='new_chat',icon=':material/add:'):
        h.clear()
        ss.nav_change=True
        ss.pop('support_state',None)
        st.rerun()
for q,msg,refs,edges,duration in h:
    html('<div class="ask">'+escape(q)+'</div>')
    with st.chat_message('assistant',avatar=logo):
        st.write(msg)
        if refs:
            with st.expander('Sources and details'):
                detail(refs,edges,duration)
q=st.chat_input('Ask UniCare anything…',max_chars=2000,key='message')
if q and q.strip():
    start=monotonic()
    try:
        with st.spinner('Checking resources…'):
            result=answer(q,state=ss.setdefault('support_state',Session()))
        h.append((q,*result,monotonic()-start))
        st.rerun()
    except requests.RequestException:
        st.error('Could not reach the local model. Check Ollama and try again.')

reset_view_scroll()
