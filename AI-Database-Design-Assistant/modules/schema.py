"""Schema building, SQL generation/validation, normalization, indexes, ER diagram, query generation."""
import re
from collections import deque
import sqlglot


def N(e): return "".join(w.capitalize() for w in e.split("_"))


def type_for(c):
    c = c.lower()
    if c.endswith("_id") or c in ("id", "credits", "age", "year", "quantity"): return "INTEGER"
    if "email" in c: return "VARCHAR(150)"
    if any(k in c for k in ("price", "amount", "fee", "salary", "cost")): return "DECIMAL(10,2)"
    if c.startswith(("is_", "has_")): return "BOOLEAN"
    if c.endswith(("_at", "timestamp")): return "TIMESTAMP"
    if c.endswith("date") or "birth" in c: return "DATE"
    if any(k in c for k in ("description", "address", "comment", "notes")): return "TEXT"
    if "phone" in c: return "VARCHAR(20)"
    if c.endswith("code"): return "VARCHAR(20)"
    if any(k in c for k in ("gpa", "rating", "percent")): return "FLOAT"
    return "VARCHAR(100)"


def col(n, pk=False, nn=False, unique=False, fk=None):
    return dict(name=n, type=type_for(n), pk=pk, nn=nn or pk, unique=unique, fk=fk)


def build_schema(p):
    T, uniq = {}, {}
    for e in p["entities"]:
        cols = [col(f"{e}_id", pk=True)]
        for a in p["attributes"].get(e, []):
            if a != f"{e}_id": cols.append(col(a, nn=a.endswith("_name"), unique=("email" in a or a.endswith("_code"))))
        if len(cols) == 1: cols.append(col(f"{e}_name", nn=True))
        T[e] = cols
    for r in p["relations"]:
        a, b = r["a"], r["b"]
        if a not in T or b not in T: continue
        if r["type"] in ("1:N", "1:1"):
            if not any(c["name"] == f"{a}_id" for c in T[b]):
                T[b].append(col(f"{a}_id", unique=r["type"] == "1:1", fk=f"{N(a)}.{a}_id"))
        else:
            j = r["junction"]
            T[j] = [col(f"{j}_id", pk=True), col(f"{a}_id", nn=True, fk=f"{N(a)}.{a}_id"),
                    col(f"{b}_id", nn=True, fk=f"{N(b)}.{b}_id")]
            if j == "enrollment": T[j].append(col("enrollment_date"))
            uniq[j] = [[f"{a}_id", f"{b}_id"]]
    return dict(tables=[dict(name=N(e), columns=c, uniques=uniq.get(e, [])) for e, c in T.items()])


def check(s):
    errs, names = [], [t["name"] for t in s.get("tables", [])]
    if not names: return ["Schema has no tables."]
    ident = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
    if len(set(n.lower() for n in names)) != len(names): errs.append("Duplicate table names.")
    for t in s["tables"]:
        if not ident.match(t["name"]): errs.append(f"Invalid table name: {t['name']}")
        cn = [c["name"] for c in t["columns"]]
        if not cn: errs.append(f"{t['name']} has no columns.")
        if len(set(cn)) != len(cn): errs.append(f"{t['name']} has duplicate columns.")
        if not any(c["pk"] for c in t["columns"]): errs.append(f"{t['name']} has no primary key.")
        for c in t["columns"]:
            if not ident.match(c["name"]): errs.append(f"Invalid column name: {t['name']}.{c['name']}")
            if c.get("fk"):
                tt, _, cc = c["fk"].partition(".")
                ok = any(x["name"] == tt and any(y["name"] == cc for y in x["columns"]) for x in s["tables"])
                if not ok: errs.append(f"{t['name']}.{c['name']} references missing {c['fk']}.")
    return errs


def order(tables):
    deps = {t["name"]: {c["fk"].split(".")[0] for c in t["columns"] if c.get("fk")} - {t["name"]} for t in tables}
    out, done = [], set()
    while len(out) < len(tables):
        ready = [t for t in tables if t not in out and deps[t["name"]] <= done]
        if not ready: ready = [t for t in tables if t not in out][:1]  # circular FK: break the cycle
        for t in ready: out.append(t); done.add(t["name"])
    return out


def to_sql(s, dialect="sqlite"):
    stmts = []
    for t in order(s["tables"]):
        pks = [c["name"] for c in t["columns"] if c["pk"]]
        lines = []
        for c in t["columns"]:
            ty = c["type"]
            if c["pk"] and len(pks) == 1 and ty.upper() == "INTEGER":
                ty = {"mysql": "INTEGER AUTO_INCREMENT", "postgres": "SERIAL"}.get(dialect, "INTEGER")
                line = f"{c['name']} {ty} PRIMARY KEY"
            else:
                line = f"{c['name']} {ty}"
                if c["nn"] and not c["pk"]: line += " NOT NULL"
            if c["unique"] and not c["pk"]: line += " UNIQUE"
            if re.search(r"(credits|price|amount|fee|salary|quantity|age)$", c["name"]) and not c.get("fk") and "(" not in ty and ty != "VARCHAR(100)" or c["name"] in ("credits", "price", "quantity"):
                line += f" CHECK ({c['name']} >= 0)"
            lines.append(line)
        if len(pks) > 1: lines.append(f"PRIMARY KEY ({', '.join(pks)})")
        for u in t.get("uniques", []): lines.append(f"UNIQUE ({', '.join(u)})")
        for c in t["columns"]:
            if c.get("fk"):
                tt, _, cc = c["fk"].partition(".")
                lines.append(f"FOREIGN KEY ({c['name']}) REFERENCES {tt}({cc})")
        stmts.append(f"CREATE TABLE {t['name']} (\n    " + ",\n    ".join(lines) + "\n);")
    return "\n\n".join(stmts)


def validate(sql, dialect="sqlite"):
    try:
        sqlglot.parse(sql, read={"postgres": "postgres", "mysql": "mysql"}.get(dialect, "sqlite"))
        return []
    except Exception as e:
        return [str(e)]


def relationships(s):
    out = []
    for t in s["tables"]:
        fks = [c for c in t["columns"] if c.get("fk")]
        nonkey = [c for c in t["columns"] if not c["pk"] and not c.get("fk")]
        if len(fks) >= 2 and len(nonkey) <= 1 and (t.get("uniques") or len(fks) == 2):
            a, b = fks[0]["fk"].split(".")[0], fks[1]["fk"].split(".")[0]
            out.append(dict(from_=a, to=b, type="M:N", via=t["name"]))
            continue
        for c in fks:
            out.append(dict(from_=c["fk"].split(".")[0], to=t["name"], type="1:1" if c["unique"] else "1:N", via=c["name"]))
    return out


def normalize(s):
    p1, p2, p3 = [], [], []
    for t in s["tables"]:
        cols = t["columns"]; names = [c["name"] for c in cols]
        fkt = {c["fk"].split(".")[0].lower(): c["name"] for c in cols if c.get("fk")}
        composite = sum(c["pk"] for c in cols) > 1 or bool(t.get("uniques"))
        for n in names:
            if re.search(r"[a-z]\d+$", n) or n.endswith(("_list", "_ids", "_csv")):
                p1.append(f"{t['name']}.{n}: looks like a repeating group / multi-valued column; move values into a child table.")
        for c in cols:
            if c["pk"] or c.get("fk"): continue
            pre = c["name"].split("_")[0]
            if pre in fkt:
                (p2 if composite else p3).append(
                    f"{t['name']}.{c['name']} describes {N(pre)} (via {fkt[pre]}), not {t['name']}; "
                    f"move it to {N(pre)}." + (" (partial dependency on part of the key)" if composite else " (transitive dependency)"))
    level = "Below 1NF" if p1 else "1NF" if p2 else "2NF" if p3 else "3NF"
    return dict(level=level, nf1=p1, nf2=p2, nf3=p3,
                note="Rule-based on column names and keys only. True functional dependencies are not known, so this "
                     "detects likely 1NF/2NF/3NF violations, not all of them; confirm with your domain rules.",
                example=[dict(before=x.split(" describes")[0], after="Moved to its parent table; keep only the foreign key here.") for x in (p2 + p3)[:3]])


def indexes(s):
    out = []
    for t in s["tables"]:
        for c in t["columns"]:
            n, why = c["name"], None
            if c["pk"] or c["unique"] and not c.get("fk"): continue
            if c.get("fk"): why = "Foreign key: speeds up JOINs and cascading checks."
            elif n.endswith("_name") or n.endswith("_code"): why = "Likely used in WHERE/ORDER BY searches."
            elif n.endswith("date"): why = "Date columns are commonly range-filtered."
            if why: out.append(dict(table=t["name"], column=n, reason=why, sql=f"CREATE INDEX idx_{t['name'].lower()}_{n} ON {t['name']}({n});"))
    return out


def tips(s):
    t = []
    for x in s["tables"]:
        if len(x["columns"]) > 12: t.append(f"{x['name']} has {len(x['columns'])} columns; consider splitting it.")
        for c in x["columns"]:
            if c["type"] == "TEXT" and c["unique"]: t.append(f"{x['name']}.{c['name']}: UNIQUE on TEXT is slow; use VARCHAR.")
    nfk = len(indexes(s))
    t.append(f"{nfk} index(es) recommended out of {sum(len(x['columns']) for x in s['tables'])} columns; indexing every column would slow writes.")
    if any(len(x.get("uniques", [])) for x in s["tables"]): t.append("Junction tables use a composite UNIQUE to prevent duplicate pairs.")
    return t


def mermaid(s):
    L = ["erDiagram"]
    for t in s["tables"]:
        L.append(f"  {t['name']} {{")
        for c in t["columns"]:
            k = ", ".join(x for x, f in (("PK", c["pk"]), ("FK", c.get("fk"))) if f)
            L.append(f"    {re.sub(r'[(].*[)]', '', c['type'])} {c['name']} {k}".rstrip())
        L.append("  }")
    for t in s["tables"]:
        for c in t["columns"]:
            if c.get("fk"):
                L.append(f"  {c['fk'].split('.')[0]} ||--{'o|' if c['unique'] else 'o{'} {t['name']} : \"{c['name']}\"")
    return "\n".join(L)


def make_query(s, req):
    low = req.lower(); words = set(re.findall(r"[a-z_]+", low))
    tabs = [t for t in s["tables"] if t["name"].lower() in words or t["name"].lower() + "s" in words or t["name"].lower().rstrip("y") + "ies" in words]
    if not tabs: raise ValueError("No known table mentioned in the request.")
    graph = {t["name"]: [] for t in s["tables"]}; on = {}
    for t in s["tables"]:
        for c in t["columns"]:
            if c.get("fk"):
                p, _, pc = c["fk"].partition("."); graph[t["name"]].append(p); graph[p].append(t["name"])
                on[(t["name"], p)] = on[(p, t["name"])] = f"{t['name']}.{c['name']} = {p}.{pc}"
    base = tabs[0]["name"]; joined = [base]; joins = []
    for t in tabs[1:]:
        prev = {base: None}; q = deque([base])
        while q:
            x = q.popleft()
            for y in graph[x]:
                if y not in prev: prev[y] = x; q.append(y)
        path, y = [], t["name"]
        while y in prev and prev[y]:
            path.append((prev[y], y)); y = prev[y]
        for a, b in reversed(path):
            if b not in joined: joined.append(b); joins.append(f"JOIN {b} ON {on[(a, b)]}")
    where = []
    for m in re.finditer(r"\b([A-Z][\w]*)\s+(\w+)", req):
        tn = next((t for t in s["tables"] if t["name"].lower() == singular_(m.group(2))), None)
        if tn and m.group(1).lower() not in ("get", "show", "list", "find", "all", "the", "what", "how"):
            nc = next((c["name"] for c in tn["columns"] if c["name"].endswith(("_name", "title"))), None)
            if nc: where.append(f"{tn['name']}.{nc} = '{m.group(1).replace(chr(39), '')}'")
    agg = "COUNT(*)" if re.search(r"\b(count|how many|number of)\b", low) else None
    m = re.search(r"\b(sum|total|average|avg)\b.*?\b(\w*(?:price|amount|credits|fee|salary|cost|quantity)\w*)", low)
    if m: agg = f"{'AVG' if m.group(1) in ('average', 'avg') else 'SUM'}({m.group(2)})"
    sel = agg or f"{base}.*"
    sql = f"SELECT {sel}\nFROM {base}" + "".join("\n" + j for j in joins) + (("\nWHERE " + " AND ".join(where)) if where else "")
    om = re.search(r"order(?:ed)? by (\w+)", low)
    if om: sql += f"\nORDER BY {om.group(1)}"
    exp = f"Reads from {', '.join(joined)}" + (f", joined through foreign keys" if joins else "") + (f", filtered by {' and '.join(where)}" if where else "") + (", returning an aggregate." if agg else ".")
    return sql + ";", exp


def singular_(w):
    w = w.lower()
    return w[:-3] + "y" if w.endswith("ies") else w[:-1] if w.endswith("s") and not w.endswith("ss") else w
