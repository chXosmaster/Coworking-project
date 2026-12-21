import sys
from pathlib import Path
from functools import wraps

sys.path.insert(0, str(Path(__file__).resolve().parent))

from flask import Flask, render_template, request, redirect, url_for, session, abort
from db.DbConnector import DbConnector
from crud.UserCRUD import UserCRUD
from crud.CoworkingCRUD import CoworkingCRUD

app = Flask(__name__)
app.secret_key = "coworking_secret_key"

db = DbConnector()
user_crud = UserCRUD(db)
coworking_crud = CoworkingCRUD(db)


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper


def role_required(*allowed_roles):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session.get("role") not in allowed_roles:
                abort(403)
            return func(*args, **kwargs)
        return wrapper
    return decorator


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user_login = request.form.get("login", "").strip()
        user_password = request.form.get("password", "").strip()

        user = user_crud.authenticate(user_login, user_password)
        if user:
            role = user["role_code"] or "user"
            session["user_id"] = user["id"]
            session["user_fio"] = user["fio"]
            session["role"] = role

            if role == "admin":
                return redirect(url_for("admin_users"))
            if role == "manager":
                return redirect(url_for("manager_bookings"))
            return redirect(url_for("user_profile"))

        return render_template("login.html", error="Неверный логин или пароль, либо учётная запись заблокирована")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/admin/users")
@role_required("admin")
def admin_users():
    users = user_crud.get_all_users()
    return render_template("admin/users.html", users=users)


@app.route("/admin/roles")
@role_required("admin")
def admin_roles():
    roles = user_crud.get_all_roles()
    return render_template("admin/roles.html", roles=roles)


@app.route("/admin/billing")
@role_required("admin")
def admin_billing():
    billings = coworking_crud.get_billings()
    return render_template("admin/billing.html", billings=billings)


@app.route("/admin/reports")
@role_required("admin")
def admin_reports():
    q_num = request.args.get("q", "1")
    if q_num not in {str(i) for i in range(1, 15)}:
        q_num = "1"

    report_title, report_data = coworking_crud.get_report(q_num)
    return render_template(
        "admin/reports.html",
        q_num=q_num,
        report_title=report_title,
        report_data=report_data
    )


@app.route("/manager/bookings", methods=["GET", "POST"])
@role_required("manager", "admin")
def manager_bookings():
    if request.method == "POST":
        coworking_crud.cancel_expired_bookings()
        return redirect(url_for("manager_bookings"))

    bookings = coworking_crud.get_meeting_bookings()
    return render_template("manager/bookings.html", bookings=bookings)


@app.route("/manager/guests", methods=["GET", "POST"])
@role_required("manager", "admin")
def manager_guests():
    msg = None
    if request.method == "POST":
        fio = request.form.get("fio", "").strip()
        zone = request.form.get("zone", "Главный вход").strip()
        purpose = request.form.get("purpose", "").strip()
        has_2fa = bool(request.form.get("has_2fa"))

        _, msg = coworking_crud.register_guest_access(fio, zone, purpose, has_2fa)

    logs = coworking_crud.get_recent_access_logs(15)
    return render_template("manager/guests.html", logs=logs, msg=msg)


@app.route("/manager/payments")
@role_required("manager", "admin")
def manager_payments():
    payments = coworking_crud.get_billings()
    return render_template("manager/payments.html", payments=payments)


@app.route("/user/profile")
@login_required
def user_profile():
    return render_template("user/profile.html")


@app.route("/user/catalog")
@login_required
def user_catalog():
    workspaces = coworking_crud.get_workspaces()
    rooms = coworking_crud.get_meeting_rooms()
    return render_template("user/catalog.html", workspaces=workspaces, rooms=rooms)


@app.route("/user/my_bookings")
@login_required
def user_my_bookings():
    bookings = coworking_crud.get_meeting_bookings()
    return render_template("user/my_bookings.html", bookings=bookings)


@app.errorhandler(403)
def forbidden(e):
    return "<h2>403 — Доступ запрещён</h2><p><a href='/'>На главную</a></p>", 403


@app.errorhandler(404)
def page_not_found(e):
    return "<h2>404 — Страница не найдена</h2><p><a href='/'>На главную</a></p>", 404


@app.errorhandler(500)
def internal_server_error(e):
    return "<h2>500 — Внутренняя ошибка сервера</h2><p><a href='/'>На главную</a></p>", 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
