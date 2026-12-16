import hmac
import os
import secrets
from datetime import date, datetime

import click
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(
    __name__,
    template_folder="../frontend/templates",
    static_folder="../frontend/static",
)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///lostfound.db"
)
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 280}
db = SQLAlchemy(app)

CATEGORIES = [
    "Electronics",
    "Keys",
    "Bags & Backpacks",
    "Wallets & IDs",
    "Clothing",
    "Bottles",
    "Books & Supplies",
    "Jewelry & Accessories",
    "Other",
]


# ---------------------------------------------------------------- models

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, default="")
    email = db.Column(db.String(190), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    listings = db.relationship("Listing", backref="user", lazy=True)

    @property
    def display_name(self):
        return self.name or self.email.split("@", 1)[0]


class Listing(db.Model):
    __tablename__ = "listings"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)
    title = db.Column(db.String(140), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(180), nullable=False)
    item_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Message(db.Model):
    __tablename__ = "messages"
    id = db.Column(db.Integer, primary_key=True)
    listing_id = db.Column(db.Integer, db.ForeignKey("listings.id"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    listing = db.relationship("Listing")
    sender = db.relationship("User", foreign_keys=[sender_id])
    recipient = db.relationship("User", foreign_keys=[recipient_id])


class Report(db.Model):
    __tablename__ = "reports"
    id = db.Column(db.Integer, primary_key=True)
    listing_id = db.Column(db.Integer, db.ForeignKey("listings.id"), nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reason = db.Column(db.String(1000), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="open")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    listing = db.relationship("Listing")
    reporter = db.relationship("User")


def initialize_database():
    # Creates any missing tables. If database/database.sql was already run
    # (the normal setup for MySQL/RDS), the existing tables are left alone.
    db.create_all()


# ---------------------------------------------------------------- helpers

def current_user():
    user_id = session.get("user_id")
    return db.session.get(User, user_id) if user_id is not None else None


def parse_id(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def safe_next(target):
    """Only allow redirects back to pages on this site."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


def login_required_page():
    """Return (user, None) if logged in, else (None, redirect response)."""
    user = current_user()
    if user is None:
        flash("Please log in to continue.")
        return None, redirect(url_for("login", next=request.full_path.rstrip("?")))
    return user, None


def admin_required_page():
    user, redirect_response = login_required_page()
    if redirect_response:
        return None, redirect_response
    if user.role != "admin":
        abort(403)
    return user, None


@app.context_processor
def inject_globals():
    user = current_user()
    unread = (
        Message.query.filter_by(recipient_id=user.id, is_read=False).count() if user else 0
    )
    return {"user": user, "unread": unread, "csrf_token": csrf_token, "categories": CATEGORIES}


@app.before_request
def check_csrf():
    # api.php (Jamar's JS frontend) checks its own token in the X-CSRF-Token header.
    if request.method == "POST" and not request.path.endswith("/api.php"):
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            abort(400)


# ---------------------------------------------------------------- pages

@app.route("/")
def home():
    recent = (
        Listing.query.filter_by(status="active").order_by(Listing.created_at.desc()).limit(3).all()
    )
    return render_template("home.html", recent=recent)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not email or not password:
            flash("Email and password are required.")
        elif len(name) > 100 or len(email) > 190 or len(password) > 1024:
            flash("One or more fields are too long.")
        elif User.query.filter_by(email=email).first():
            flash("That email is already registered.")
        else:
            db.session.add(
                User(
                    name=name or email.split("@", 1)[0],
                    email=email,
                    password_hash=generate_password_hash(password),
                )
            )
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That email is already registered.")
            else:
                flash("Account created. Please log in.")
                return redirect(url_for("login", next=request.args.get("next")))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first() if email else None
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            session.clear()
            session["user_id"] = user.id
            flash(f"Welcome back, {user.display_name.split(' ')[0]}!")
            return redirect(safe_next(request.args.get("next")) or url_for("browse"))
        flash("Wrong email or password.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.")
    return redirect(url_for("home"))


@app.route("/browse")
def browse():
    query = Listing.query.filter(Listing.status == "active")
    search = request.args.get("search", "").strip()
    listing_type = request.args.get("type", "").strip()
    category = request.args.get("category", "").strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Listing.title.ilike(pattern),
                Listing.category.ilike(pattern),
                Listing.location.ilike(pattern),
                Listing.description.ilike(pattern),
            )
        )
    if listing_type in {"lost", "found"}:
        query = query.filter(Listing.type == listing_type)
    if category:
        query = query.filter(Listing.category == category)
    listings = query.order_by(Listing.created_at.desc()).all()
    return render_template(
        "browse.html",
        listings=listings,
        search=search,
        selected_type=listing_type,
        selected_category=category,
    )


@app.route("/item/<int:listing_id>")
def item_detail(listing_id):
    item = db.session.get(Listing, listing_id)
    if item is None or item.status != "active":
        abort(404)
    return render_template("item.html", item=item)


@app.route("/report", methods=["GET", "POST"])
def report():
    """Post a new lost or found item."""
    user, redirect_response = login_required_page()
    if redirect_response:
        return redirect_response
    if request.method == "POST":
        listing_type = request.form.get("type", "").strip()
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        item_date_value = request.form.get("item_date", "").strip()
        error = None
        item_date = None
        if listing_type not in {"lost", "found"}:
            error = "Choose whether the item was lost or found."
        elif not all((title, category, description, location)):
            error = "Title, category, description, and location are required."
        elif category not in CATEGORIES:
            error = "Choose a category from the list."
        elif len(title) > 140 or len(location) > 180:
            error = "One or more fields are too long."
        else:
            try:
                item_date = date.fromisoformat(item_date_value) if item_date_value else None
            except ValueError:
                error = "Enter a valid date."
        if error:
            flash(error)
        else:
            listing = Listing(
                user_id=user.id,
                type=listing_type,
                title=title,
                category=category,
                description=description,
                location=location,
                item_date=item_date,
            )
            db.session.add(listing)
            db.session.commit()
            flash("Listing posted.")
            return redirect(url_for("item_detail", listing_id=listing.id))
    return render_template("report.html")


@app.route("/contact", methods=["POST"])
def contact():
    user, redirect_response = login_required_page()
    if redirect_response:
        return redirect_response
    listing_id = parse_id(request.form.get("listing_id"))
    message_text = request.form.get("message", "").strip()
    listing = db.session.get(Listing, listing_id) if listing_id else None
    if listing is None or listing.status != "active":
        abort(404)
    if listing.user_id == user.id:
        flash("You cannot message yourself about your own listing.")
    elif not message_text:
        flash("Enter a message.")
    else:
        db.session.add(
            Message(
                listing_id=listing.id,
                sender_id=user.id,
                recipient_id=listing.user_id,
                message=message_text,
            )
        )
        db.session.commit()
        flash("Message sent. Replies will show up in Messages.")
    return redirect(url_for("item_detail", listing_id=listing.id))


@app.route("/messages")
def messages():
    """Inbox: conversations grouped by listing + the other person."""
    user, redirect_response = login_required_page()
    if redirect_response:
        return redirect_response
    rows = (
        Message.query.filter(or_(Message.sender_id == user.id, Message.recipient_id == user.id))
        .order_by(Message.created_at.asc())
        .all()
    )
    threads = {}
    for m in rows:
        other = m.recipient if m.sender_id == user.id else m.sender
        key = (m.listing_id, other.id)
        thread = threads.setdefault(key, {"listing": m.listing, "other": other, "messages": [], "unread": 0})
        thread["messages"].append(m)
        if m.recipient_id == user.id and not m.is_read:
            thread["unread"] += 1
    conversations = sorted(threads.values(), key=lambda t: t["messages"][-1].created_at, reverse=True)
    page = render_template("messages.html", conversations=conversations)
    # Opening the inbox marks everything sent to you as read.
    Message.query.filter_by(recipient_id=user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return page


@app.route("/messages/reply", methods=["POST"])
def reply_message():
    user, redirect_response = login_required_page()
    if redirect_response:
        return redirect_response
    listing_id = parse_id(request.form.get("listing_id"))
    other_id = parse_id(request.form.get("to"))
    text_body = request.form.get("message", "").strip()
    # Only allow replies inside a conversation that already exists.
    existing = Message.query.filter(
        Message.listing_id == listing_id,
        or_(
            (Message.sender_id == user.id) & (Message.recipient_id == other_id),
            (Message.sender_id == other_id) & (Message.recipient_id == user.id),
        ),
    ).first()
    if existing is None:
        abort(404)
    if not text_body:
        flash("Enter a message.")
    else:
        db.session.add(
            Message(listing_id=listing_id, sender_id=user.id, recipient_id=other_id, message=text_body)
        )
        db.session.commit()
        flash("Reply sent.")
    return redirect(url_for("messages"))


@app.route("/item/<int:listing_id>/flag", methods=["POST"])
def flag_listing(listing_id):
    """Report a listing as offensive or inappropriate."""
    user, redirect_response = login_required_page()
    if redirect_response:
        return redirect_response
    listing = db.session.get(Listing, listing_id)
    if listing is None or listing.status != "active":
        abort(404)
    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("Enter a reason for the report.")
    elif len(reason) > 1000:
        flash("The report reason is too long.")
    else:
        db.session.add(Report(listing_id=listing.id, reporter_id=user.id, reason=reason))
        db.session.commit()
        flash("Report submitted.")
    return redirect(url_for("item_detail", listing_id=listing.id))


# ---------------------------------------------------------------- admin

@app.route("/admin")
def admin():
    user, redirect_response = admin_required_page()
    if redirect_response:
        return redirect_response
    reports = Report.query.filter_by(status="open").order_by(Report.created_at.asc()).all()
    listings = Listing.query.order_by(Listing.created_at.desc()).all()
    return render_template("admin.html", reports=reports, listings=listings)


@app.route("/admin/reports/<int:report_id>", methods=["POST"])
def admin_resolve(report_id):
    user, redirect_response = admin_required_page()
    if redirect_response:
        return redirect_response
    decision = request.form.get("decision")
    report_row = db.session.get(Report, report_id)
    if decision not in {"keep", "remove"} or report_row is None or report_row.status != "open":
        abort(404)
    report_row.status = "resolved"
    report_row.listing.status = "removed" if decision == "remove" else "active"
    db.session.commit()
    flash("Listing removed." if decision == "remove" else "Listing kept.")
    return redirect(url_for("admin"))


@app.route("/admin/delete/<int:listing_id>", methods=["POST"])
def admin_delete(listing_id):
    user, redirect_response = admin_required_page()
    if redirect_response:
        return redirect_response
    listing = db.session.get(Listing, listing_id)
    if listing is None:
        abort(404)
    listing.status = "removed"
    db.session.commit()
    flash("Listing removed.")
    return redirect(url_for("admin"))


# ---------------------------------------------------------------- JSON API
# Used by Jamar's app.js (frontend/static/jamar/app.js), which calls api.php?action=...

def public_user(user):
    return {
        "id": user.id,
        "name": user.name or user.email.split("@", 1)[0],
        "email": user.email,
        "role": user.role,
    }



def api_error(message, status=400):
    return jsonify(ok=False, error=message), status


def require_user():
    user = current_user()
    if user is None:
        return None, api_error("Please log in to continue.", 401)
    return user, None



def api_action(action):
    if request.method == "GET" and action == "csrf":
        token = session.setdefault("csrf_token", secrets.token_urlsafe(32))
        user = current_user()
        return jsonify(ok=True, csrf=token, user=public_user(user) if user else None)

    if request.method == "GET" and action == "listings":
        query = Listing.query.join(User).filter(Listing.status == "active")
        search = request.args.get("q", "").strip()
        listing_type = request.args.get("type", "").strip()
        category = request.args.get("category", "").strip()
        if search:
            pattern = f"%{search}%"
            query = query.filter(
                or_(
                    Listing.title.ilike(pattern),
                    Listing.description.ilike(pattern),
                    Listing.location.ilike(pattern),
                )
            )
        if listing_type in {"lost", "found"}:
            query = query.filter(Listing.type == listing_type)
        if category:
            query = query.filter(Listing.category == category)
        listings = query.order_by(Listing.created_at.desc()).all()
        return jsonify(
            ok=True,
            listings=[
                {
                    "id": listing.id,
                    "type": listing.type,
                    "title": listing.title,
                    "category": listing.category,
                    "description": listing.description,
                    "location": listing.location,
                    "item_date": listing.item_date.isoformat() if listing.item_date else None,
                    "poster_name": listing.user.name or listing.user.email.split("@", 1)[0],
                }
                for listing in listings
            ],
        )

    if request.method == "GET" and action == "admin-reports":
        user, error = require_user()
        if error:
            return error
        if user.role != "admin":
            return api_error("Administrator access is required.", 403)
        reports = Report.query.filter_by(status="open").order_by(Report.created_at.asc()).all()
        return jsonify(
            ok=True,
            reports=[
                {
                    "report_id": report.id,
                    "listing_id": report.listing_id,
                    "title": report.listing.title,
                    "type": report.listing.type,
                    "reason": report.reason,
                    "reporter_name": report.reporter.name
                    or report.reporter.email.split("@", 1)[0],
                    "reported_at": report.created_at.strftime("%b %d, %Y"),
                }
                for report in reports
            ],
        )

    if request.method != "POST":
        return api_error("Unknown action.", 404)

    expected_token = session.get("csrf_token", "")
    supplied_token = request.headers.get("X-CSRF-Token", "")
    if not expected_token or not hmac.compare_digest(expected_token, supplied_token):
        return api_error("Your session token is invalid. Refresh the page and try again.", 403)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return api_error("A JSON request body is required.", 400)

    if action == "register":
        name = str(payload.get("name", "")).strip()
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        if not email or not password:
            return api_error("Email and password are required.")
        if len(name) > 100 or len(email) > 190 or len(password) > 1024:
            return api_error("One or more fields are too long.")
        name = name or email.split("@", 1)[0]
        if User.query.filter_by(email=email).first():
            return api_error("That email is already registered.", 409)
        user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password),
            role="user",
        )
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return api_error("That email is already registered.", 409)
        session.clear()
        session["user_id"] = user.id
        session["csrf_token"] = secrets.token_urlsafe(32)
        return jsonify(
            ok=True,
            message="Your account is ready.",
            user=public_user(user),
            csrf=session["csrf_token"],
        )

    if action == "login":
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        user = User.query.filter_by(email=email).first() if email else None
        if user is None or not check_password_hash(user.password_hash, password):
            return api_error("Wrong email or password", 401)
        session.clear()
        session["user_id"] = user.id
        session["csrf_token"] = secrets.token_urlsafe(32)
        return jsonify(ok=True, user=public_user(user), csrf=session["csrf_token"])

    user, error = require_user()
    if error:
        return error

    if action == "logout":
        session.clear()
        return jsonify(ok=True)

    if action == "create-listing":
        listing_type = str(payload.get("type", "")).strip()
        title = str(payload.get("title", "")).strip()
        category = str(payload.get("category", "")).strip()
        description = str(payload.get("description", "")).strip()
        location = str(payload.get("location", "")).strip()
        item_date_value = str(payload.get("item_date", "")).strip()
        if listing_type not in {"lost", "found"}:
            return api_error("Choose whether the item was lost or found.")
        if not all((title, category, description, location)):
            return api_error("Title, category, description, and location are required.")
        if len(title) > 140 or len(category) > 80 or len(location) > 180:
            return api_error("One or more listing fields are too long.")
        try:
            item_date = date.fromisoformat(item_date_value) if item_date_value else None
        except ValueError:
            return api_error("Enter a valid item date.")
        listing = Listing(
            user_id=user.id,
            type=listing_type,
            title=title,
            category=category,
            description=description,
            location=location,
            item_date=item_date,
        )
        db.session.add(listing)
        db.session.commit()
        return jsonify(ok=True, message="Listing posted.", listing_id=listing.id)

    if action == "contact":
        listing_id = parse_id(payload.get("listing_id"))
        message_text = str(payload.get("message", "")).strip()
        listing = db.session.get(Listing, listing_id) if listing_id else None
        if listing is None or listing.status != "active":
            return api_error("That listing is no longer available.", 404)
        if listing.user_id == user.id:
            return api_error("You cannot message yourself about your listing.")
        if not message_text:
            return api_error("Enter a message.")
        message = Message(
            listing_id=listing.id,
            sender_id=user.id,
            recipient_id=listing.user_id,
            message=message_text,
        )
        db.session.add(message)
        db.session.commit()
        return jsonify(ok=True, message="Message sent.")

    if action == "report":
        listing_id = parse_id(payload.get("listing_id"))
        reason = str(payload.get("reason", "")).strip()
        listing = db.session.get(Listing, listing_id) if listing_id else None
        if listing is None or listing.status != "active":
            return api_error("That listing is no longer available.", 404)
        if not reason:
            return api_error("Enter a reason for the report.")
        if len(reason) > 1000:
            return api_error("The report reason is too long.")
        db.session.add(Report(listing_id=listing.id, reporter_id=user.id, reason=reason))
        db.session.commit()
        return jsonify(ok=True, message="Report submitted.")

    if action == "admin-resolve":
        if user.role != "admin":
            return api_error("Administrator access is required.", 403)
        report_id = parse_id(payload.get("report_id"))
        listing_id = parse_id(payload.get("listing_id"))
        decision = payload.get("decision")
        report = db.session.get(Report, report_id) if report_id else None
        if (
            decision not in {"keep", "remove"}
            or report is None
            or report.status != "open"
            or report.listing_id != listing_id
        ):
            return api_error("That report could not be resolved.", 404)
        report.status = "resolved"
        report.listing.status = "removed" if decision == "remove" else "active"
        db.session.commit()
        return jsonify(
            ok=True,
            message="Listing removed." if decision == "remove" else "Listing kept.",
        )

    return api_error("Unknown action.", 404)


@app.route("/api.php", methods=["GET", "POST"])
def api():
    return api_action(request.args.get("action", ""))



# ---------------------------------------------------------------- CLI

@app.cli.command("make-admin")
@click.argument("email")
def make_admin(email):
    """Give an existing account admin access: flask --app main make-admin EMAIL"""
    target = User.query.filter_by(email=email.strip().lower()).first()
    if target is None:
        click.echo(f"No account with email {email}. Register on the site first.")
        return
    target.role = "admin"
    db.session.commit()
    click.echo(f"{target.email} is now an admin.")


with app.app_context():
    initialize_database()


if __name__ == "__main__":
    app.run(debug=True)
