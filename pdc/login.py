"""German, self-contained login view. No external images, fonts or scripts."""

from html import escape

from . import __version__

MESSAGES = {
    "ready": "Einrichtung abgeschlossen. Melde dich jetzt mit deinem Benutzernamen und Passwort an. Auf den ersten Fotovergleich musst du nicht warten.",
    "changed": "Dein Zugang wurde geändert. Bitte mit den neuen Daten anmelden.",
    "wrong": "Benutzername oder Passwort ist falsch. Bitte erneut versuchen.",
    "stale": "Die Anmeldung ist abgelaufen. Bitte Cookies zulassen und erneut anmelden.",
    "limited": "Zu viele Fehlversuche. Bitte eine Minute warten und erneut anmelden.",
    "bad": "Die Eingabe konnte nicht gelesen werden. Bitte erneut anmelden.",
    "expired": "Deine Sitzung ist abgelaufen. Bitte melde dich erneut an.",
    "logout": "Du hast dich abgemeldet.",
}

STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light;--text:#183446;--muted:#516875;--accent:#10695f}
body{margin:0;color:var(--text);font:16px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif;
background:radial-gradient(ellipse at 82% 18%,#fcfcf7 0%,transparent 55%),#eaf1f2;
min-height:100vh;min-height:100svh;display:grid;place-items:center;padding:clamp(16px,5vw,56px)}
main{width:min(100%,945px);background:white;display:grid;grid-template-columns:46% 54%;
border-radius:24px;overflow:hidden;box-shadow:0 18px 70px -18px #20445335,0 1px 3px #264d6014}
aside{position:relative;isolation:isolate;display:flex;flex-direction:column;justify-content:space-between;
background:#113842;color:#fff;min-height:570px;padding:38px;overflow:hidden}
.scene{position:absolute;inset:0;width:100%;height:100%;z-index:-1}
.brand{font-size:19px;font-weight:650;line-height:1.28;display:flex;align-items:center;gap:14px}
.brand svg{width:46px;flex-shrink:0}
.version{font-size:13px;font-weight:530;letter-spacing:.03em;color:#e3f8f6}
section{align-self:center;padding:52px clamp(36px,5vw,68px)}
h1{font-size:clamp(30px,3vw,36px);line-height:1.15;letter-spacing:-.04em;margin:0 0 10px}
p{margin:0;color:var(--muted);font-size:15px}
form{margin-top:30px}
label{display:block;font-weight:600;font-size:14px;margin:17px 0 7px}
input,button{appearance:none;color:inherit;font:inherit;border:0;border-radius:10px}
input{display:block;height:49px;width:100%;background:#fbfcfc;border:1px solid #acbfc8;padding:0 14px}
input:focus{border-color:var(--accent);outline:3px solid #10695f25;background:white}
button{cursor:pointer;background:var(--accent);color:white;display:flex;justify-content:center;align-items:center;gap:12px;
font-weight:620;width:100%;height:50px;margin-top:24px}
button:hover{background:#0b554f}
button:focus-visible,summary:focus-visible{outline:3px solid #139388;outline-offset:3px}
.password{position:relative}
#password{padding-right:52px}
#toggle{position:absolute;right:4px;top:3px;margin:0;width:43px;height:43px;background:transparent;color:var(--muted)}
#toggle[hidden]{display:none}
#toggle:hover{background:#e2ebec}
#toggle:not([aria-pressed=true]) .slash{display:none}
.notice{font-size:14px;line-height:1.45;border-radius:9px;padding:10px 12px;margin-top:18px;background:#e6f4f1;color:#115e54}
.error{color:#8e331d;background:#fff2e9}
details{margin-top:18px;font-size:14px}
summary{cursor:pointer;color:var(--accent);font-weight:560}
details p{font-size:14px;margin-top:9px}
code{font-size:13px;overflow-wrap:anywhere}
.transport{display:flex;gap:7px;align-items:center;font-size:12px;margin-top:28px;padding-top:15px;border-top:1px solid #e0e9ed;color:#516875}
.transport svg{width:15px;flex-shrink:0}
@media(max-width:740px){
body{padding:14px}
main{width:min(100%,466px);grid-template-columns:1fr;border-radius:18px}
aside{min-height:134px;padding:21px 24px;flex-direction:row;align-items:flex-start}
.scene{height:365%;top:-120%}
aside:after{content:'';position:absolute;inset:0;background:linear-gradient(180deg,#0c3349ea,#0c334963 65%,transparent);z-index:-1}
section{padding:28px clamp(18px,6vw,36px) 25px}
.brand{font-size:16px;gap:9px}.brand svg{width:35px}
.version{font-size:11px;white-space:nowrap;line-height:1.3}
form{margin-top:22px}.transport{margin-top:20px}}
@media(max-width:355px){.version{display:none}}
"""

# Original vector illustration, drawn locally in the browser.
ART = """
<svg class="scene" viewBox="0 0 440 600" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
<defs>
<linearGradient id="sky" x2="0" y2="1">
<stop stop-color="#11364b"/><stop offset=".36" stop-color="#457e84"/>
<stop offset=".63" stop-color="#f8ca87"/><stop offset="1" stop-color="#f5b57a"/>
</linearGradient>
<linearGradient id="lake" x2="0" y2="1">
<stop stop-color="#92c8bd"/><stop offset="1" stop-color="#21616c"/>
</linearGradient>
<path id="pine" d="M0 0L-4 10L-2 9L-8 20L-5 19L-11 30L-7 29L-14 40L-2 39V46H2V39L14 40L7 29L11 30L5 19L8 20L2 9L4 10Z"/>
</defs>
<path fill="url(#sky)" d="M0 0h440v600H0z"/>
<g fill="#eafff5" opacity=".8"><circle cx="314" cy="170" r="1.2"/><circle cx="68" cy="167" r="1.1"/>
<circle cx="165" cy="125" r="1.35"/><circle cx="397" cy="86" r="1"/><circle cx="229" cy="185" r=".9"/></g>
<circle fill="#ffdfaa" cx="287" cy="257" r="49"/>
<g fill="#ffebca" opacity=".46"><path d="M166 251l105 -3 -12 3zM303 262l114 2h-98zM147 265h129l-33 3z"/></g>
<path d="M0 316l32-32 48 32 44-38 38 26 45-28 25 7 26 18 80-51 26 8 54-57 22 17v255H0z" fill="#6e9492"/>
<path d="M249 334l90-84 -23 34 15-6 -23 27 54-19 56-85 -15 43 23-19 14 15v153z" fill="#496d77"/>
<path d="M0 283l25 9 44-42 17 7 44-61 78 92 20 1 36 42 21 5 54 48L0 404z" fill="#2a5765"/>
<path d="M130 196l78 92 20 1 36 42 -35-11 -64-35 -13-30 -18 13 -15-21z" fill="#517a80"/>
<path d="M89 253l41-57 51 60 -27-13 -6 15 -18-30 -17 22 2-17z" fill="#ffebd4"/>
<path d="M0 299l64 33 51-11 45 12 38 22 57 16 31 5 51-27 53-46 50-16v146H0z" fill="#204b55"/>
<path d="M0 368h440v232H0z" fill="url(#lake)"/>
<path d="M0 373l160 3 48 8 -67 3 62 3 52 13 -162-1zM440 372l-136 6 -37 6 46 3 -41 5 97-2z" fill="#518a8a"/>
<path d="M177 379h117l-46 3zM192 396h144l-24 2zM192 405h82l-12 2zM87 422h180l-29 3zM242 430h87l-41 2z" fill="#f6ddb0" opacity=".76"/>
<path d="M0 351Q66 360 128 394L0 385zM440 320l-37 33 -51 24 -56 7 144-4z" fill="#163f4b"/>
<g fill="#153d48">
<use href="#pine" transform="translate(24 302) scale(1.7)"/><use href="#pine" transform="translate(61 336)"/>
<use href="#pine" transform="translate(80 350) scale(.8)"/><use href="#pine" transform="translate(391 312) scale(1.4)"/>
<use href="#pine" transform="translate(425 287) scale(2)"/><use href="#pine" transform="translate(366 344) scale(.8)"/>
<path d="M0 418l79 14 60 17 66 8 67 18 73-25 95-65v215H0z"/>
</g>
<g fill="#0e303e">
<use href="#pine" transform="translate(41 374) scale(3.2)"/><use href="#pine" transform="translate(83 425) scale(2.2)"/>
<use href="#pine" transform="translate(129 438) scale(1.6)"/><use href="#pine" transform="translate(386 364) scale(3)"/>
<use href="#pine" transform="translate(342 420) scale(1.9)"/><use href="#pine" transform="translate(435 351) scale(3)"/>
<path d="M0 433l84 53 89 19 75-12 83-16 109-53v176H0z"/>
</g></svg>
<div class="brand">
<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round" aria-hidden="true">
<rect x="4" y="12" width="32" height="31" rx="6"/><path d="M13 8Q14 5 19 5H37Q44 5 44 12V30Q44 35 40 36" opacity=".68"/>
<circle cx="14" cy="21" r="2" fill="currentColor"/><path d="M5 38l9-9 5 5 8-10 9 10"/></svg>
<span>Photo Deduplication<br>Center</span></div>
"""

TOGGLE = """
const button=document.getElementById('toggle'), field=document.getElementById('password');
button.hidden=false;
button.addEventListener('click',()=>{
  const show=field.type==='password';
  field.type=show?'text':'password';
  button.setAttribute('aria-pressed',String(show));
  button.setAttribute('aria-label',show?'Passwort ausblenden':'Passwort anzeigen');
});
"""


def page(csrf, nonce, secure, message=""):
    notice = ""
    if message in MESSAGES:
        kind = "notice" if message in ("logout", "expired", "ready") else "notice error"
        notice = f'<p class="{kind}" role="alert">{escape(MESSAGES[message])}</p>'
    transport = (
        "HTTPS · Verschlüsselte Verbindung" if secure else "HTTP · Verbindung unverschlüsselt"
    )
    lock = "M6 10V7a4 4 0 0 1 8 0v3" if secure else "M6 10V7a4 4 0 0 1 8 0"
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Anmelden · Photo Deduplication Center</title><style>{STYLE}</style></head>
<body><main><aside>{ART}<span class="version">PDC {__version__}</span></aside>
<section aria-labelledby="heading"><h1 id="heading">Anmelden</h1>
<p>Verwende deine PDC-Zugangsdaten.</p>{notice}
<form action="/login" method="post" accept-charset="UTF-8">
<input type="hidden" name="csrf" value="{escape(csrf, quote=True)}">
<label for="username">Benutzername</label>
<input id="username" name="username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" required>
<label for="password">Passwort</label>
<div class="password"><input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="button" id="toggle" aria-label="Passwort anzeigen" aria-pressed="false" hidden>
<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
<path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3.3"/><path class="slash" d="M3 3L21 21"/></svg></button></div>
<button type="submit">Anmelden<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 12h16m-7-7 7 7-7 7"/></svg></button></form>
<details><summary>Wo finde ich meine Zugangsdaten?</summary>
<p>Verwende dein PDC-Konto. Den Benutzernamen und das Passwort legst du bei der Einrichtung fest. Der Vorschlag für den Benutzernamen ist admin. Hinweise zur Sicherung stehen in docs/README.md.</p></details>
<p class="transport"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="3" y="9" width="14" height="10" rx="2"/><path d="{lock}"/></svg>{transport}</p>
</section></main><script nonce="{nonce}">{TOGGLE}</script></body></html>"""
