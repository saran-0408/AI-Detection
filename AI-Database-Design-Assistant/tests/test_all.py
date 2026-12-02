import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
from app import create_app
from modules import nlp_engine as nlp, schema as sc

REQ = ("Create a college management database with students, teachers, courses, and departments. "
       "Each student can enroll in multiple courses, and each teacher can teach multiple courses. "
       "Each department has many teachers and offers multiple courses. Store student names, emails, "
       "phone numbers, course names, course codes, teacher names, and department names.")


@pytest.fixture
def parsed(): return nlp.analyze(REQ)
@pytest.fixture
def client(tmp_path): return create_app("sqlite://", str(tmp_path)).test_client()


def test_entities(parsed): assert set(parsed["entities"]) == {"student", "teacher", "course", "department"}
def test_attributes(parsed):
    a = parsed["attributes"]; assert {"student_name", "email", "phone"} <= set(a["student"]); assert "course_code" in a["course"]
def test_relationships(parsed):
    r = {(x["a"], x["b"]): x["type"] for x in parsed["relations"]}
    assert r[("student", "course")] == "M:N" and r[("teacher", "course")] == "M:N"
    assert r[("department", "teacher")] == "1:N" and r[("department", "course")] == "1:N"
def test_junction_and_fk(parsed):
    s = sc.build_schema(parsed); t = {x["name"]: x for x in s["tables"]}
    assert "Enrollment" in t and any(c["fk"] == "Course.course_id" for c in t["Enrollment"]["columns"])
    assert any(c["name"] == "department_id" and c["fk"] for c in t["Teacher"]["columns"])
def test_sql_valid_and_ordered(parsed):
    s = sc.build_schema(parsed)
    for d in ("sqlite", "mysql", "postgres"):
        sql = sc.to_sql(s, d); assert not sc.validate(sql, d)
    sql = sc.to_sql(s); assert sql.index("CREATE TABLE Department") < sql.index("CREATE TABLE Teacher")
def test_normalization_detects_problem(parsed):
    s = sc.build_schema(parsed); assert sc.normalize(s)["level"] == "3NF"
    next(t for t in s["tables"] if t["name"] == "Teacher")["columns"].append(sc.col("department_name"))
    assert sc.normalize(s)["level"] == "2NF"
def test_query(parsed):
    sql, _ = sc.make_query(sc.build_schema(parsed), "Get all students enrolled in the Java course")
    assert "JOIN" in sql and "'Java'" in sql
def test_routes_and_export(client):
    assert client.get("/").status_code == 200
    assert client.post("/api/analyze", json={"requirements": "hi"}).status_code == 400
    r = client.post("/api/analyze", json={"name": "College", "requirements": REQ}); assert r.status_code == 201
    pid = r.get_json()["project"]["id"]
    assert client.get("/api/stats").get_json()["projects"] == 1
    bad = r.get_json()["schema"]; bad["tables"][0]["columns"][0]["fk"] = "Nope.x"
    assert client.post("/api/schema/update", json={"project_id": pid, "schema": bad}).status_code == 422
    e = client.get(f"/api/export/{pid}?fmt=sql&dialect=mysql"); assert e.status_code == 200 and b"CREATE TABLE" in e.data
    assert client.delete(f"/api/projects/{pid}").status_code == 200 and client.get(f"/api/projects/{pid}").status_code == 404
