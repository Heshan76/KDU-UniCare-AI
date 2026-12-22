from pathlib import Path
from time import monotonic
from html import escape
import streamlit as st
from engine import answer, Session
import requests

root=Path(__file__).parent
logo=str(root/'assets/kdu.png')
st.set_page_config(page_title='UniCare • KDU',page_icon=logo,initial_sidebar_state='collapsed')
st.markdown("""<style>
#MainMenu,[data-testid=stMainMenu],[data-testid=stMainMenuButton],[data-testid=stToolbarActions],.stDeployButton,[data-testid=stAppDeployButton]{display:none!important}
.stMainBlockContainer{padding-top:3.8rem}
.stApp,header[data-testid=stHeader],[data-testid=stBottom]>div{background:#F7F9F7!important;color:#223026}
[data-testid=stChatMessage]{background:white;border:1px solid #dce7df;border-radius:18px;padding:1rem}
.ask{background:#D9FDD3;margin-left:auto;width:fit-content;max-width:85%;padding:12px 18px;border-radius:18px 18px 4px 18px;white-space:pre-wrap;overflow-wrap:anywhere}
.brand{font-size:22px;font-weight:750;color:#29543a}
small{color:#50675a}
[data-testid=stBottom]{padding-bottom:1.7rem}
footer.credit{position:fixed;bottom:0;left:0;width:100%;background:#315943;text-align:center;font-size:12px;padding:5px;color:#F7FCF8;z-index:999}
</style>""",unsafe_allow_html=True)
with st.sidebar:
    st.markdown("""
    <style>
    [data-testid="stSidebar"] {background:#EBF1EC;border-right:1px solid #D8E2DC}
    [data-testid="stSidebar"] details {background:#fff;border:1px solid #D8E2DC;border-radius:14px}
    [data-testid="stSidebar"] summary:hover {background:#DCEBE0;color:#285138}
    [data-testid="stSidebar"] details[open] summary {color:#285138;font-weight:600}
    .guide-intro {padding:20px;border-radius:18px;background:#315943;color:white;line-height:1.5}
    .guide-intro strong {display:block;font-size:21px;margin-bottom:8px;color:white}
    </style>
    <div class="guide-intro"><strong>What is UniCare?</strong>UniCare helps KDU undergraduates work through everyday challenges at university and find support on campus.</div>
    """,unsafe_allow_html=True)
    st.markdown("**What you can ask about**")
    st.write("Ask for help with studying, exam stress, managing your time, settling in or finding KDU services. You can describe several concerns in one message.")
    st.markdown("**Where my help ends**")
    st.write("I focus on student life at KDU. I can’t access your grades, make official decisions or diagnose health conditions.")
    with st.expander("💬  See example questions"):
        st.write("• My exam is tomorrow and I feel overwhelmed. Where do I start?")
        st.write("• I miss home and I’m falling behind. Who can I talk to at KDU?")
    with st.expander("🤍  When to get human support"):
        st.write("For personal support, [KDU lists counselling services](https://kdu.ac.lk/facilities-for-students/). This chat is not monitored for emergencies. For a medical emergency in Sri Lanka, call [1990](https://www.1990.lk/).")

with st.container(horizontal_alignment="center",gap="small"):
    st.image(logo,width=92)
    st.markdown('<div style="text-align:center"><div class="brand">UniCare AI</div><small>KDU · Student support</small></div>',unsafe_allow_html=True)
h=st.session_state.setdefault('history',[])
if h and st.button('New chat'):
    h.clear()
    st.session_state.pop("support_state",None)
    st.rerun()
st.caption('Unofficial student project · Avoid personal details. For a medical emergency in Sri Lanka, call [1990](https://www.1990.lk/).')
if not h:
    st.subheader('What’s on your mind?')
    st.caption("Try an example or write your own. You can edit it before sending.")
    def fill_example(text):
        st.session_state.message = text
    for example in (
        "My exam is tomorrow and I feel overwhelmed. Where do I start?",
        "I miss home and can’t focus on my assignments. What can I do?",
        "Is the KDU main library open on Saturdays?",
    ):
        st.button(example, on_click=fill_example, args=(example,))
for q,msg,refs,edges,duration in h:
    st.markdown('<div class="ask">'+escape(q)+'</div>',unsafe_allow_html=True)
    with st.chat_message('assistant',avatar=logo):
        st.write(msg)
        if refs:
            with st.expander('Sources and details'):
                for r,t,url,v in refs:
                    st.markdown(f'**{r}** · '+(f'[{"NHS" if "nhs.uk" in url else "KDU"}]({url})' if url else 'General guidance'))
                    st.write(t)
                    st.caption(f'Similarity {v:.2f}')
                st.caption(' · '.join(edges+[f'{duration:.1f} s']))
student=root/'student.local.txt'
if student.exists():
    credit=' · '.join(student.read_text(encoding='utf-8-sig').splitlines()[:2])
    st.markdown(f'<footer class="credit">{escape(credit)}</footer>',unsafe_allow_html=True)
q=st.chat_input('Write your message…',max_chars=2000,key="message")
if q and q.strip():
    start=monotonic()
    try:
        with st.spinner('Checking resources…'):
            result=answer(q,state=st.session_state.setdefault("support_state",Session()))
        h.append((q,*result,monotonic()-start))
        st.rerun()
    except requests.RequestException:
        st.error('I couldn’t reach the local model. Check Ollama and try again.')
