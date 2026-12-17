"""Local chat page to try the booking agent by typing. In-memory database, synthetic restaurants, nothing is saved.
Usage: python scripts/chat_demo.py [--extractor rules|hybrid_nodatefill] [--port 7870]   then open http://localhost:7870"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.responses import HTMLResponse
import uvicorn
from backend.api.app import create_app

PAGE = """<!doctype html><meta charset=utf-8><title>VAIU agent test</title>
<style>body{font:16px system-ui;max-width:640px;margin:2rem auto;padding:0 1rem}#log{border:1px solid #ccc;border-radius:8px;padding:1rem;height:55vh;overflow:auto}
.u{text-align:right;color:#0a58ca;margin:.4rem 0}.a{margin:.4rem 0}.m{color:#888;font-size:13px}form{display:flex;gap:.5rem;margin-top:1rem}input{flex:1;padding:.6rem;font-size:16px}</style>
<h2>VAIU booking agent (test)</h2><p class=m>Synthetic restaurants, in-memory, nothing real is booked. Try English, Hindi or Hinglish. EXTRACTOR</p>
<div id=log></div><form id=f><input id=t placeholder="e.g. table for 4 in Pune kal 8 baje" autofocus><button>Send</button><button type=button id=mic>🎤 Speak</button>
<select id=lang><option value=en-IN>English</option><option value=hi-IN>हिंदी / Hinglish</option></select></form>
<label class=m><input type=checkbox id=say style="flex:none"> read replies aloud</label>
<script>const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
if(!SR){mic.disabled=true;mic.title='Use Chrome or Safari for speech'}
mic.onclick=()=>{const r=new SR();r.lang=lang.value;r.interimResults=false;mic.textContent='🎤 listening...';
r.onresult=e=>{t.value=e.results[0][0].transcript;f.requestSubmit()};r.onerror=e=>{add('m','mic: '+e.error+(e.error=='not-allowed'?' (allow the microphone for this page)':''))};
r.onend=()=>{mic.textContent='🎤 Speak'};r.start()};
function speak(x){if(say.checked){const u=new SpeechSynthesisUtterance(x);u.lang=lang.value;speechSynthesis.speak(u)}}
const sid='s'+Math.random().toString(36).slice(2),log=document.getElementById('log');
function add(c,x){const d=document.createElement('div');d.className=c;d.textContent=x;log.appendChild(d);log.scrollTop=log.scrollHeight}
f.onsubmit=async e=>{e.preventDefault();const x=t.value.trim();if(!x)return;t.value='';add('u',x);
const r=await fetch('/api/agent/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sid,text:x})});
const j=await r.json();add('a',j.reply||JSON.stringify(j));speak(j.reply||'');if(j.booking)add('m','booking id: '+j.booking.booking_id)}</script>"""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--extractor", default="rules"); ap.add_argument("--port", type=int, default=7870)
    a = ap.parse_args()
    ex = None
    if a.extractor == "hybrid_nodatefill":
        from backend.llm.lora_extractor import HybridExtractor
        from datetime import date
        ex = HybridExtractor(date.today, fill_date=False)
    elif a.extractor != "rules":
        sys.exit("extractor must be rules or hybrid_nodatefill")
    app = create_app(extractor=ex) if ex else create_app(extractor=None)
    if not ex:
        from backend.agent.nlu import RuleExtractor
        from datetime import date
        app = create_app(extractor=RuleExtractor(date.today))  # never use a Groq key from the environment here
    page = PAGE.replace("EXTRACTOR", f"(extractor: {a.extractor})")
    app.add_api_route("/", lambda: HTMLResponse(page), methods=["GET"])
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
