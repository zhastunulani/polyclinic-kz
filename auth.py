import functools
import secrets

from flask import abort, flash, redirect, request, session, url_for


ROLE_LABELS = {
    "head_doctor": "Бас дәрігер",
    "doctor": "Дәрігер",
    "patient": "Пациент",
}


def login_required(view):
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if not session.get("user_id"):
            flash("Жүйеге кіру қажет.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(**kwargs)

    return wrapped_view


def roles_required(*allowed_roles):
    def decorator(view):
        @functools.wraps(view)
        @login_required
        def wrapped_view(**kwargs):
            if session.get("role_name") not in allowed_roles:
                abort(403)
            return view(**kwargs)

        return wrapped_view

    return decorator


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def validate_csrf():
    expected = session.get("csrf_token")
    received = request.form.get("csrf_token")
    if not expected or not received or not secrets.compare_digest(expected, received):
        abort(400, description="Қауіпсіздік токені жарамсыз. Бетті жаңартып көріңіз.")
