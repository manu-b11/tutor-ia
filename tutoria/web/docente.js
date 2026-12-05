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
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  const LEVELS = {
    0: "N0 · Diagnóstico", 1: "N1 · Concepto", 2: "N2 · Ubicación", 3: "N3 · Estructura",
  };
  const levelLabel = (level) =>
    level === null || level === undefined || level === "" ? "—" : (LEVELS[Number(level)] || "N" + level);

  function formatDate(ts) {
    const date = new Date(Number(ts) * 1000);
    if (isNaN(date.getTime())) return "—";
    return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" });
  }

  function abbreviate(value, max) {
    const text = String(value == null ? "" : value);
    return text.length > max ? text.slice(0, max - 1) + "…" : text;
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
    await loadExercises();
    await loadTraces();
  }

  let exercisesLoaded = false;

  async function loadExercises() {
    if (exercisesLoaded) return;
    try {
      const response = await fetch(API + "/exercises");
      if (!response.ok) return;
      const exercises = await response.json();
      const select = $("trace-exercise");
      exercises.forEach((exercise) => {
        const option = document.createElement("option");
        option.value = exercise.id;
        option.textContent = exercise.id + " · " + exercise.title;
        select.appendChild(option);
      });
      exercisesLoaded = true;
    } catch (e) { /* el filtro queda en "Todos" */ }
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

  async function loadTraces() {
    const list = $("traces");
    const errorBox = $("trace-error");
    const token = session("tutoria.teacher") || "";
    const params = new URLSearchParams();
    const exercise = $("trace-exercise").value;
    if (exercise) params.set("exercise_id", exercise);
    params.set("limit", $("trace-limit").value);
    // El backend entrega el detalle solo si TUTORIA_TRACE_DETAIL está habilitado.
    params.set("detail", "true");
    errorBox.classList.add("hidden");
    list.innerHTML = '<p class="muted">Cargando trazas…</p>';
    try {
      const response = await fetch(API + "/teacher/traces?" + params.toString(), {
        headers: token ? { "X-Teacher-Token": token } : {},
      });
      if (response.status === 401) {
        $("dashboard").classList.add("hidden");
        $("token-box").classList.remove("hidden");
        $("token-error").classList.toggle("hidden", !token);
        return;
      }
      if (!response.ok) throw new Error("Error " + response.status);
      renderTraces(await response.json());
    } catch (e) {
      list.innerHTML = "";
      errorBox.textContent = "No se pudieron cargar las trazas: " + e.message;
      errorBox.classList.remove("hidden");
    }
  }

  function renderFilter(entry) {
    if (!entry || typeof entry !== "object") return escapeHtml(entry);
    if (entry.error) return "Error del modelo; se usó una plantilla y el intento no contó.";
    if (entry.fallback) return "Se agotaron los reintentos y se usó la plantilla de respaldo.";
    const attempt = Number(entry.attempt);
    const parts = [Number.isFinite(attempt) ? "Intento " + (attempt + 1) : "Intento"];
    if (entry.is_leak !== undefined) parts.push(entry.is_leak ? "fuga detectada" : "sin fuga");
    if (entry.max_similarity !== undefined) parts.push("similitud " + entry.max_similarity);
    if (entry.max_code_lines !== undefined) parts.push("líneas de código " + entry.max_code_lines);
    if (entry.format_ok !== undefined) parts.push(entry.format_ok ? "formato correcto" : "formato incorrecto");
    if (entry.reasons && entry.reasons.length) parts.push("motivos: " + entry.reasons.join("; "));
    return escapeHtml(parts.join(" · "));
  }

  function renderTraceDetail(trace) {
    const filters = (trace.filter_log || []).length
      ? '<ul class="detail-list">' + trace.filter_log.map((entry) => "<li>" + renderFilter(entry) + "</li>").join("") + "</ul>"
      : '<span class="muted">Sin registros del filtro.</span>';
    const sources = (trace.sources || []).length
      ? trace.sources.map((source) => '<span class="tag">' + escapeHtml(source) + "</span>").join(" ")
      : '<span class="muted">Sin fuentes citadas.</span>';
    const misconceptions = (trace.misconceptions || []).length
      ? '<ul class="detail-list">' + trace.misconceptions.map((item) =>
        "<li>" + escapeHtml(item.title || item.tag || item) +
        (item.concept ? ' <span class="muted">(' + escapeHtml(item.concept) + ")</span>" : "") + "</li>").join("") + "</ul>"
      : '<span class="muted">Ninguno.</span>';
    const versions = Object.entries(trace.versions || {}).map(([name, value]) =>
      '<span class="hash" title="' + escapeHtml(value) + '"><span class="muted">' + escapeHtml(name) + ":</span> " +
      escapeHtml(abbreviate(value, 12)) + "</span>").join(" ");
    return '<div class="trace-detail">' +
      '<p class="detail-title">Filtro de salida</p>' + filters +
      '<p class="detail-title">Fuentes citadas</p><div class="trace-sources">' + sources + "</div>" +
      '<p class="detail-title">Errores conceptuales</p>' + misconceptions +
      '<p class="detail-title">Versiones</p><div class="hashes">' + versions + "</div>" +
      "</div>";
  }

  function renderTraces(traces) {
    if (!traces.length) {
      $("traces").innerHTML = '<p class="muted">Sin trazas registradas todavía.</p>';
      return;
    }
    const rows = traces.slice().reverse().map((trace) => {
      const detail = "<details><summary>Ver detalle</summary>" + renderTraceDetail(trace) + "</details>";
      return "<tr>" +
        '<td class="small nowrap">' + escapeHtml(formatDate(trace.ts)) + "</td>" +
        "<td>" + escapeHtml(trace.exercise || "—") + "</td>" +
        "<td>" + escapeHtml(intentLabel(trace.intent)) + "</td>" +
        "<td>" + escapeHtml(levelLabel(trace.level)) + "</td>" +
        '<td class="trace-explain">' + escapeHtml(trace.explanation || "—") + "</td>" +
        '<td class="num">' + escapeHtml(trace.regenerations) + "</td>" +
        "<td>" + (trace.used_template ? "Sí" : "No") + "</td>" +
        "<td>" + (trace.llm_error ? "Sí" : "No") + "</td>" +
        "<td>" + detail + "</td>" +
        "</tr>";
    }).join("");
    $("traces").innerHTML = '<div class="table-wrap"><table class="traces"><thead><tr>' +
      "<th>Fecha</th><th>Ejercicio</th><th>Intención</th><th>Nivel</th><th>Explicación</th>" +
      '<th class="num">Regen.</th><th>Plantilla</th><th>Error</th><th>Detalle</th>' +
      "</tr></thead><tbody>" + rows + "</tbody></table></div>";
  }

  $("trace-form").addEventListener("submit", (event) => {
    event.preventDefault();
    loadTraces();
  });

  $("token-form").addEventListener("submit", (event) => {
    event.preventDefault();
    session("tutoria.teacher", $("token").value);
    load();
  });
  $("refresh").addEventListener("click", load);
  load();
})();
