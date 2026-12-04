"""Picker attendance - supervisor dashboard (Streamlit), liquid-glass theme.

Reads the same Supabase project as the Android app. Supervisors sign in with an admin
picker code + PIN. The page uses only the PUBLISHABLE key; row level security in the
database decides what a signed-in person may see.
"""
import html
import io
import re
import time

import pandas as pd
import requests
import segno
import streamlit as st

st.set_page_config(page_title="Picker attendance", page_icon="🟢", layout="wide")

REFRESH_SECONDS = 30
TIMEOUT = 15

# ------------------------------------------------------------------ theme

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root{
  --ink:#2a3042; --ink2:#8087a0; --accent:#596d96; --glass:rgba(255,255,255,.62);
  --edge:rgba(255,255,255,.88); --shadow:0 12px 34px rgba(62,72,112,.12);
}
html, body, .stApp, .stApp p, .stApp label, .stApp input, .stApp button, .stApp textarea{font-family:'Inter',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}
.stApp{
  color:var(--ink);
  background:
    radial-gradient(900px 620px at 8% -5%, #c9d4ee 0%, rgba(201,212,238,0) 62%),
    radial-gradient(800px 620px at 98% 12%, #efd6de 0%, rgba(239,214,222,0) 62%),
    radial-gradient(1000px 700px at 62% 105%, #d3e4d7 0%, rgba(211,228,215,0) 62%),
    #e7eaf3 !important;
  background-attachment: fixed !important;
}
[data-testid="stHeader"]{background:transparent !important}
[data-testid="stToolbar"], [data-testid="stDecoration"], footer, #MainMenu{display:none !important}
.block-container{padding-top:2.4rem !important; max-width:1320px}
h1,h2,h3{color:var(--ink) !important; letter-spacing:-.02em}

/* glass surfaces */
.glass, [data-testid="stForm"], [data-testid="stExpander"]{
  background:var(--glass) !important;
  -webkit-backdrop-filter:blur(20px) saturate(1.5); backdrop-filter:blur(20px) saturate(1.5);
  border:1px solid var(--edge) !important; border-radius:26px !important;
  box-shadow:var(--shadow), inset 0 1px 0 rgba(255,255,255,.95);
}
[data-testid="stExpander"] details{border:none !important}
[data-testid="stExpander"] summary{padding:.9rem 1.2rem; font-weight:600}
[data-testid="stForm"]{padding:1.4rem 1.4rem 1.2rem}

/* page title + chips */
.title{font-size:2.15rem; font-weight:650; letter-spacing:-.03em; margin:0 0 .5rem; color:var(--ink)}
.row{display:flex; flex-wrap:wrap; align-items:center; gap:.5rem .6rem; margin-bottom:1.1rem}
.pill{display:inline-flex; align-items:center; gap:.35rem; padding:.28rem .8rem; border-radius:999px;
  background:rgba(255,255,255,.78); border:1px solid var(--edge); font-size:.84rem; color:var(--ink);
  box-shadow:0 2px 8px rgba(62,72,112,.06)}
.muted{color:var(--ink2); font-size:.84rem}
.sp{flex:1}
.lg{padding:.22rem .7rem; font-size:.82rem; font-weight:600; border-radius:999px}
.lg.good{background:#e1f4e8; color:#1d8a4b} .lg.mid{background:#fff1d8; color:#b3741a} .lg.bad{background:#fde3e3; color:#c13b3b}

/* KPI cards */
.kpis{display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:1rem; margin:.3rem 0 1.3rem}
@media (max-width:1150px){.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:640px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))} .kpi .v{font-size:2rem}}
.kpi{position:relative; padding:1.15rem 1.3rem 1.1rem; min-height:132px}
.kpi .l{font-size:.9rem; font-weight:600; color:#3b4259}
.kpi .v{font-size:2.5rem; font-weight:650; letter-spacing:-.03em; line-height:1.15; margin-top:.35rem; font-variant-numeric:tabular-nums}
.kpi .v small{font-size:1.1rem; color:var(--ink2); font-weight:500}
.kpi .n{font-size:.8rem; color:var(--ink2); margin-top:.2rem}
.kpi .n.warn{color:#c13b3b; font-weight:600}
.kpi .ic{position:absolute; top:1rem; right:1.1rem; width:38px; height:38px; border-radius:50%;
  background:rgba(255,255,255,.85); display:flex; align-items:center; justify-content:center;
  box-shadow:0 3px 10px rgba(62,72,112,.10), inset 0 1px 0 #fff}
.kpi .ic svg{width:18px; height:18px; stroke:#4a5578; fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round}
.meter{height:7px; border-radius:99px; background:rgba(120,130,170,.18); margin-top:.7rem; overflow:hidden}
.meter i{display:block; height:100%; border-radius:99px; background:linear-gradient(90deg,#7f93bf,#596d96)}
.meter i.over{background:linear-gradient(90deg,#e69a9a,#cf4a4a)}

/* table */
.tw{padding:.4rem .6rem .7rem; overflow-x:auto; max-height:680px; overflow-y:auto}
table.tb{width:100%; border-collapse:collapse; font-size:.9rem; border:none !important}
.tb th,.tb td{border-left:0 !important; border-right:0 !important}
.tb tr{background:transparent !important}
.tb th{position:sticky; top:0; text-align:left; padding:.8rem .8rem .6rem; color:var(--ink2); font-weight:600; font-size:.76rem;
  letter-spacing:.06em; text-transform:uppercase; background:rgba(240,242,250,.9)}
.tb td{padding:.72rem .8rem; border-top:1px solid rgba(120,130,170,.14); white-space:nowrap; color:var(--ink)}
.tb tr:hover td{background:rgba(255,255,255,.45)}
.tb .code{color:var(--ink2); font-size:.8rem; margin-left:.35rem}
.tb .num{font-variant-numeric:tabular-nums}
.tb .bar{display:inline-block; width:92px; height:7px; border-radius:99px; background:rgba(120,130,170,.2); vertical-align:middle; margin-right:.55rem; overflow:hidden}
.tb .bar i{display:block; height:100%; border-radius:99px; background:linear-gradient(90deg,#7f93bf,#596d96)}
.tb .bar i.over{background:linear-gradient(90deg,#e69a9a,#cf4a4a)}
.tb a{color:#44588a; font-weight:600; text-decoration:none}
.st-pill{display:inline-block; padding:.2rem .7rem; border-radius:999px; font-size:.78rem; font-weight:600}
.st-present{background:#e1f4e8; color:#1d8a4b} .st-late{background:#fff1d8; color:#b3741a}
.st-absent{background:#fde3e3; color:#c13b3b} .st-break{background:#e2eafb; color:#38559a}
.st-leave,.st-expected{background:#ececf4; color:#6b7188} .st-gps{background:#fff1d8; color:#b3741a; margin-left:.35rem}
.empty{padding:2.2rem; text-align:center; color:var(--ink2)}

/* controls */
[data-baseweb="input"] > div, [data-baseweb="select"] > div, [data-baseweb="base-input"]{
  background:rgba(255,255,255,.78) !important; border:1px solid var(--edge) !important; border-radius:999px !important;
  box-shadow:0 2px 8px rgba(62,72,112,.05)}
[data-baseweb="input"] input{background:transparent !important; color:var(--ink) !important}
[data-testid="stTextInput"] label p, [data-testid="stSelectbox"] label p{color:var(--ink2)}
.stButton > button, .stDownloadButton > button, [data-testid^="stBaseButton-secondary"]{
  background:rgba(255,255,255,.85) !important; color:var(--ink) !important; border:1px solid var(--edge) !important;
  border-radius:999px !important; font-weight:600; box-shadow:0 3px 10px rgba(62,72,112,.08)}
.stButton > button:hover, .stDownloadButton > button:hover{background:#fff !important; border-color:#cfd6ea !important}
[data-testid^="stBaseButton-primary"]{
  background:linear-gradient(180deg,#667ba6,#52668f) !important; color:#fff !important; border:none !important;
  border-radius:999px !important; font-weight:600; box-shadow:0 8px 18px rgba(82,102,143,.35)}
.login-h{font-size:1.5rem; font-weight:650; letter-spacing:-.02em; margin:0 0 .15rem}
.logo{width:54px; height:54px; border-radius:50%; margin:0 auto .8rem; display:flex; align-items:center; justify-content:center;
  background:rgba(255,255,255,.9); box-shadow:0 6px 18px rgba(62,72,112,.15), inset 0 1px 0 #fff}
.logo svg{width:26px; height:26px; stroke:#52668f; fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round}
[data-testid="stImage"] img{border-radius:18px; box-shadow:0 8px 22px rgba(62,72,112,.15)}
</style>
"""

ICON = {
    "in": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5"/>',
    "floor": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "break": '<path d="M4 9h12v5a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z"/><path d="M16 10h2a2 2 0 0 1 0 4h-2"/><path d="M7 3v2M11 3v2"/>',
    "late": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "absent": '<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6"/><path d="m16 9 5 5M21 9l-5 5"/>',
    "gps": '<path d="M12 21s-6-5.6-6-11a6 6 0 0 1 12 0c0 5.4-6 11-6 11z"/><circle cx="12" cy="10" r="2.2"/>',
    "logo": '<path d="M12 21s-6-5.6-6-11a6 6 0 0 1 12 0c0 5.4-6 11-6 11z"/><path d="m9.5 10 1.8 1.8L15 8.2"/>',
}


def svg(name: str) -> str:
    return f'<svg viewBox="0 0 24 24">{ICON[name]}</svg>'


st.markdown(CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------ config

def cfg(name: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default


URL = cfg("SUPABASE_URL").rstrip("/")
KEY = cfg("SUPABASE_KEY")
EMAIL_DOMAIN = cfg("EMAIL_DOMAIN", "pickers.example.com")

if not URL or not KEY or "YOUR-" in URL or "YOUR-" in KEY:
    st.error("Set SUPABASE_URL and SUPABASE_KEY in the app's secrets first.")
    st.stop()


# ------------------------------------------------------------------ supabase (plain REST)

class AuthError(Exception):
    pass


def _store(tok: dict) -> None:
    st.session_state["auth"] = {
        "access": tok["access_token"],
        "refresh": tok.get("refresh_token"),
        "exp": time.time() + int(tok.get("expires_in", 3600)),
    }


def sign_in(code: str, pin: str) -> bool:
    r = requests.post(
        f"{URL}/auth/v1/token?grant_type=password",
        headers={"apikey": KEY, "Content-Type": "application/json"},
        json={"email": f"{code.strip().lower()}@{EMAIL_DOMAIN}", "password": pin},
        timeout=TIMEOUT,
    )
    if r.status_code != 200:
        return False
    tok = r.json()
    # Only admin logins may open the board (pickers can only ever see their own row anyway).
    uid = (tok.get("user") or {}).get("id")
    chk = requests.get(
        f"{URL}/rest/v1/pickers",
        headers={"apikey": KEY, "Authorization": f"Bearer {tok['access_token']}"},
        params={"select": "role", "id": f"eq.{uid}", "active": "eq.true"},
        timeout=TIMEOUT,
    )
    if chk.status_code != 200 or not chk.json() or chk.json()[0].get("role") != "admin":
        st.session_state["login_msg"] = "That login is not an admin."
        return False
    _store(tok)
    return True


def sign_out() -> None:
    st.session_state.pop("auth", None)


def token() -> str:
    a = st.session_state.get("auth")
    if not a:
        raise AuthError("not signed in")
    if time.time() > a["exp"] - 60:  # refresh a minute early
        if not a.get("refresh"):
            raise AuthError("expired")
        r = requests.post(
            f"{URL}/auth/v1/token?grant_type=refresh_token",
            headers={"apikey": KEY, "Content-Type": "application/json"},
            json={"refresh_token": a["refresh"]},
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            raise AuthError("expired")
        _store(r.json())
        a = st.session_state["auth"]
    return a["access"]


def rest(path: str, params: dict | None = None) -> list:
    r = requests.get(
        f"{URL}/rest/v1/{path}",
        headers={"apikey": KEY, "Authorization": f"Bearer {token()}"},
        params=params,
        timeout=TIMEOUT,
    )
    if r.status_code in (401, 403):
        raise AuthError("not allowed")
    r.raise_for_status()
    return r.json()


def load():
    board = rest("today_board", {"select": "*", "order": "name.asc"})
    sites = rest("sites", {"select": "*", "limit": 1})
    try:
        secrets_rows = rest("site_secrets", {"select": "qr_token", "limit": 1})
    except AuthError:
        secrets_rows = []
    site = sites[0] if sites else {}
    qr = secrets_rows[0]["qr_token"] if secrets_rows else None
    return board, site, qr


# ------------------------------------------------------------------ helpers

def esc(v) -> str:
    return html.escape("" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v))


def hm(minutes) -> str:
    m = max(0, int(round(minutes or 0)))
    return f"{m // 60}h {m % 60:02d}m"


def ago(ts, now) -> str:
    if ts is None or pd.isna(ts):
        return "never"
    m = int((now - ts).total_seconds() // 60)
    if m < 1:
        return "just now"
    return f"{m} min ago" if m < 60 else f"{m // 60}h ago"


def clock(ts) -> str:
    return ts.strftime("%I:%M %p").lstrip("0") if pd.notna(ts) else "–"


def status_of(r):
    """(css class, label) for the status pill."""
    if r["on_break"]:
        return "break", "On break"
    s = r["status"]
    if s == "late":
        mins = r.get("minutes_after_start")
        return "late", f"Late {int(mins)}m" if pd.notna(mins) else "Late"
    label = {"present": "Present", "absent": "Not in", "leave": "On leave", "expected": "Expected"}.get(s, s)
    return s if s in ("present", "absent", "leave", "expected") else "expected", label


def build_frame(rows: list, tz: str):
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for c in ("in_at", "out_at", "last_ping_at"):
        df[c] = pd.to_datetime(df[c], utc=True, errors="coerce").dt.tz_convert(tz)
    df["on_break"] = df["on_break"].fillna(False).astype(bool)
    df["gps_stale"] = df["gps_stale"].fillna(False).astype(bool)
    df["break_used_min"] = pd.to_numeric(df["break_used_min"], errors="coerce").fillna(0)
    df["break_minutes"] = pd.to_numeric(df["break_minutes"], errors="coerce").fillna(90)
    return df


def kpi(label, value, note="", icon="in", warn=False, meter=None, small=""):
    m = f'<div class="meter"><i style="width:{max(0, min(100, meter))}%"></i></div>' if meter is not None else ""
    n = f'<div class="n{" warn" if warn else ""}">{esc(note)}</div>' if note else ""
    sm = f" <small>{esc(small)}</small>" if small else ""
    return (f'<div class="glass kpi"><div class="l">{esc(label)}</div><div class="ic">{svg(icon)}</div>'
            f'<div class="v">{esc(value)}{sm}</div>{n}{m}</div>')


def table_html(view: pd.DataFrame, now) -> str:
    if view.empty:
        return '<div class="empty">No pickers match.</div>'
    head = "".join(f"<th>{h}</th>" for h in ["Picker", "Zone", "Shift", "In", "Out", "Status", "Break used", "Last seen", ""])
    body = []
    for _, r in view.iterrows():
        cls, label = status_of(r)
        over = r["break_used_min"] > r["break_minutes"]
        pct = min(100, r["break_used_min"] / r["break_minutes"] * 100) if r["break_minutes"] else 0
        gps = '<span class="st-pill st-gps">GPS silent</span>' if r["gps_stale"] else ""
        link = ""
        if pd.notna(r["last_lat"]) and pd.notna(r["in_at"]) and pd.isna(r["out_at"]):
            link = f'<a href="https://www.google.com/maps?q={float(r["last_lat"])},{float(r["last_lng"])}" target="_blank" rel="noopener">Map</a>'
        seen = ago(r["last_ping_at"], now) if pd.notna(r["in_at"]) else "–"
        body.append(
            "<tr>"
            f'<td><b>{esc(r["name"])}</b><span class="code">{esc(r["code"])}</span></td>'
            f'<td>{esc(r["zone"]) or "–"}</td>'
            f'<td class="num">{esc(str(r["shift_start"] or "")[:5])}</td>'
            f'<td class="num">{clock(r["in_at"])}</td><td class="num">{clock(r["out_at"])}</td>'
            f'<td><span class="st-pill st-{cls}">{esc(label)}</span>{gps}</td>'
            f'<td class="num"><span class="bar"><i class="{"over" if over else ""}" style="width:{pct:.0f}%"></i></span>{hm(r["break_used_min"])}{" over" if over else ""}</td>'
            f'<td style="color:var(--ink2)">{esc(seen)}</td><td>{link}</td>'
            "</tr>"
        )
    return f'<table class="tb"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


# ------------------------------------------------------------------ login view

def login_view(msg: str = ""):
    _, mid, _ = st.columns([1, 1.1, 1])
    with mid:
        st.markdown("<div style='height:7vh'></div>", unsafe_allow_html=True)
        with st.form("login"):
            st.markdown(f'<div class="logo">{svg("logo")}</div><div class="login-h" style="text-align:center">Supervisor sign in</div>'
                        '<div class="muted" style="text-align:center;margin-bottom:.8rem">Use an admin picker code and PIN.</div>',
                        unsafe_allow_html=True)
            code = st.text_input("Admin code")
            pin = st.text_input("PIN", type="password")
            go = st.form_submit_button("Sign in", type="primary", use_container_width=True)
        if msg:
            st.warning(msg)
        if go:
            if not code or not pin:
                st.error("Enter your code and PIN.")
            elif sign_in(code, pin):
                st.rerun()
            else:
                st.error(st.session_state.pop("login_msg", "Wrong code or PIN."))


# ------------------------------------------------------------------ board view

@st.fragment(run_every=REFRESH_SECONDS)
def board_view():
    try:
        rows, site, qr_token = load()
    except AuthError:
        sign_out()
        st.session_state["login_msg"] = "Session expired, or this login is not an admin."
        st.rerun()
        return
    except requests.RequestException as e:
        st.error(f"Could not reach the database: {e}")
        return

    tz = site.get("timezone") or "Asia/Kolkata"
    now = pd.Timestamp.now(tz=tz)
    df = build_frame(rows, tz)

    left, b1, b2 = st.columns([8, 1.1, 1.1])
    with left:
        st.markdown(
            f'<div class="title">{esc(site.get("name") or "Attendance")} overview</div>'
            f'<div class="row"><span class="pill">{now.strftime("%A, %d %B")}</span>'
            f'<span class="pill">updated {now.strftime("%I:%M %p").lstrip("0")}</span>'
            f'<span class="muted">refreshes every {REFRESH_SECONDS}s</span></div>',
            unsafe_allow_html=True)
    with b1:
        st.button("Refresh", use_container_width=True, key="refresh")  # any click reruns the fragment
    with b2:
        if st.button("Sign out", use_container_width=True, key="signout"):
            sign_out()
            st.rerun()

    if df.empty:
        st.markdown('<div class="glass empty">No pickers yet. Run the import script to add them.</div>', unsafe_allow_html=True)
    else:
        allowance = int(df["break_minutes"].iloc[0])
        checked_in = df[df["in_at"].notna() & ~df["leave"]]
        scheduled = int((~df["leave"]).sum())
        on_floor = int((checked_in["out_at"].isna() & ~checked_in["on_break"]).sum())
        on_break = int(df["on_break"].sum())
        late = int((df["status"] == "late").sum())
        absent = int((df["status"] == "absent").sum())
        over = int((df["break_used_min"] > df["break_minutes"]).sum())
        stale = int(df["gps_stale"].sum())
        pct = round(len(checked_in) / scheduled * 100) if scheduled else 0

        st.markdown(
            '<div class="kpis">'
            + kpi("Checked in", len(checked_in), f"of {scheduled} scheduled · {pct}%", "in", meter=pct)
            + kpi("On the floor", on_floor, "In the DC, working", "floor")
            + kpi("On break", on_break, f"{over} over {hm(allowance)}" if over else "Left the premises", "break", warn=bool(over))
            + kpi("Late", late, "After start + grace", "late")
            + kpi("Not in", absent, "Past start + grace", "absent")
            + kpi("GPS silent", stale, "No signal 10+ min on shift", "gps", warn=bool(stale))
            + "</div>", unsafe_allow_html=True)

        f1, f2, f3 = st.columns([2, 1, 1])
        q = f1.text_input("Search", placeholder="Search name or code", label_visibility="collapsed", key="q").strip().lower()
        zones = sorted(z for z in df["zone"].dropna().unique())
        zone = f2.selectbox("Zone", ["All zones"] + zones, label_visibility="collapsed", key="zone")
        flt = f3.selectbox("Show", ["Everyone", "Not in", "Late", "On break", "Over break allowance", "GPS silent"],
                           label_visibility="collapsed", key="flt")

        view = df.copy()
        if q:
            view = view[(view["name"].fillna("") + " " + view["code"].fillna("")).str.lower().str.contains(q, regex=False)]
        if zone != "All zones":
            view = view[view["zone"] == zone]
        view = {
            "Everyone": view,
            "Not in": view[view["status"] == "absent"],
            "Late": view[view["status"] == "late"],
            "On break": view[view["on_break"]],
            "Over break allowance": view[view["break_used_min"] > view["break_minutes"]],
            "GPS silent": view[view["gps_stale"]],
        }[flt]

        rank = {"absent": 0, "late": 1, "expected": 2, "present": 3, "leave": 4}
        view = view.assign(_b=~view["on_break"], _r=view["status"].map(rank).fillna(5)).sort_values(["_b", "_r", "name"])
        st.markdown(f'<div class="glass tw">{table_html(view, now)}</div>', unsafe_allow_html=True)

    st.markdown("<div style='height:.9rem'></div>", unsafe_allow_html=True)
    with st.expander("Gate QR code (print and post at the DC gate)"):
        if qr_token and re.fullmatch(r"[A-Z0-9]{6,12}", qr_token):
            payload = f"PA1:{qr_token}"
            buf = io.BytesIO()
            segno.make(payload, error="m").save(buf, kind="png", scale=10, border=4)
            png = buf.getvalue()
            c1, c2 = st.columns([1, 2])
            c1.image(png, width=240)
            c2.caption("Backup text")
            c2.code(payload, language=None)
            c2.download_button("Download QR as PNG", png, file_name="gate-qr.png", mime="image/png")
        else:
            st.caption("The gate code is visible to admin logins only.")


# ------------------------------------------------------------------ main

if "auth" not in st.session_state:
    login_view(st.session_state.pop("login_msg", ""))
else:
    board_view()
