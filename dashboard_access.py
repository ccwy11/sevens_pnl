"""Fail closed before loading any financial data. Roles are resolved server side."""
import hmac
import hashlib
import os
from pathlib import Path
import secrets
import threading
import time

from dotenv import dotenv_values
import streamlit as st

ROOT = Path(__file__).resolve().parent
ACCESS = ROOT / ".env.access"
ROLES = {"admin": None, "sevens": "SEVENS", "kuro": "Kuro Kare",
         "meat_devil": "Meat Devil", "patty": "Patty"}
IDLE = 1800


def password_key(role):
    return "PNL_PASSWORD_" + role.upper()


def credentials():
    config = dotenv_values(ACCESS) if ACCESS.is_file() else {}
    passwords = {}
    for role in ROLES:
        name = password_key(role)
        value = os.getenv(name, config.get(name))
        if value:
            if len(value) < 16 or value in passwords.values():
                return {}
            passwords[role] = value
    return passwords if "admin" in passwords else {}


@st.cache_resource
def _guard():
    return threading.Lock(), {}, secrets.token_bytes(32)


def _stamp(role, password):
    return hmac.new(_guard()[2], (role+"\0"+password).encode(), hashlib.sha256).digest()


def _verify(role, value, passwords, now):
    # Fixed keys bound memory. A reconnect cannot reset the attempt counter.
    lock, failures, _ = _guard()
    with lock:
        key = role if role in ROLES else "unknown"
        recent = [t for t in failures.get(key, []) if now-t < 60]
        if len(recent) >= 6:
            return False
        if role in passwords and hmac.compare_digest(value.encode(), passwords[role].encode()):
            failures.pop(key, None)
            return True
        failures[key] = recent + [now]
        return False


def sign_out():
    st.session_state.clear()


def require_login():
    passwords = credentials()
    if not passwords:
        st.error("Configure unique PNL passwords of at least 16 characters, including admin. See ACCESS.md.")
        st.stop()
    session = st.session_state.get("_pnl_auth")
    now = time.monotonic()
    if session:
        role, stamp, last = session
        if (role in passwords and now-last < IDLE and
                hmac.compare_digest(stamp, _stamp(role, passwords[role]))):
            st.session_state["_pnl_auth"] = role, stamp, now
            st.sidebar.caption("Administrator" if role == "admin" else f"{ROLES[role]} · Read only")
            st.sidebar.button("Sign out", on_click=sign_out)
            return role
        sign_out()
        st.rerun()
    st.title("Central kitchens")
    with st.form("login", clear_on_submit=True):
        role = st.text_input("Username", max_chars=40).strip().lower()
        password = st.text_input("Password", type="password", max_chars=256)
        if st.form_submit_button("Sign in"):
            if _verify(role, password, passwords, now):
                st.session_state["_pnl_auth"] = role, _stamp(role, passwords[role]), now
                st.rerun()
            st.error("Sign-in failed. Check your credentials or wait a minute after repeated attempts.")
    st.stop()


if __name__ == "__main__":
    # Exclusive creation avoids replacing an existing user's credentials.
    with os.fdopen(os.open(ACCESS, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        for role in ROLES:
            print(f"{password_key(role)}={secrets.token_urlsafe(24)}", file=f)
    print("Created private dashboard credentials in .env.access")
