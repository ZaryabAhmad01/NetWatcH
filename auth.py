"""Admin accounts, password hashing and login sessions."""
import hashlib
import hmac
import secrets
import time

import streamlit as st

import config
import database as db
from ui.styles import logo_html

# scrypt cost settings: deliberately slow to make password guessing expensive.
_N, _R, _P = 2 ** 14, 8, 1


def hash_password(password):
    """Return 'scrypt$n$r$p$salt$hash'. The password itself is never stored."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        test = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                              n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(test.hex(), digest)
    except (ValueError, TypeError):
        return False


def has_admin():
    return bool(db.query("SELECT 1 FROM admins LIMIT 1"))


def password_problem(password, confirm):
    if len(password) < config.MIN_PASSWORD_LENGTH:
        return f"Password must be at least {config.MIN_PASSWORD_LENGTH} characters."
    if password != confirm:
        return "The two passwords do not match."
    return None


def create_first_admin(username, password):
    """Create the admin account. Does nothing if one already exists."""
    return db.execute(
        "INSERT INTO admins(username,password_hash,created_at) "
        "SELECT ?,?,? WHERE NOT EXISTS (SELECT 1 FROM admins)",
        (username.strip(), hash_password(password), time.time())) == 1


def attempt_login(username, password):
    """Return (success, message). Locks the account after repeated failures."""
    rows = db.query("SELECT * FROM admins WHERE username=?", (username.strip(),))
    if not rows:
        hash_password(password)  # spend the same time as for a real user
        return False, "Incorrect username or password."
    user = rows[0]
    wait = user["locked_until"] - time.time()
    if wait > 0:
        return False, f"Too many failed attempts. Try again in {int(wait // 60) + 1} min."
    if verify_password(password, user["password_hash"]):
        db.execute("UPDATE admins SET failed_count=0, locked_until=0 WHERE username=?",
                   (user["username"],))
        st.session_state.user = user["username"]
        st.session_state.last_active = time.time()
        return True, ""
    fails = user["failed_count"] + 1
    locked = time.time() + config.LOCKOUT_SECONDS if fails >= config.MAX_LOGIN_ATTEMPTS else 0
    db.execute("UPDATE admins SET failed_count=?, locked_until=? WHERE username=?",
               (0 if locked else fails, locked, user["username"]))
    return False, "Incorrect username or password."


def change_password(username, current, new, confirm):
    rows = db.query("SELECT password_hash FROM admins WHERE username=?", (username,))
    if not rows or not verify_password(current, rows[0]["password_hash"]):
        return False, "Current password is incorrect."
    problem = password_problem(new, confirm)
    if problem:
        return False, problem
    db.execute("UPDATE admins SET password_hash=? WHERE username=?",
               (hash_password(new), username))
    return True, "Password changed."


def session_expired():
    limit = int(db.get_setting("session_minutes")) * 60
    return time.time() - st.session_state.get("last_active", 0) > limit


def logout():
    st.session_state.clear()


def guard_fragment():
    """Call inside auto-refreshing fragments so an idle session is logged out."""
    if "user" not in st.session_state or session_expired():
        st.rerun()


def require_login():
    """Show the setup or login screen and stop the script until signed in."""
    if "user" in st.session_state:
        if not session_expired():
            st.session_state.last_active = time.time()
            return
        logout()
        st.session_state.expired = True

    _, middle, _ = st.columns([1, 1.3, 1])
    with middle:
        st.markdown(logo_html(96, "login-logo") + "<h1 class='login-title'>NetWatch</h1>",
                    unsafe_allow_html=True)

        if not has_admin():
            st.info("Welcome! Create your administrator account. "
                    "There is no default password.")
            with st.form("setup"):
                username = st.text_input("Username", value="admin")
                password = st.text_input("Password", type="password")
                confirm = st.text_input("Confirm password", type="password")
                if st.form_submit_button("Create account", type="primary", width="stretch"):
                    problem = password_problem(password, confirm)
                    if not username.strip():
                        st.error("Enter a username.")
                    elif problem:
                        st.error(problem)
                    else:
                        create_first_admin(username, password)
                        st.rerun()
        else:
            if st.session_state.get("expired"):
                st.warning("You were logged out after a period of inactivity.")
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in", type="primary", width="stretch"):
                    ok, message = attempt_login(username, password)
                    if ok:
                        st.session_state.pop("expired", None)
                        st.rerun()
                    st.error(message)
    st.stop()
