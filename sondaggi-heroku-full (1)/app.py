import os, hashlib, argparse, datetime
from urllib.parse import urlparse
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy

# --- Config ---
def make_app():
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

    db_url = os.environ.get("DATABASE_URL", "sqlite:///local.db")
    # Heroku può dare una URL in formato postgres:// che SQLAlchemy preferisce come postgresql://
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    app.config["SQLALCHEMY_DATABASE_URI"] = db_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    with app.app_context():
        if os.environ.get("INIT_CREATE_ALL", "").lower() in ("1", "true", "yes"):
            db.create_all()

    register_routes(app)
    return app

db = SQLAlchemy()

# --- Modelli ---
class Survey(db.Model):
    __tablename__ = "surveys"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    options = db.relationship("Option", backref="survey", cascade="all, delete-orphan")
    votes = db.relationship("Vote", backref="survey", cascade="all, delete-orphan")

class Option(db.Model):
    __tablename__ = "options"
    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(db.Integer, db.ForeignKey("surveys.id"), nullable=False)
    text = db.Column(db.String(200), nullable=False)
    votes_count = db.Column(db.Integer, default=0)

class Vote(db.Model):
    __tablename__ = "votes"
    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(db.Integer, db.ForeignKey("surveys.id"), nullable=False)
    voter_hash = db.Column(db.String(64), index=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

# --- Utility ---
def voter_fingerprint(secret_key: str, ip: str, ua: str, survey_id: int) -> str:
    raw = f"{secret_key}|{ip}|{ua}|{survey_id}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

# --- Rotte ---
def register_routes(app: Flask):
    @app.route("/")
    def index():
        surveys = Survey.query.order_by(Survey.created_at.desc()).all()
        return render_template("index.html", surveys=surveys)

    @app.route("/new", methods=["GET", "POST"])
    def create_survey():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            desc = request.form.get("description", "").strip()
            options_raw = request.form.get("options", "").strip()
            options_list = [o.strip() for o in options_raw.split("\n") if o.strip()]

            if not title or len(options_list) < 2:
                flash("Titolo e almeno due opzioni sono obbligatori.", "error")
                return render_template("create_survey.html")

            s = Survey(title=title, description=desc)
            db.session.add(s)
            db.session.flush()
            for o in options_list:
                db.session.add(Option(survey_id=s.id, text=o))
            db.session.commit()
            flash("Sondaggio creato!", "success")
            return redirect(url_for("survey_detail", survey_id=s.id))

        return render_template("create_survey.html")

    @app.route("/survey/<int:survey_id>", methods=["GET"])
    def survey_detail(survey_id):
        s = Survey.query.get_or_404(survey_id)
        return render_template("survey_detail.html", survey=s)

    @app.route("/survey/<int:survey_id>/vote", methods=["POST"])
    def vote(survey_id):
        s = Survey.query.get_or_404(survey_id)
        option_id = request.form.get("option")
        if not option_id:
            flash("Seleziona un'opzione.", "error")
            return redirect(url_for("survey_detail", survey_id=survey_id))

        ip = request.headers.get("X-Forwarded-For", request.remote_addr or "0.0.0.0").split(",")[0].strip()
        ua = request.headers.get("User-Agent", "unknown")
        vhash = voter_fingerprint(app.secret_key, ip, ua, s.id)

        existing = Vote.query.filter_by(survey_id=s.id, voter_hash=vhash).first()
        if existing:
            flash("Hai già votato questo sondaggio.", "error")
            return redirect(url_for("results", survey_id=survey_id))

        opt = Option.query.filter_by(id=option_id, survey_id=s.id).first()
        if not opt:
            abort(400, "Opzione non valida.")

        opt.votes_count += 1
        db.session.add(Vote(survey_id=s.id, voter_hash=vhash))
        db.session.commit()
        return redirect(url_for("results", survey_id=survey_id))

    @app.route("/survey/<int:survey_id>/results")
    def results(survey_id):
        s = Survey.query.get_or_404(survey_id)
        total = sum(o.votes_count for o in s.options) or 1
        perc = [(o, round(100 * o.votes_count / total, 1)) for o in s.options]
        return render_template("results.html", survey=s, breakdown=perc, total=total)

# --- CLI init-db ---
def init_db():
    app = make_app()
    with app.app_context():
        db.create_all()
        print("Database inizializzato.")

app = make_app()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?", default="run")
    args = parser.parse_args()
    if args.command == "init-db":
        init_db()
    else:
        app.run(debug=True)
