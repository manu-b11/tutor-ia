/* TutorIA · panel docente (sin dependencias). */
(function () {
  "use strict";

  const API = window.TUTORIA_API || "";
  const $ = (id) => document.getElementById(id);

  function session(key, value) {
    try {
      if (value === undefined) return window.sessionStorage.getItem(key);
      if (value === null) window.sessionStorage.removeItem(key);
      else window.sessionStorage.setItem(key, value);
    } catch (e) { /* almacenamiento no disponible */ }
    return null;
  }

  const INTENTS = {
    solicitud_solucion: "solicitud de solución", duda_conceptual: "duda conceptual", depuracion: "depuración",
    cierre: "cierre", reflexion: "reflexión", otra: "otra",
  };
  const intentLabel = (k) => INTENTS[k] || k;

  function escapeHtml(text) {
    return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
                       .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function table(headers, rows) {
    if (!rows.length) return '<tbody><tr><td class="muted">Sin datos todavía.</td></tr></tbody>';
    return "<thead><tr>" + headers.map(([h, cls]) => "<th" + (cls ? ' class="' + cls + '"' : "") + ">" + h + "</th>").join("") +
      "</tr></thead><tbody>" + rows.map((r) => "<tr>" + r.map((c, i) =>
        "<td" + (headers[i][1] ? ' class="' + headers[i][1] + '"' : "") + ">" + c + "</td>").join("") + "</tr>").join("") +
      "</tbody>";
  }

  async function load() {
    const token = session("tutoria.teacher") || "";
    const response = await fetch(API + "/teacher/dashboard", { headers: token ? { "X-Teacher-Token": token } : {} });
    if (response.status === 401) {
      $("dashboard").classList.add("hidden");
      $("token-box").classList.remove("hidden");
      $("token-error").classList.toggle("hidden", !token);
      return;
    }
    if (!response.ok) {
      $("kpis").innerHTML = '<p class="error">No se pudo cargar el panel (' + response.status + ").</p>";
      return;
    }
    render(await response.json());
    $("token-box").classList.add("hidden");
    $("dashboard").classList.remove("hidden");
    $("updated").textContent = "Actualizado: " + new Date().toLocaleTimeString("es-CO");
  }

  function render(d) {
    const t = d.totals;
    $("kpis").innerHTML = [
      [t.students, "estudiantes activos"],
      [t.interactions, "consultas"],
      [t.onboarding_completed, "completaron el módulo ético"],
      [t.resolved, "ejercicios resueltos"],
      [t.reflections, "reflexiones de cierre"],
      [t.leak_regenerations, "respuestas regeneradas por el filtro"],
      [t.template_fallbacks, "respuestas de plantilla"],
    ].map(([v, l]) => '<div class="kpi"><div class="v">' + escapeHtml(v) + '</div><div class="l">' + l + "</div></div>").join("");

    const levels = Object.entries(d.levels);
    const max = Math.max(1, ...levels.map(([, n]) => n));
    $("levels").innerHTML = levels.length ? levels.map(([label, n]) =>
      '<div class="lv"><span>' + escapeHtml(label) + '</span><div class="bar"><span style="width:' +
      Math.round((n / max) * 100) + '%"></span></div><span class="num">' + n + "</span></div>"
    ).join("") : '<p class="muted">Sin datos todavía.</p>';

    $("concepts").innerHTML = table([["Tema"], ["Estudiantes", "num"], ["Material para reforzar"]],
      d.concepts_needing_practice.map((c) => [escapeHtml(c.name), c.students, escapeHtml(c.material)]));

    $("misconceptions").innerHTML = table(
      [["Error conceptual"], ["Tema"], ["Veces", "num"], ["Estudiantes", "num"]],
      d.misconceptions.map((m) => [escapeHtml(m.title), escapeHtml(m.concept_name), m.count, m.students]));

    $("exercises").innerHTML = table(
      [["Ejercicio"], ["Consultas", "num"], ["Estudiantes", "num"], ["Resueltos", "num"], ["Llegaron a N3", "num"], ["Tipo de consulta"]],
      d.exercises.map((e) => [
        escapeHtml(e.id + " · " + e.title), e.interactions, e.students, e.resolved, e.reached_n3,
        Object.entries(e.by_intent).map(([k, v]) => escapeHtml(intentLabel(k)) + ": " + v).join("<br>") || "—",
      ]));

    $("doubts").innerHTML = d.recent_doubts.length ? d.recent_doubts.map((q) =>
      '<div class="doubt"><span class="badge">' + escapeHtml(q.exercise_title) + '</span> <span class="badge">' +
      escapeHtml(intentLabel(q.intent)) + '</span><br><q>' + escapeHtml(q.query.slice(0, 300)) + "</q></div>"
    ).join("") : '<p class="muted">Sin dudas registradas todavía.</p>';
  }

  $("token-form").addEventListener("submit", (event) => {
    event.preventDefault();
    session("tutoria.teacher", $("token").value);
    load();
  });
  $("refresh").addEventListener("click", load);
  load();
})();
