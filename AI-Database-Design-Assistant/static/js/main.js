let P = null, Z = 1; const $ = id => document.getElementById(id);
mermaid.initialize({startOnLoad: false});
const toast = (m, bad) => { const d = document.createElement("div"); d.textContent = m; if (bad) d.style.background = "#c0392b"; $("toast").append(d); setTimeout(() => d.remove(), 3500); };
async function api(url, method = "GET", body) {
  const r = await fetch(url, {method, headers: {"Content-Type": "application/json"}, body: body && JSON.stringify(body)});
  const j = await r.json(); if (!r.ok) { const e = new Error(j.error || "Error"); e.details = j.details; throw e; } return j;
}
function show(t) { document.querySelectorAll("section").forEach(s => s.classList.toggle("on", s.id === t)); document.querySelectorAll(".side a").forEach(a => a.classList.toggle("on", a.dataset.t === t)); if (t === "dash") dash(); }
document.querySelectorAll(".side a").forEach(a => a.onclick = () => show(a.dataset.t));
async function dash() {
  const s = await api("/api/stats");
  $("cards").innerHTML = [["Projects", s.projects], ["Generated tables", s.tables], ["Analyzed requirements", s.analyzed], ["Exported schemas", s.exports]].map(([k, v]) => `<div class="col-6 col-lg-3"><div class="cardx"><b>${v}</b><div>${k}</div></div></div>`).join("");
  $("projects").innerHTML = s.recent.map(p => `<div class="cardx mb-2 d-flex justify-content-between"><span><b style="font-size:1rem">${esc(p.name)}</b> · ${p.tables} tables · ${p.created}</span><span><button class="btn btn-sm btn-purple" onclick="openP(${p.id})">Open</button> <button class="btn btn-sm btn-outline-danger" onclick="delP(${p.id})">Delete</button></span></div>`).join("") || "<p>No projects yet. Use Analyze.</p>";
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
window.openP = async id => { try { render(await api(`/api/projects/${id}?dialect=${$("dialect").value}`)); show("tables"); } catch (e) { toast(e.message, 1); } };
window.delP = async id => { if (confirm("Delete project?")) { await api(`/api/projects/${id}`, "DELETE"); if (P && P.project.id === id) P = null; dash(); toast("Deleted"); } };
async function render(d) {
  P = d; $("cur").textContent = "Project: " + d.project.name;
  $("schema").value = JSON.stringify(d.schema, null, 2); $("sqlout").textContent = d.sql;
  $("reltab").innerHTML = "<tr><th>From</th><th>To</th><th>Type</th><th>Via</th></tr>" + d.relationships.map(r => `<tr><td>${r.from_}</td><td>${r.to}</td><td>${r.type}</td><td>${r.via}</td></tr>`).join("");
  const n = d.normalization, li = a => a.length ? "<ul>" + a.map(x => `<li>${esc(x)}</li>`).join("") + "</ul>" : "<p>No issues detected.</p>";
  $("normout").innerHTML = `<h5>Current level: ${n.level}</h5><h6>1NF</h6>${li(n.nf1)}<h6>2NF</h6>${li(n.nf2)}<h6>3NF</h6>${li(n.nf3)}<p class="small text-muted">${n.note}</p>`;
  $("idx").innerHTML = d.indexes.map(i => `<div class="cardx mb-2"><code>${i.sql}</code><br><small>${i.reason}</small></div>`).join("") || "None";
  $("tips").innerHTML = d.tips.map(t => `<li>${esc(t)}</li>`).join("") + (d.sql_errors.length ? `<li class="text-danger">SQL validation: ${esc(d.sql_errors[0])}</li>` : "<li>SQL validated with SQLGlot.</li>");
  const {svg} = await mermaid.render("g" + Date.now(), d.mermaid); $("ergraph").innerHTML = svg;
}
$("go").onclick = async () => {
  $("spin").classList.remove("d-none");
  try { const d = await api("/api/analyze", "POST", {name: $("pname").value, requirements: $("req").value, dialect: $("dialect").value});
    $("parsed").textContent = JSON.stringify(d.parsed, null, 2); await render(d); toast("Analysis complete"); }
  catch (e) { toast(e.message, 1); } finally { $("spin").classList.add("d-none"); }
};
$("save").onclick = async () => {
  if (!P) return toast("Analyze or open a project first", 1);
  try { $("errs").textContent = ""; render(await api("/api/schema/update", "POST", {project_id: P.project.id, schema: JSON.parse($("schema").value), dialect: $("dialect").value})); toast("Schema saved"); }
  catch (e) { $("errs").textContent = (e.details || [e.message]).join("\n"); toast(e.message, 1); }
};
$("dialect").onchange = async () => { if (P) render(await api(`/api/projects/${P.project.id}?dialect=${$("dialect").value}`)); };
$("copy").onclick = () => navigator.clipboard.writeText($("sqlout").textContent).then(() => toast("Copied"));
$("qcopy").onclick = () => navigator.clipboard.writeText($("qout").textContent).then(() => toast("Copied"));
const dl = (name, text, type = "text/plain") => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], {type})); a.download = name; a.click(); };
$("dl").onclick = () => P && dl("schema.sql", $("sqlout").textContent);
$("qgo").onclick = async () => { if (!P) return toast("Open a project first", 1);
  try { const d = await api("/api/generate-sql", "POST", {project_id: P.project.id, request: $("qreq").value, dialect: $("dialect").value}); $("qout").textContent = d.sql; $("qexp").textContent = d.explanation; } catch (e) { toast(e.message, 1); } };
const zoom = z => { Z = z; $("ergraph").style.transform = `scale(${Z})`; };
$("zi").onclick = () => zoom(Z * 1.2); $("zo").onclick = () => zoom(Z / 1.2); $("zr").onclick = () => zoom(1);
$("fs").onclick = () => $("erbox").requestFullscreen();
const svg = () => P && dl("er-diagram.svg", $("ergraph").innerHTML, "image/svg+xml"); $("svg").onclick = svg; $("xsvg").onclick = svg;
document.addEventListener("click", e => { if (["xsql", "xjson"].includes(e.target.id)) { e.preventDefault(); if (!P) return toast("Open a project first", 1);
  location.href = `/api/export/${P.project.id}?fmt=${e.target.id.slice(1)}&dialect=${$("dialect").value}`; } });
show("dash");
