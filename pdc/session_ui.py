"""Small progressive enhancement. Server-side expiry works without JavaScript."""

CSS = """
header{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
#signout{margin:0}
#signout button{border:1px solid #ffffff72;color:#fff;background:#ffffff0b;
border-radius:8px;display:inline-flex;align-items:center;gap:9px;padding:9px 14px}
#signout button:hover,#signout button:focus-visible{background:#ffffff20}
@media(max-width:600px){header h1{font-size:20px}header span{font-size:13px}}
"""

# No background keepalive. A timer checks expiry without touching the session.
# Input in a long-lived view can renew the idle timer, at most once per 15 s.
SCRIPT = """
(()=>{
  const form=document.getElementById('signout');
  let timer,lastInput=0,generation=0;
  const lock=()=>{
    document.body.hidden=true;
    location.replace('/login?status=expired');
  };
  const schedule=seconds=>{
    clearTimeout(timer);
    timer=setTimeout(()=>check(false),Math.max(1,seconds)*1000);
  };
  async function check(touch) {
    const current=++generation;
    try {
      const options={cache:'no-store',credentials:'same-origin',redirect:'error'};
      if(touch){
        options.method='POST';
        options.body=new URLSearchParams(new FormData(form));
      }
      const res=await fetch('/session',options);
      const seconds=Number(await res.text());
      if(current!==generation)return;
      if(!res.ok || !Number.isFinite(seconds) || seconds<=0)return lock();
      document.body.hidden=false;
      schedule(seconds);
    } catch {
      if(current===generation)lock();
    }
  }
  function input(event){
    if(!event.isTrusted||document.hidden||Date.now()-lastInput<15000)return;
    lastInput=Date.now();
    check(true);
  }
  for(const name of ['keydown','wheel','touchmove'])addEventListener(name,input,{passive:true});
  addEventListener('pagehide',()=>{document.body.hidden=true;});
  addEventListener('pageshow',e=>{if(e.persisted)check(false);});
  document.addEventListener('visibilitychange',()=>{
    if(!document.hidden)check(false);
  });
  schedule(Number(form.dataset.remaining));
})();
"""


def logout_form(token, remaining):
    return f"""<form id="signout" method="post" action="/logout" data-remaining="{remaining}">
<input type="hidden" name="csrf" value="{token}">
<button type="submit"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<path d="M10 3H4v18h6M9 12h12m-5-5 5 5-5 5"/></svg>Abmelden</button></form>"""
