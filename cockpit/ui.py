"""Visual identity of the LabelTwin Cockpit: colour tokens, global CSS and small HTML components.

Design system "Midnight & Gold", derived from the Teliport brand:
- midnight navy #0A1B36 carries the chrome (sidebar, page hero, highlight tiles, table heads);
- Teliport cyan #009CD8 is the primary accent (focus, links, structure, the first chart series);
- Teliport gold #F4A90C is the signature highlight, used sparingly (hero rule, active page, key tile);
- status colours (pass #0F9D6B, warning #E8820C, fail #DC3545) are reserved for verdicts and always
  carry a text label; neutrals are a cool slate scale on a #F3F6FA canvas.
Type is Inter (variable, SIL OFL, bundled in static/fonts) with Segoe UI as fallback; numbers use
tabular figures. Chart series use a categorical order that passes the dataviz palette validator on
white (lightness band, chroma floor, colour-vision-deficiency separation, normal-vision floor, 3:1
contrast). All helpers return or render plain HTML; no state is kept here.
"""
from __future__ import annotations

import html as _html

import streamlit as st

# ----------------------------------------------------------------------------- tokens
MIDNIGHT, MIDNIGHT_2 = "#0A1B36", "#12305A"
CYAN, CYAN_TEXT = "#009CD8", "#0A6E9F"
GOLD, GOLD_LIGHT, GOLD_TEXT = "#F4A90C", "#FFC23D", "#915C00"
GREEN, RED, AMBER = "#0F9D6B", "#DC3545", "#E8820C"
INK, INK_2, MUTED, FAINT = "#0E1A2E", "#2B3B55", "#5A6A82", "#8593A8"
LINE, LINE_2, BG, SURFACE_2 = "#E2E8F0", "#CDD6E2", "#F3F6FA", "#F8FAFC"
GRID, AXIS = "#EDF1F6", "#CDD6E2"
SERIES = ("#0A86C2", "#C08600", "#139E86", "#8360DB")       # validated categorical order (white surface)
FONT = '"InterLT", Inter, "Segoe UI Variable Text", "Segoe UI", Arial, sans-serif'
# backwards-compatible names used by the pages
NAVY, BLUE, ORANGE = MIDNIGHT, CYAN, GOLD
# pill / note tones: (text colour, background, dot colour, ring colour)
TONES = {"pass": ("#05704B", "#E7F6EF", GREEN, "rgba(15,157,107,.24)"),
         "fail": ("#A3172B", "#FDECEE", RED, "rgba(220,53,69,.24)"),
         "warn": ("#8F4B00", "#FFF2E0", AMBER, "rgba(232,130,12,.28)"),
         "info": ("#0A6E9F", "#E8F6FD", CYAN, "rgba(0,156,216,.24)"),
         "navy": (MIDNIGHT, "#E9EEF6", MIDNIGHT, "rgba(10,27,54,.16)"),
         "orange": ("#7A4D00", "#FFF4D6", GOLD, "rgba(244,169,12,.40)"),
         "gold": ("#7A4D00", "#FFF4D6", GOLD, "rgba(244,169,12,.40)"),
         "neutral": ("#475569", "#F1F4F8", "#94A3B8", "rgba(100,116,139,.20)")}

CSS = """
<style>
@font-face{font-family:"InterLT";src:url("/app/static/fonts/InterVariable.woff2") format("woff2");
font-weight:100 900;font-style:normal;font-display:swap;}
@font-face{font-family:"InterLT";src:url("/app/static/fonts/InterVariable-Italic.woff2") format("woff2");
font-weight:100 900;font-style:italic;font-display:swap;}
:root{--midnight:#0A1B36;--midnight-2:#12305A;--cyan:#009CD8;--cyan-text:#0A6E9F;--gold:#F4A90C;--gold-light:#FFC23D;
--gold-text:#915C00;--green:#0F9D6B;--red:#DC3545;--amber:#E8820C;--ink:#0E1A2E;--ink-2:#2B3B55;--muted:#5A6A82;
--faint:#8593A8;--line:#E2E8F0;--line-2:#CDD6E2;--bg:#F3F6FA;--surface-2:#F8FAFC;
--font:"InterLT",Inter,"Segoe UI Variable Text","Segoe UI",Arial,sans-serif;
--shadow-xs:0 1px 2px rgba(14,26,46,.05);
--shadow-sm:0 1px 2px rgba(14,26,46,.05),0 4px 14px -6px rgba(14,26,46,.10);
--shadow-md:0 2px 4px rgba(14,26,46,.06),0 16px 32px -18px rgba(14,26,46,.30);
/* legacy names */ --navy:#0A1B36;--blue:#009CD8;--orange:#F4A90C;}
html,body,.stApp{font-family:var(--font);color:var(--ink);-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility;}
.stApp p,.stApp li,.stApp label,.stApp input,.stApp textarea,.stApp button,.stApp td,.stApp th,.stApp h1,
.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp span,.stApp div[data-testid="stMarkdownContainer"],
.stApp div[data-baseweb="select"] div,.stApp div[data-baseweb="tab"] p{font-family:var(--font);}
[data-testid="stIconMaterial"],.stApp span[data-testid="stIconMaterial"]{font-family:"Material Symbols Rounded"!important;}
.stApp code,.stApp pre,.lt-mono,.lt-kv code{font-family:"Cascadia Mono",Consolas,monospace!important;}
::selection{background:rgba(0,156,216,.20);}
.stApp{background:var(--bg);}
.stApp a{color:var(--cyan-text);}
header[data-testid="stHeader"]{background:transparent;height:0;}
[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stStatusWidget"]{display:none!important;}
.block-container,[data-testid="stAppViewBlockContainer"]{padding:1.1rem 2.1rem 3rem 2.1rem!important;max-width:100%!important;}
div[data-testid="stMarkdownContainer"]:has(> style){display:none;}
::-webkit-scrollbar{width:11px;height:11px;}
::-webkit-scrollbar-thumb{background:#C6D0DD;border-radius:999px;border:3px solid transparent;background-clip:content-box;}
::-webkit-scrollbar-thumb:hover{background:#A9B6C7;border:3px solid transparent;background-clip:content-box;}
::-webkit-scrollbar-track{background:transparent;}
/* ---------- sidebar ---------- */
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#0C2141 0%,#081834 42%,#06122A 100%);
width:288px!important;min-width:288px!important;border-right:1px solid rgba(255,255,255,.05);}
section[data-testid="stSidebar"] > div{background:transparent;}
section[data-testid="stSidebar"] ::-webkit-scrollbar-thumb{background:rgba(255,255,255,.16);border:3px solid transparent;background-clip:content-box;}
[data-testid="stSidebarHeader"]{padding:1.05rem 1.25rem .35rem 1.25rem!important;}
[data-testid="stSidebarNav"]{padding-top:.25rem;}
[data-testid="stSidebarNavItems"]{max-height:none!important;padding-top:.1rem;}
[data-testid="stSidebarNavViewButton"]{display:none!important;}
[data-testid="stSidebarNavLink"]{border-radius:10px;margin:.05rem .75rem;padding:.16rem .7rem;transition:background .15s ease;}
[data-testid="stSidebarNavSeparator"]{margin:.3rem 0!important;border-color:rgba(255,255,255,.08);}
[data-testid="stSidebarNavLink"] span{color:#C3D0E2!important;font-family:var(--font);font-size:.92rem;font-weight:500;}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"]{color:#5E9BCB!important;}
[data-testid="stSidebarNavLink"]{background:transparent!important;}
[data-testid="stSidebarNavLink"]:hover{background:rgba(255,255,255,.06)!important;}
img[data-testid="stLogo"]{height:2.05rem;max-width:15rem;}
[data-testid="stSidebarNav"] header,[data-testid="stSidebarNav"] li > div > span{color:#6F86A6!important;font-size:.68rem!important;
letter-spacing:.15em;text-transform:uppercase;font-weight:650!important;}
[data-testid="stSidebarUserContent"]{padding-top:.2rem;padding-bottom:.8rem;}
[data-testid="stSidebarUserContent"] p,[data-testid="stSidebarUserContent"] label,
[data-testid="stSidebarUserContent"] span,[data-testid="stSidebarUserContent"] small{color:#B8C6D9;}
[data-testid="stSidebarUserContent"] label p{font-size:.78rem;color:#8FA3BD;font-weight:600;letter-spacing:.01em;}
[data-testid="stSidebarUserContent"] div[data-baseweb="select"] > div{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);border-radius:10px;}
[data-testid="stSidebarUserContent"] div[data-baseweb="select"] span,[data-testid="stSidebarUserContent"] div[data-baseweb="select"] div{color:#EAF1FA;}
[data-testid="stSidebarUserContent"] div[data-baseweb="select"] svg{fill:#9FB2CB;color:#9FB2CB;}
[data-testid="stSidebarUserContent"] button{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.16);border-radius:10px;box-shadow:none;}
[data-testid="stSidebarUserContent"] button p{color:#EAF1FA;font-weight:600;}
[data-testid="stSidebarUserContent"] button:hover{border-color:rgba(255,194,61,.65);background:rgba(255,194,61,.06);}
[data-testid="stSidebarUserContent"] [data-testid="stTooltipIcon"] svg{stroke:#8FA3BD;}
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"],[data-testid="collapsedControl"] [data-testid="stIconMaterial"]{color:#C3D0E2!important;}
.lt-side{font-size:.8rem;line-height:1.45;color:#B8C6D9;margin:0 0 .55rem 0;}
.lt-side.panel{background:linear-gradient(180deg,rgba(255,255,255,.055),rgba(255,255,255,.025));border:1px solid rgba(255,255,255,.09);
border-radius:12px;padding:.6rem .8rem .45rem .8rem;}
.lt-side h4{display:flex;align-items:center;gap:.45rem;font-size:.66rem;letter-spacing:.15em;text-transform:uppercase;color:#8FA3BD;
margin:.05rem 0 .4rem 0;font-weight:650;padding:0;}
.lt-side h4::before{content:"";width:.42rem;height:.42rem;border-radius:50%;background:#3DD68C;box-shadow:0 0 0 3px rgba(61,214,140,.18);}
.lt-side .row{display:flex;justify-content:space-between;align-items:center;gap:.5rem;padding:.2rem 0;border-bottom:1px solid rgba(255,255,255,.06);}
.lt-side .row:last-child{border-bottom:none;}
.lt-side .row b{color:#FFFFFF;font-weight:600;}
.lt-side .ok{color:#5BE0A3;font-weight:650;}.lt-side .bad{color:#FF8C98;font-weight:650;}
.lt-side .warn{color:#FFC23D;font-weight:650;}
.lt-side.motto{color:#7D92AE;font-size:.76rem;margin-top:.7rem;}
.lt-side.motto b{color:#C3D0E2;font-weight:600;}
/* ---------- page hero ---------- */
.lt-banner{position:relative;isolation:isolate;overflow:hidden;display:flex;align-items:center;justify-content:space-between;
gap:1.4rem;border-radius:16px;padding:1.05rem 1.45rem 1.15rem 1.45rem;margin:0 0 .3rem 0;border:1px solid rgba(255,255,255,.06);
background:radial-gradient(60% 150% at 100% 0%,rgba(0,156,216,.32) 0%,rgba(0,156,216,0) 62%),
radial-gradient(45% 140% at 0% 100%,rgba(244,169,12,.11) 0%,rgba(244,169,12,0) 64%),
linear-gradient(115deg,#0A1B36 0%,#0F2850 52%,#0A1B36 100%);
box-shadow:0 20px 40px -24px rgba(10,27,54,.65),0 2px 6px -2px rgba(10,27,54,.25);}
.lt-banner::before{content:"";position:absolute;inset:0;z-index:-1;pointer-events:none;
background-image:linear-gradient(rgba(255,255,255,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.05) 1px,transparent 1px);
background-size:28px 28px;-webkit-mask-image:linear-gradient(90deg,transparent 18%,#000 78%);mask-image:linear-gradient(90deg,transparent 18%,#000 78%);}
.lt-banner::after{content:"";position:absolute;left:0;right:0;bottom:0;height:3px;
background:linear-gradient(90deg,#F4A90C 0%,#FFC23D 24%,rgba(0,156,216,.9) 62%,rgba(0,156,216,0) 100%);}
.lt-banner .t{display:flex;flex-direction:column;min-width:0;}
.lt-banner .k{display:inline-flex;align-items:center;gap:.5rem;font-size:.7rem;letter-spacing:.17em;text-transform:uppercase;
color:#FFC23D;font-weight:650;}
.lt-banner .k::before{content:"";width:.5rem;height:.5rem;border-radius:2px;transform:rotate(45deg);
background:linear-gradient(135deg,#FFD36B,#F4A90C);box-shadow:0 0 10px rgba(255,194,61,.55);}
.lt-banner h1{color:#FFFFFF;font-size:1.72rem;font-weight:700;letter-spacing:-.022em;margin:.22rem 0 .2rem 0;padding:0;line-height:1.15;}
.lt-banner p{color:#B8C6D9;font-size:.93rem;margin:0;line-height:1.45;}
.lt-synth{flex:none;text-align:right;}
.lt-synth .p{display:inline-flex;align-items:center;gap:.45rem;color:#FFC23D;background:rgba(255,194,61,.08);
border:1px solid rgba(255,194,61,.5);font-weight:700;font-size:.68rem;letter-spacing:.15em;padding:.32rem .78rem;border-radius:999px;}
.lt-synth .p::before{content:"";width:.42rem;height:.42rem;border-radius:50%;background:#FFC23D;box-shadow:0 0 0 3px rgba(255,194,61,.2);}
.lt-synth .s{display:block;color:#8FA3BD;font-size:.72rem;margin-top:.42rem;}
/* ---------- sections, cards, tiles ---------- */
.lt-sec{display:flex;flex-wrap:wrap;align-items:baseline;column-gap:.75rem;row-gap:.05rem;margin:.85rem 0 .3rem 0;}
.lt-sec h3{display:flex;align-items:center;gap:.55rem;font-size:1.02rem;font-weight:680;color:var(--ink);margin:0;padding:0;
line-height:1.3;letter-spacing:-.012em;border:none;white-space:nowrap;}
.lt-sec h3::before{content:"";flex:none;width:4px;height:1.05rem;border-radius:4px;background:linear-gradient(180deg,#22B8F0 0%,#0A1B36 100%);}
.lt-sec span{font-size:.84rem;color:var(--muted);}
.lt-tiles{display:grid;gap:.75rem;margin:.55rem 0 .45rem 0;}
.lt-tile{position:relative;overflow:hidden;background:#FFFFFF;border:1px solid var(--line);border-radius:14px;
padding:.8rem 1rem .75rem 1rem;box-shadow:var(--shadow-sm);}
.lt-tile .l{font-size:.78rem;color:var(--muted);font-weight:600;letter-spacing:.005em;}
.lt-tile .v{font-size:1.85rem;font-weight:720;color:var(--ink);line-height:1.15;margin:.28rem 0 .16rem 0;letter-spacing:-.028em;
white-space:normal;overflow-wrap:anywhere;font-variant-numeric:tabular-nums;}
.lt-tile .v small{font-size:.92rem;font-weight:600;color:var(--muted);letter-spacing:0;}
.lt-tile .s{font-size:.78rem;color:var(--muted);line-height:1.42;}
.lt-tile.accent{border-color:transparent;box-shadow:0 18px 34px -22px rgba(10,27,54,.85),0 2px 6px -3px rgba(10,27,54,.35);
background:radial-gradient(120% 150% at 100% 0%,rgba(0,156,216,.38) 0%,rgba(0,156,216,0) 56%),linear-gradient(140deg,#0A1B36 0%,#133563 100%);}
.lt-tile.accent::after{content:"";position:absolute;left:1rem;right:1rem;top:0;height:3px;border-radius:0 0 3px 3px;
background:linear-gradient(90deg,#F4A90C,#FFC23D);}
.lt-tile.accent .l{color:#FFC23D;}
.lt-tile.accent .v{color:#FFFFFF;}
.lt-tile.accent .v small{color:#AFC0D6;}
.lt-tile.accent .s{color:#B8C6D9;}
.lt-card{background:#FFFFFF;border:1px solid var(--line);border-radius:14px;padding:.85rem 1.05rem;margin:.25rem 0 .6rem 0;
line-height:1.45;box-shadow:var(--shadow-sm);}
.lt-card h4{font-size:.92rem;color:var(--ink);margin:0 0 .5rem 0;font-weight:680;letter-spacing:-.006em;padding:0;}
.lt-card p{font-size:.9rem;margin:.15rem 0;color:var(--ink-2);}
.lt-card .muted,.lt-muted{color:var(--muted);font-size:.84rem;}
.lt-quote{background:var(--surface-2);border:1px solid var(--line);border-left:3px solid var(--cyan);padding:.6rem .85rem;
font-size:.88rem;line-height:1.55;color:var(--ink-2);border-radius:0 10px 10px 0;white-space:pre-wrap;}
.lt-note{border-radius:10px;padding:.6rem .85rem;font-size:.87rem;margin:.3rem 0 .5rem 0;line-height:1.5;}
.lt-pill{display:inline-flex;align-items:center;gap:.38rem;border-radius:999px;padding:.12rem .62rem;font-size:.75rem;
font-weight:650;white-space:nowrap;vertical-align:middle;letter-spacing:.01em;}
.lt-pill i{display:inline-block;width:.45rem;height:.45rem;border-radius:50%;}
.lt-kv{width:100%;border-collapse:collapse;font-size:.86rem;}
.lt-kv td{padding:.34rem .45rem;border-bottom:1px solid #EEF2F7;vertical-align:top;color:var(--ink-2);}
.lt-kv tr:last-child td{border-bottom:none;}
.lt-kv td:first-child{color:var(--muted);width:34%;white-space:nowrap;}
.lt-kv td:last-child{overflow-wrap:anywhere;word-break:break-word;}
.lt-kv code,.lt-mono{font-size:.8rem;color:#33475E;}
/* stepper */
.lt-steps{display:flex;gap:.45rem;margin:.4rem 0 .55rem 0;flex-wrap:wrap;}
.lt-step{flex:1;min-width:150px;background:#FFFFFF;border:1px solid var(--line);border-radius:10px;padding:.45rem .65rem;
font-size:.8rem;color:var(--muted);display:flex;align-items:center;gap:.5rem;box-shadow:var(--shadow-xs);}
.lt-step b{display:inline-flex;align-items:center;justify-content:center;width:1.45rem;height:1.45rem;border-radius:50%;
background:#EEF2F7;color:#475569;font-size:.76rem;flex:none;font-weight:700;}
.lt-step.done{border-color:#BFE6D3;background:#F3FBF7;color:#05704B;}
.lt-step.done b{background:var(--green);color:#fff;}
.lt-step.now{border-color:rgba(0,156,216,.55);background:#F0F9FE;color:#0A6E9F;font-weight:650;box-shadow:0 0 0 3px rgba(0,156,216,.12);}
.lt-step.now b{background:linear-gradient(135deg,#22B8F0,#0A6E9F);color:#fff;}
/* meter list + segmented bar */
.lt-meter{display:grid;grid-template-columns:64px 1fr 74px;align-items:center;gap:.6rem;margin:.36rem 0;font-size:.86rem;color:var(--ink-2);}
.lt-meter .track{height:10px;background:#EDF1F6;border-radius:999px;overflow:hidden;}
.lt-meter .fill{height:10px;border-radius:999px;}
.lt-meter .fig{text-align:right;font-weight:650;color:var(--ink);font-variant-numeric:tabular-nums;}
.lt-seg{display:flex;height:28px;border-radius:6px;overflow:hidden;gap:2px;margin:.3rem 0 .4rem 0;}
.lt-seg div{display:flex;align-items:center;padding-left:.45rem;color:#fff;font-size:.76rem;font-weight:650;border-radius:5px;white-space:nowrap;overflow:hidden;}
.lt-legend{display:flex;flex-wrap:wrap;gap:.25rem 1rem;font-size:.8rem;color:var(--muted);}
.lt-legend span{display:inline-flex;align-items:center;gap:.35rem;}
.lt-legend i{display:inline-block;width:.7rem;height:.7rem;border-radius:3px;}
/* portfolio matrix */
.lt-matrixwrap{overflow-x:auto;border-radius:14px;box-shadow:var(--shadow-sm);}
.lt-matrix{width:100%;border-collapse:separate;border-spacing:0;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;font-size:.84rem;}
.lt-matrix th{background:var(--surface-2);color:var(--ink-2);font-weight:650;padding:.42rem .4rem;text-align:center;border-bottom:1px solid var(--line);}
.lt-matrix th.mk{background:linear-gradient(180deg,#12305A 0%,#0A1B36 100%);color:#fff;font-size:.84rem;letter-spacing:.03em;border-bottom:2px solid #F4A90C;}
.lt-matrix td{padding:.34rem .35rem;text-align:center;border-bottom:1px solid #EEF2F7;}
.lt-matrix tr:last-child td{border-bottom:none;}
.lt-matrix td.sku{text-align:left;padding-left:.75rem;white-space:nowrap;color:var(--muted);}
.lt-matrix td.sku b{color:var(--ink);}
.lt-matrix .sep{border-left:1px solid var(--line-2);}
.lt-cell{display:inline-flex;align-items:center;gap:.3rem;}
.lt-cell .ver{font-family:"Cascadia Mono",Consolas,monospace;font-size:.76rem;color:#33475E;background:#EEF2F7;border-radius:5px;padding:0 .32rem;}
/* list rows (agents, changes, events) */
.lt-row{display:flex;justify-content:space-between;align-items:flex-start;gap:.8rem;padding:.46rem 0;border-bottom:1px solid #EEF2F7;line-height:1.38;}
.lt-row:last-child{border-bottom:none;}
.lt-row .a{min-width:0;}
.lt-row .t{font-weight:650;color:var(--ink);font-size:.87rem;}
.lt-row .d{font-size:.78rem;color:var(--muted);}
.lt-row .x{font-size:.8rem;color:var(--ink-2);}
.lt-row .b{flex:none;text-align:right;font-size:.82rem;color:var(--ink);font-weight:650;font-variant-numeric:tabular-nums;}
.lt-row .b .d{font-weight:400;}
/* findings */
.lt-find{background:#fff;border:1px solid var(--line);border-left:3px solid var(--red);border-radius:10px;padding:.42rem .7rem;
margin:.3rem 0;line-height:1.32;box-shadow:var(--shadow-xs);}
.lt-find.major{border-left-color:var(--amber);}
.lt-find.policy{border-left-color:#94A3B8;}
.lt-find .h{display:flex;align-items:center;gap:.45rem;flex-wrap:wrap;font-size:.82rem;}
.lt-find .n{display:inline-flex;align-items:center;justify-content:center;width:1.35rem;height:1.35rem;border-radius:50%;
background:var(--red);color:#fff;font-weight:700;font-size:.72rem;box-shadow:0 0 0 2px #fff,0 0 0 3px rgba(220,53,69,.25);}
.lt-find .ref{font-weight:680;color:var(--ink);}
.lt-find .m{font-size:.84rem;color:var(--ink-2);margin-top:.22rem;line-height:1.42;}
.lt-find .sev{font-size:.7rem;font-weight:750;text-transform:uppercase;letter-spacing:.05em;color:#A3172B;}
.lt-find .sev.major,.lt-find .sev.minor{color:#8F4B00;}
.lt-find .bas{font-size:.76rem;color:var(--muted);}
/* buttons */
.stButton > button,.stDownloadButton > button{border-radius:10px;font-weight:600;transition:background .15s ease,border-color .15s ease,color .15s ease;}
.stButton > button[kind="secondary"],.stDownloadButton > button{background:#FFFFFF;border:1px solid var(--line-2);color:var(--ink);box-shadow:var(--shadow-xs);}
.stButton > button[kind="secondary"]:hover,.stDownloadButton > button:hover{border-color:var(--cyan);color:var(--cyan-text);background:#FAFDFF;}
.stButton > button[kind="primary"]{background:linear-gradient(180deg,#173E70 0%,#0A1B36 100%);border:1px solid #0A1B36;color:#fff;
box-shadow:0 1px 2px rgba(10,27,54,.25),0 8px 16px -10px rgba(10,27,54,.7),inset 0 1px 0 rgba(255,255,255,.10);}
.stButton > button[kind="primary"]:hover{background:linear-gradient(180deg,#1E4D88 0%,#0F2549 100%);border-color:#0F2549;color:#fff;}
.stButton > button[kind="primary"] p{color:#fff;}
.stButton > button:focus:not(:active){box-shadow:0 0 0 3px rgba(0,156,216,.25);}
/* widgets */
.stApp div[data-baseweb="select"] > div{border-radius:10px;}
[data-testid="stAppViewBlockContainer"] div[data-baseweb="select"] > div,[data-testid="stAppViewBlockContainer"] .stTextInput div[data-baseweb="input"],
[data-testid="stAppViewBlockContainer"] .stTextArea div[data-baseweb="textarea"],[data-testid="stAppViewBlockContainer"] .stNumberInput div[data-baseweb="input"]{
background:#FFFFFF;border:1px solid var(--line-2);border-radius:10px;box-shadow:var(--shadow-xs);}
[data-testid="stAppViewBlockContainer"] .stTextInput input,[data-testid="stAppViewBlockContainer"] .stTextArea textarea,
[data-testid="stAppViewBlockContainer"] .stNumberInput input{background:#FFFFFF;}
[data-testid="stExpander"] details{background:#fff;border-radius:12px;border:1px solid var(--line);box-shadow:var(--shadow-xs);}
[data-testid="stExpander"] summary p{font-weight:600;color:var(--ink);}
[data-testid="stDataFrame"]{background:#fff;border-radius:12px;}
div[data-testid="stImage"] img{border-radius:10px;}
.stTabs [data-baseweb="tab-list"]{gap:.2rem;border-bottom:1px solid var(--line);}
.stTabs [data-baseweb="tab"]{background:transparent;border-radius:8px 8px 0 0;padding:.45rem .95rem;height:auto;}
.stTabs [data-baseweb="tab"]:hover{background:rgba(10,27,54,.04);}
.stTabs [data-baseweb="tab"] p{font-weight:600;font-size:.91rem;color:var(--muted);}
.stTabs [aria-selected="true"] p{color:var(--ink);}
.stTabs [data-baseweb="tab-highlight"]{background-color:var(--gold)!important;height:3px;border-radius:3px 3px 0 0;}
.stTabs [data-baseweb="tab-border"]{display:none;}
.stPlotlyChart{background:#fff;border-radius:14px;border:1px solid var(--line);box-shadow:var(--shadow-sm);overflow:hidden;}
[data-testid="stGraphVizChart"]{background:#fff;border-radius:14px;border:1px solid var(--line);box-shadow:var(--shadow-sm);padding:.35rem;}
[data-testid="stFileUploaderDropzone"]{background:#FAFCFE;border:1.5px dashed #AEBDCF;border-radius:12px;}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--cyan);background:#F4FAFE;}
[data-testid="stToast"]{border-radius:12px;box-shadow:var(--shadow-md);}
.lt-foot{color:var(--faint);font-size:.74rem;margin-top:1.6rem;border-top:1px solid var(--line);padding-top:.6rem;}
/* static tables (used inside columns instead of st.dataframe) */
.lt-tablewrap{background:#fff;border:1px solid var(--line);border-radius:14px;overflow:auto;margin:.25rem 0 .6rem 0;box-shadow:var(--shadow-sm);}
.lt-table{width:100%;border-collapse:collapse;font-size:.84rem;line-height:1.38;}
.lt-table th{position:sticky;top:0;background:var(--surface-2);color:var(--ink-2);font-weight:650;text-align:left;padding:.48rem .65rem;
border-bottom:1px solid var(--line);white-space:nowrap;}
.lt-table td{padding:.38rem .65rem;border-bottom:1px solid #EEF2F7;vertical-align:top;color:var(--ink-2);}
.lt-table tbody tr:hover td{background:#F8FBFE;}
.lt-table tr:last-child td{border-bottom:none;}
.lt-table .r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
.lt-table .nw{white-space:nowrap;}
.lt-table tr.em td{font-weight:680;color:var(--ink);background:#F2F8FD;}
.lt-table.fixed{table-layout:fixed;}
.lt-table.fixed td{overflow-wrap:anywhere;}
.lt-table.fixed th{white-space:normal;}
.lt-table .sub{display:block;font-size:.74rem;color:var(--muted);font-weight:400;}
/* no half-visible image toolbar in recordings; no horizontal page scroll */
[data-testid="StyledFullScreenButton"]{display:none!important;}
[data-testid="stSliderThumbValue"],[data-testid="stSliderTickBarMin"],[data-testid="stSliderTickBarMax"]{font-family:var(--font)!important;}
section.main{overflow-x:hidden;}
@media (max-width:1400px){.lt-matrix{font-size:.74rem;}.lt-matrix td{padding:.24rem .15rem;}
.lt-matrix .lt-pill{padding:.05rem .35rem;font-size:.7rem;}.lt-tile .v{font-size:1.4rem;}}
</style>
"""


def esc(text) -> str:
    """HTML-escape any value."""
    return _html.escape("" if text is None else str(text))


def show(markup: str) -> None:
    """Render HTML (collapsed onto one line so Markdown never turns indentation into code blocks)."""
    st.markdown(" ".join(ln.strip() for ln in markup.splitlines() if ln.strip()), unsafe_allow_html=True)


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def active_nav(url_path: str) -> None:
    """Highlight the current page in the sidebar (Streamlit 1.37 exposes no active attribute on the link):
    cyan wash, gold edge, white label, gold icon. ``url_path`` is "" for the default page."""
    sel = f'a[data-testid="stSidebarNavLink"][href$="/{url_path}"]'
    st.markdown(f"""<style>{sel}{{background:linear-gradient(90deg,rgba(0,156,216,.28) 0%,rgba(0,156,216,.07) 100%)!important;
box-shadow:inset 3px 0 0 #FFC23D;}}{sel} span{{color:#FFFFFF!important;font-weight:650!important;}}
{sel} [data-testid="stIconMaterial"]{{color:#FFC23D!important;}}</style>""", unsafe_allow_html=True)


def banner(title: str, subtitle: str, kicker: str = "LabelTwin Cockpit") -> None:
    show(f"""<div class="lt-banner"><div class="t"><span class="k">{esc(kicker)}</span><h1>{esc(title)}</h1>
         <p>{esc(subtitle)}</p></div><div class="lt-synth"><span class="p">SYNTHETIC DEMO DATA</span>
         <span class="s">fictitious company, products, numbers and translations</span></div></div>""")


def section(title: str, caption: str | None = None) -> None:
    show(f'<div class="lt-sec"><h3>{esc(title)}</h3>{f"<span>{esc(caption)}</span>" if caption else ""}</div>')


def _tone(tone: str, default: str = "neutral") -> tuple[str, str, str, str]:
    return TONES.get(tone, TONES[default])


def pill(text: str, tone: str = "neutral") -> str:
    fg, bg, dot, ring = _tone(tone)
    return (f'<span class="lt-pill" style="color:{fg};background:{bg};box-shadow:inset 0 0 0 1px {ring}">'
            f'<i style="background:{dot}"></i>{esc(text)}</span>')


def verdict_tone(verdict: str | None) -> str:
    v = (verdict or "").upper()
    return "pass" if v == "PASS" else "fail" if v.startswith("FAIL") or v.startswith("BLOCKED") \
        else "warn" if "WARN" in v else "neutral"


def tiles(items: list[dict], cols: int | None = None) -> None:
    """Row of stat tiles: dict(label, value, sub=None, pill=None (html), accent=False)."""
    n = cols or len(items)
    cells = []
    for it in items:
        extra = f'<div style="margin-top:.3rem">{it["pill"]}</div>' if it.get("pill") else ""
        cells.append(f'<div class="lt-tile{" accent" if it.get("accent") else ""}"><div class="l">{esc(it["label"])}</div>'
                     f'<div class="v">{it["value"]}</div>'
                     f'<div class="s">{esc(it.get("sub") or "")}</div>{extra}</div>')
    show(f'<div class="lt-tiles" style="grid-template-columns:repeat({n},minmax(0,1fr))">{"".join(cells)}</div>')


def steps(items: list[tuple[str, str]]) -> None:
    """Process stepper: items of (label, state) with state in done / now / todo."""
    out = []
    for i, (label, st_) in enumerate(items, 1):
        mark = "&#10003;" if st_ == "done" else str(i)
        out.append(f'<div class="lt-step {st_}"><b>{mark}</b><span>{esc(label)}</span></div>')
    show(f'<div class="lt-steps">{"".join(out)}</div>')


def card(body: str, title: str | None = None, style: str = "") -> str:
    head = f"<h4>{esc(title)}</h4>" if title else ""
    return f'<div class="lt-card" style="{style}">{head}{body}</div>'


def note(text: str, tone: str = "info", html_body: bool = False) -> None:
    fg, bg, dot, ring = _tone(tone, "info")
    body = text if html_body else esc(text)
    show(f'<div class="lt-note" style="background:{bg};color:{fg};box-shadow:inset 0 0 0 1px {ring};'
         f'border-left:3px solid {dot}">{body}</div>')


def trunc(text, n: int) -> str:
    """Shorten at a word boundary with an ellipsis."""
    text = "" if text is None else str(text)
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,;:/-") + " …"


def table(rows: list[dict], cols: list[str] | None = None, num: tuple = (), nowrap: tuple = (), raw: tuple = (),
          max_height: int | None = None, emphasis: tuple = (), widths: dict | None = None) -> str:
    """Static HTML table (robust inside columns at any zoom); ``raw`` columns may contain HTML. ``widths``
    (column -> CSS width) switches to a fixed layout so long cells wrap instead of widening the table."""
    if not rows:
        return '<div class="lt-muted">-</div>'
    cols = cols or list(rows[0])

    def cls(c):
        return "r" if c in num else "nw" if c in nowrap and not widths else ""
    head = "".join(f'<th class="{cls(c)}">{esc(c)}</th>' for c in cols)
    colgroup = ("<colgroup>" + "".join(f'<col style="width:{widths.get(c, "auto")}">' for c in cols) + "</colgroup>"
                if widths else "")
    body = "".join(f'<tr class="{"em" if i in emphasis else ""}">' + "".join(
        f'<td class="{cls(c)}">{r.get(c, "") if c in raw else esc(r.get(c, ""))}</td>' for c in cols) + "</tr>"
        for i, r in enumerate(rows))
    style = f"max-height:{max_height}px;" if max_height else ""
    tcls = "lt-table fixed" if widths else "lt-table"
    return (f'<div class="lt-tablewrap" style="{style}"><table class="{tcls}">{colgroup}<thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def row(title: str, desc: str | list[str] = "", right: str = "", right_sub: str = "", raw: bool = False) -> str:
    """One list row: title + description lines on the left, a value (HTML allowed) on the right."""
    lines = [desc] if isinstance(desc, str) else desc
    d = "".join(f'<div class="d">{ln if raw else esc(ln)}</div>' for ln in lines if ln)
    rs = f'<div class="d">{esc(right_sub)}</div>' if right_sub else ""
    return (f'<div class="lt-row"><div class="a"><div class="t">{title if raw else esc(title)}</div>{d}</div>'
            f'<div class="b">{right}{rs}</div></div>')


def kv(rows: list[tuple[str, str]], raw: bool = False) -> str:
    """Two-column key/value table; values are escaped unless ``raw``."""
    tr = "".join(f"<tr><td>{esc(k)}</td><td>{v if raw else esc(v)}</td></tr>" for k, v in rows)
    return f'<table class="lt-kv">{tr}</table>'


def meter_list(rows: list[tuple[str, int, int, str]]) -> str:
    """Rows of (name, value, whole, colour): a name, a bar against its own whole, the figure."""
    out = []
    for name, v, whole, col in rows:
        w = 0 if not whole else max(0.0, min(100.0, 100.0 * v / whole))
        fill = f'<div class="fill" style="width:{w:.1f}%;background:{col}"></div>' if v else ""
        out.append(f'<div class="lt-meter"><span>{esc(name)}</span><div class="track">{fill}</div>'
                   f'<span class="fig">{v} / {whole}</span></div>')
    return "".join(out)


def seg_bar(parts: list[tuple[str, float]], unit: str = "s") -> str:
    """Tall segmented bar (one whole split into <= 5 parts) with a legend; labels only where they fit."""
    total = sum(v for _, v in parts) or 1.0
    blocks, legend = [], []
    for i, (name, v) in enumerate(parts):
        col = SERIES[i % len(SERIES)] if i < len(SERIES) else "#94A3B8"
        share = 100.0 * v / total
        label = f"{v:.1f} {unit}" if share >= 9 else ""
        blocks.append(f'<div style="width:{share:.2f}%;background:{col}" title="{esc(name)}: {v:.2f} {unit}">{label}</div>')
        legend.append(f'<span><i style="background:{col}"></i>{esc(name)} {v:.1f} {unit}</span>')
    return f'<div class="lt-seg">{"".join(blocks)}</div><div class="lt-legend">{"".join(legend)}</div>'


def footer(text: str = "") -> None:
    show(f'<div class="lt-foot">LabelTwin PoC - Team Praise (IIT Kharagpur) - Tata Elxsi Teliport Season 4, Case Study 4. '
         f'All data synthetic; simulated e-signatures are not a validated 21 CFR Part 11 system. {esc(text)}</div>')


def plotly_style(fig, height: int = 300, legend: bool = True):
    """Quiet chart chrome: white surface, hairline solid grid, text in ink colours, no mode bar."""
    fig.update_layout(height=height, margin=dict(l=8, r=12, t=30, b=8), paper_bgcolor="#FFFFFF",
                      plot_bgcolor="#FFFFFF", font=dict(family=FONT, size=13, color=INK), showlegend=legend,
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                                  font=dict(size=12, color=MUTED)),
                      hoverlabel=dict(font=dict(family=FONT, size=12, color=INK), bgcolor="#FFFFFF", bordercolor=LINE_2))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False, linecolor=AXIS,
                     tickfont=dict(color=MUTED, size=12), title_font=dict(color=MUTED, size=12))
    fig.update_yaxes(showgrid=False, zeroline=False, linecolor=AXIS, tickfont=dict(color=INK_2, size=12),
                     title_font=dict(color=MUTED, size=12))
    return fig


PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}
