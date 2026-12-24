"""Login / sign-up / logout screens and the owner's Admin panel."""
import time

import pandas as pd
import streamlit as st
from streamlit_cookies_controller import CookieController

from database import db
from modules import auth

COOKIE_NAME = "farm_session"


def _activate(user):
    """Point this session at the user's own database file and make sure tables exist."""
    db.set_user_db(auth.user_db_path(user["id"]))
    db.init_db()


# ---------------- admin panel (owner only) ----------------
def _render_admin(user):
    st.caption("Only you (the owner) can see this panel.")

    if st.button("Create invite code"):
        st.session_state["new_invite"] = auth.create_invite(user["id"])
    if st.session_state.get("new_invite"):
        st.code(st.session_state["new_invite"])
        st.caption(f"Give this code to your friend. It works ONCE and expires in "
                   f"{auth.INVITE_DAYS} days. It is shown only here.")

    users = auth.list_users()
    df = pd.DataFrame(users)[["id", "username", "created_at"]]
    df.columns = ["ID", "Username", "Created"]
    st.dataframe(df, hide_index=True)

    friends = [u for u in users if u["id"] != user["id"]]
    if friends:
        st.markdown("**Reset a friend's password**")
        r_user = st.selectbox("User", [f["username"] for f in friends], key="adm_reset_user")
        r_pw = st.text_input("New password (min 8 characters)", type="password",
                             key="adm_reset_pw")
        if st.button("Set new password"):
            try:
                auth.reset_password(r_user, r_pw)
                st.success("Password changed. Tell your friend the new password.")
            except ValueError as e:
                st.error(str(e))

        st.markdown("**Delete a friend's account and ALL their data**")
        d_user = st.selectbox("User to delete", [f["id"] for f in friends],
                              format_func=lambda i: next(f["username"] for f in friends
                                                         if f["id"] == i),
                              key="adm_del_user")
        sure = st.checkbox("I am sure. This cannot be undone.", key="adm_del_sure")
        if st.button("Delete user") and sure:
            try:
                auth.delete_user(d_user)
                st.rerun()
            except ValueError as e:
                st.error(str(e))


def _sidebar(controller, user):
    st.sidebar.markdown(f"👤 Logged in as **{user['username']}**")
    if auth.is_owner(user["id"]):
        with st.sidebar.expander("🔑 Admin: invite friends"):
            _render_admin(user)
    if st.sidebar.button("Logout"):
        token = st.session_state.get("token") or controller.get(COOKIE_NAME)
        auth.delete_session(token)          # token stops working on the server
        controller.remove(COOKIE_NAME)
        st.session_state.pop("user", None)
        st.session_state.pop("token", None)
        st.session_state.pop("new_invite", None)
        time.sleep(0.5)                     # give the browser time to delete the cookie
        st.rerun()


def _log_in(controller, user, remember):
    st.session_state["user"] = user
    if remember:
        token = auth.create_session(user["id"])
        st.session_state["token"] = token
        controller.set(COOKIE_NAME, token, max_age=auth.SESSION_DAYS * 24 * 3600)
        time.sleep(1.0)                     # give the browser time to save the cookie
    st.rerun()


# ---------------- forms ----------------
def _render_first_signup(controller):
    st.subheader("Create the owner account (first time setup)")
    st.caption("This first account is the OWNER. Other people join with an invite code.")
    with st.form("signup_form"):
        username = st.text_input("Username")
        pw1 = st.text_input("Password (minimum 8 characters)", type="password")
        pw2 = st.text_input("Confirm password", type="password")
        remember = st.checkbox("Keep me logged in on this device (30 days)", value=True)
        if st.form_submit_button("Create account"):
            if pw1 != pw2:
                st.error("Passwords do not match.")
            else:
                try:
                    auth.create_first_user(username, pw1)
                    _log_in(controller, auth.authenticate(username, pw1), remember)
                except ValueError as e:
                    st.error(str(e))


def _render_login(controller):
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        remember = st.checkbox("Keep me logged in on this device (30 days)", value=True)
        if st.form_submit_button("Login"):
            user = auth.authenticate(username, password)
            if user:
                _log_in(controller, user, remember)
            else:
                time.sleep(1)               # slows down password guessing
                st.error("Wrong username or password.")
    st.caption("Forgot your password? Ask the owner to reset it.")


def _render_invite_signup(controller):
    st.caption("New here? Ask the owner for an invite code.")
    with st.form("invite_signup_form"):
        code = st.text_input("Invite code")
        username = st.text_input("Choose a username")
        pw1 = st.text_input("Password (minimum 8 characters)", type="password")
        pw2 = st.text_input("Confirm password", type="password")
        remember = st.checkbox("Keep me logged in on this device (30 days)", value=True)
        if st.form_submit_button("Sign up"):
            if pw1 != pw2:
                st.error("Passwords do not match.")
            else:
                try:
                    auth.create_user_with_invite(username, pw1, code)
                    _log_in(controller, auth.authenticate(username, pw1), remember)
                except ValueError as e:
                    time.sleep(1)           # slows down code guessing
                    st.error(str(e))


def require_login():
    """Call near the top of app.py. Returns the user dict, or stops the page.

    After login it also switches this session to the user's own database.
    """
    controller = CookieController()

    user = st.session_state.get("user")
    if user:
        _activate(user)
        _sidebar(controller, user)
        return user

    token = controller.get(COOKIE_NAME)
    user = auth.get_user_by_token(token)
    if user:
        st.session_state["user"] = user
        st.session_state["token"] = token
        _activate(user)
        _sidebar(controller, user)
        return user

    st.title("🌾 Smart Farm Manager")
    if auth.user_count() == 0:
        _render_first_signup(controller)
    else:
        tab_login, tab_signup = st.tabs(["Login", "Sign up (invite code)"])
        with tab_login:
            _render_login(controller)
        with tab_signup:
            _render_invite_signup(controller)
    st.stop()