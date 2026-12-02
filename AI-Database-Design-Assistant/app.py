import json, os
from flask import Flask, request, jsonify, render_template, send_file
from werkzeug.utils import secure_filename
from database import db, Project
from modules import nlp_engine as nlp, schema as sc

DIALECTS = ("sqlite", "mysql", "postgres")


def create_app(db_uri="sqlite:///app.db", export_dir="exports"):
    app = Flask(__name__)
    app.config.update(SQLALCHEMY_DATABASE_URI=db_uri, EXPORT_DIR=export_dir)
    os.makedirs(export_dir, exist_ok=True)
    db.init_app(app)
    with app.app_context(): db.create_all()

    def err(msg, code=400): return jsonify(error=msg), code

    def dia(): 
        d = request.values.get("dialect") or (request.get_json(silent=True) or {}).get("dialect") or "sqlite"
        return d if d in DIALECTS else "sqlite"

    def full(p, d="sqlite"):
        s = json.loads(p.schema); sql = sc.to_sql(s, d)
        return dict(project=p.to_dict(), schema=s, sql=sql, sql_errors=sc.validate(sql, d), mermaid=sc.mermaid(s),
                    normalization=sc.normalize(s), indexes=sc.indexes(s), relationships=sc.relationships(s), tips=sc.tips(s))

    @app.errorhandler(404)
    def nf(e): return err("Not found", 404)

    @app.errorhandler(Exception)
    def boom(e):
        if hasattr(e, "code") and e.code: return err(getattr(e, "description", str(e)), e.code)
        return err(f"Server error: {e}", 500)

    @app.get("/")
    def home(): return render_template("index.html")

    for page in ("analysis", "entities", "relationships", "normalization", "sql-generator", "er-diagram", "export"):
        app.add_url_rule(f"/{page}", f"page_{page}", home)

    @app.get("/api/stats")
    def stats():
        ps = Project.query.all()
        return jsonify(projects=len(ps), tables=sum(len(json.loads(p.schema).get("tables", [])) for p in ps),
                       analyzed=len(ps), exports=sum(p.exports or 0 for p in ps),
                       recent=[p.to_dict() for p in sorted(ps, key=lambda x: x.created, reverse=True)[:5]])

    @app.post("/api/analyze")
    def analyze():
        j = request.get_json(silent=True) or {}
        text, name = (j.get("requirements") or "").strip(), (j.get("name") or "").strip() or "Untitled project"
        if len(text) < 15: return err("Please enter at least a sentence of requirements.")
        if len(text) > 5000: return err("Requirements too long (max 5000 characters).")
        try: parsed = nlp.analyze(text)
        except ValueError as e: return err(str(e), 422)
        p = Project(name=name[:100], requirements=text, schema=json.dumps(sc.build_schema(parsed)))
        db.session.add(p); db.session.commit()
        return jsonify(full(p, dia()) | dict(parsed=parsed)), 201

    @app.route("/api/projects", methods=["GET", "POST"])
    def projects():
        if request.method == "GET": return jsonify([p.to_dict() for p in Project.query.order_by(Project.created.desc())])
        j = request.get_json(silent=True) or {}
        if not (j.get("name") or "").strip(): return err("Project name is required.")
        p = Project(name=j["name"].strip()[:100], requirements=j.get("requirements", ""), schema=json.dumps(j.get("schema") or {"tables": []}))
        db.session.add(p); db.session.commit()
        return jsonify(p.to_dict()), 201

    @app.route("/api/projects/<int:pid>", methods=["GET", "DELETE"])
    def project(pid):
        p = db.session.get(Project, pid)
        if not p: return err("Project not found", 404)
        if request.method == "DELETE":
            db.session.delete(p); db.session.commit(); return jsonify(deleted=pid)
        return jsonify(full(p, dia()))

    @app.post("/api/schema/update")
    def update():
        j = request.get_json(silent=True) or {}
        p = db.session.get(Project, j.get("project_id") or 0)
        if not p: return err("Project not found", 404)
        errs = sc.check(j.get("schema") or {})
        if errs: return jsonify(error="Schema validation failed", details=errs), 422
        p.schema = json.dumps(j["schema"]); db.session.commit()
        return jsonify(full(p, dia()))

    @app.post("/api/generate-sql")
    def gen():
        j = request.get_json(silent=True) or {}
        p = db.session.get(Project, j.get("project_id") or 0)
        if not p: return err("Project not found", 404)
        s = json.loads(p.schema)
        if not j.get("request"): return jsonify(sql=sc.to_sql(s, dia()), explanation="Full schema DDL.")
        try: sql, exp = sc.make_query(s, j["request"])
        except ValueError as e: return err(str(e), 422)
        return jsonify(sql=sql, explanation=exp)

    @app.get("/api/export/<int:pid>")
    def export(pid):
        p = db.session.get(Project, pid)
        if not p: return err("Project not found", 404)
        fmt, d = request.args.get("fmt", "sql"), dia()
        if fmt not in ("sql", "json"): return err("fmt must be sql or json")
        body = sc.to_sql(json.loads(p.schema), d) + "\n" if fmt == "sql" else json.dumps(json.loads(p.schema), indent=2)
        fname = secure_filename(f"{p.name}_{d}.{fmt}") or f"project_{pid}.{fmt}"
        path = os.path.abspath(os.path.join(app.config["EXPORT_DIR"], fname))
        open(path, "w", encoding="utf-8").write(body)
        p.exports = (p.exports or 0) + 1; db.session.commit()
        return send_file(path, as_attachment=True, download_name=fname)

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
