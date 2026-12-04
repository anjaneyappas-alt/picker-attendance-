"""Picker attendance - supervisor dashboard (Streamlit).

Reads the same Supabase project as the Android app. Supervisors sign in with an admin
picker code + PIN. The page uses only the PUBLISHABLE key; row level security in the
database decides what a signed-in person may see, so a picker login cannot open the board.
"""
import io
import re
import time
from datetime import datetime

import pandas as pd
import requests
import segno
import streamlit as st

st.set_page_config(page_title="Picker attendance", page_icon="🟢", layout="wide")

REFRESH_SECONDS = 30
TIMEOUT = 15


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


def status_label(r) -> str:
    if r["on_break"]:
        return "On break"
    s = r["status"]
    if s == "late":
        mins = r.get("minutes_after_start")
        return f"Late {int(mins)}m" if pd.notna(mins) else "Late"
    return {"present": "Present", "absent": "Not in", "leave": "On leave", "expected": "Expected"}.get(s, s)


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


# ------------------------------------------------------------------ login view

def login_view(msg: str = ""):
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("### Supervisor sign in")
        st.caption("Use an admin picker code and PIN.")
        with st.form("login"):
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

    head, btn1, btn2 = st.columns([6, 1, 1])
    with head:
        st.subheader(site.get("name") or "Attendance")
        st.caption(f"{now.strftime('%A, %d %B')}  ·  updated {now.strftime('%I:%M %p').lstrip('0')}  ·  refreshes every {REFRESH_SECONDS}s")
    with btn1:
        st.button("Refresh", use_container_width=True, key="refresh")  # any click reruns the fragment
    with btn2:
        if st.button("Sign out", use_container_width=True, key="signout"):
            sign_out()
            st.rerun()

    if df.empty:
        st.info("No pickers yet. Run the import script to add them.")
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

        k = st.columns(6)
        pct = f"{round(len(checked_in) / scheduled * 100)}% of scheduled" if scheduled else None
        k[0].metric("Checked in", f"{len(checked_in)} / {scheduled}", pct, delta_color="off")
        k[1].metric("On the floor", on_floor, help="In the DC, working")
        k[2].metric("On break", on_break, f"{over} over {hm(allowance)}" if over else None, delta_color="inverse")
        k[3].metric("Late", late)
        k[4].metric("Not in", absent, help="Past shift start + grace period")
        k[5].metric("GPS silent", stale, help="No location signal for 10+ minutes while on shift")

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

        def clock(ts):
            return ts.strftime("%I:%M %p").lstrip("0") if pd.notna(ts) else "–"

        def map_link(r):
            if pd.notna(r["last_lat"]) and pd.notna(r["in_at"]) and pd.isna(r["out_at"]):
                return f"https://www.google.com/maps?q={float(r['last_lat'])},{float(r['last_lng'])}"
            return ""

        table = pd.DataFrame({
            "Picker": view["name"] + "  (" + view["code"] + ")",
            "Zone": view["zone"].fillna("–"),
            "Shift": view["shift_start"].fillna("").astype(str).str[:5],
            "In": view["in_at"].map(clock),
            "Out": view["out_at"].map(clock),
            "Status": view.apply(status_label, axis=1),
            "GPS": view["gps_stale"].map({True: "⚠ silent", False: ""}),
            "Break used (min)": view["break_used_min"].round().astype(int),
            "Over": (view["break_used_min"] > view["break_minutes"]).map({True: "over", False: ""}),
            "Last seen": view.apply(lambda r: ago(r["last_ping_at"], now) if pd.notna(r["in_at"]) else "–", axis=1),
            "Map": view.apply(map_link, axis=1),
        })
        st.dataframe(
            table,
            hide_index=True,
            use_container_width=True,
            height=min(720, 40 + 35 * max(len(table), 3)),
            column_config={
                "Break used (min)": st.column_config.ProgressColumn(
                    "Break used", min_value=0, max_value=allowance, format="%d min"),
                "Map": st.column_config.LinkColumn("Map", display_text="Open"),
            },
        )
        if table.empty:
            st.caption("No pickers match.")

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
