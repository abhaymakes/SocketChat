from flask import session, redirect, url_for
from flask_login import current_user, logout_user

def check_concurrent_login():
    if current_user.is_authenticated:
        if session.get("session_token") != current_user.session_token:
            logout_user()
            session.clear()
            return redirect(url_for("auth.login"))