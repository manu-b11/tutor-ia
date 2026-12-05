/* TutorIA · interfaz del estudiante (sin dependencias). */
(function () {
  "use strict";

  const API = window.TUTORIA_API || "";
  const $ = (id) => document.getElementById(id);

  const state = {
    student: null,
    token: null,
    exercises: [],
    current: null,
    history: {},   // ejercicio -> [{role, text, meta}]
    level: {},     // ejercicio -> último nivel numérico
  };

  const TOKEN_KEY = "tutoria.token";
  const STUDENT_KEY = "tutoria.student";

  // ---------- Utilidades ----------

  /** Preferencias no sensibles (ejercicio actual). */
  function store(key, value) {
    try {
      if (value === undefined) return window.localStorage.getItem(key);
      if (value === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, value);
    } catch (e) { /* almacenamiento no disponible */ }
    return null;
  }

  /** Token de sesión: sessionStorage, nunca localStorage. */
  function sessionStore(key, value) {
    try {
      if (value === undefined) return window.sessionStorage.getItem(key);
      if (value === null) window.sessionStorage.removeItem(key);
      else window.sessionStorage.setItem(key, value);
    } catch (e) { /* almacenamiento no disponible */ }
    return null;
  }

  function clearSession(message) {
    state.token = null;
    state.student = null;
    state.history = {};
    state.level = {};
    sessionStore(TOKEN_KEY, null);
    sessionStore(STUDENT_KEY, null);
    $("student-id").value = "";
    $("login-error").textContent = message || "";
    show("view-login");
  }

  async function api(path, options) {
    const headers = { "Content-Type": "application/json", ...((options && options.headers) || {}) };
    if (state.token) headers.Authorization = "Bearer " + state.token;
    const response = await fetch(API + path, { ...options, headers });
    let body = null;
    try { body = await response.json(); } catch (e) { body = null; }
    if (response.status === 401 && path !== "/auth/login") {
      clearSession("Tu sesión venció. Vuelve a ingresar tu código.");
    }
    if (!response.ok) {
      const error = new Error((body && (body.detail || body.error)) || "Error " + response.status);
      error.status = response.status;
      error.code = body && body.code;
      throw error;
    }
    return body;
  }

  function escapeHtml(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  /** Markdown mínimo: bloques ``` y `código` en línea. El texto se escapa primero. */
  function renderText(text) {
    const parts = text.split(/```/);
    return parts.map((part, i) => {
      if (i % 2 === 1) {
        const code = part.replace(/^[a-zA-Z0-9_-]*\n/, "");
        return "<pre><code>" + escapeHtml(code.replace(/\n$/, "")) + "</code></pre>";
      }
      return escapeHtml(part).replace(/`([^`\n]+)`/g, "<code>$1</code>");
    }).join("");
  }

  const INTENTS = {
    solicitud_solucion: "solicitud de solución", duda_conceptual: "duda conceptual", depuracion: "depuración",
    cierre: "cierre", reflexion: "reflexión", otra: "otra",
  };
  const LEVELS = {
    0: "N0 · Diagnóstico", 1: "N1 · Concepto", 2: "N2 · Ubicación", 3: "N3 · Estructura",
  };
  const intentLabel = (key) => INTENTS[key] || key || "—";
  const levelLabel = (level) =>
    level === null || level === undefined || level === "" ? "—" : (LEVELS[Number(level)] || "N" + level);

  function formatDate(ts) {
    const date = new Date(Number(ts) * 1000);
    if (isNaN(date.getTime())) return "—";
    return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" });
  }

  function show(view) {
    ["view-login", "view-onboarding", "view-main"].forEach((id) => $(id).classList.toggle("hidden", id !== view));
    const logged = view !== "view-login";
    $("logout").classList.toggle("hidden", !logged);
    $("who").textContent = logged && state.student ? "Código: " + state.student : "";
  }

  // ---------- Ingreso ----------

  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const code = $("student-id").value.trim();
    const errorBox = $("login-error");
    errorBox.textContent = "";
    if (!code) return;
    errorBox.textContent = "Verificando…";
    try {
      const data = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      state.token = data.token;
      state.student = data.student_id;
      sessionStore(TOKEN_KEY, data.token);
      sessionStore(STUDENT_KEY, data.student_id);
      $("student-id").value = "";
      await afterLogin();
    } catch (e) {
      errorBox.textContent = e.status === 401
        ? "Código inválido. Revisa el código que te entregaron."
        : "No se pudo ingresar: " + e.message;
    }
  });

  $("logout").addEventListener("click", () => clearSession(""));

  async function afterLogin() {
    try {
      if (state.token) {
        // Valida el token antes de continuar; si venció, api() vuelve al ingreso.
        await api("/progress?student_id=" + encodeURIComponent(state.student));
      }
      const status = await api("/onboarding/status?student_id=" + encodeURIComponent(state.student));
      if (status.completed) await startMain();
      else await startOnboarding();
    } catch (e) {
      if (e.status === 401) return;  // api() ya mostró la pantalla de ingreso
      alert("No se pudo conectar con TutorIA: " + e.message);
      show("view-login");
    }
  }

  // ---------- Módulo de uso ético ----------

  async function startOnboarding() {
    const content = await api("/onboarding");
    $("onb-title").textContent = content.title;
    $("onb-sections").innerHTML = content.sections.map((s) =>
      '<div class="onb-section"><h3>' + escapeHtml(s.heading) + "</h3><p>" + escapeHtml(s.text) + "</p></div>"
    ).join("");
    $("onb-form").innerHTML = content.quiz.map((q, qi) =>
      '<fieldset class="quiz-q" style="border:none;padding:0">' +
      "<p>" + (qi + 1) + ". " + escapeHtml(q.question) + "</p>" +
      q.options.map((opt, oi) =>
        '<label class="quiz-opt"><input type="radio" name="' + q.id + '" value="' + oi + '" required> ' +
        "<span>" + escapeHtml(opt) + "</span></label>"
      ).join("") +
      '<div class="feedback hidden" id="fb-' + q.id + '"></div></fieldset>'
    ).join("");
    $("onb-result").textContent = "";
    show("view-onboarding");
  }

  $("onb-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const answers = {};
    new FormData($("onb-form")).forEach((value, key) => { answers[key] = Number(value); });
    try {
      const result = await api("/onboarding", {
        method: "POST",
        body: JSON.stringify({ student_id: state.student, answers }),
      });
      result.feedback.forEach((f) => {
        const box = $("fb-" + f.id);
        box.classList.remove("hidden", "ok", "bad");
        box.classList.add(f.correct ? "ok" : "bad");
        box.textContent = (f.correct ? "Correcto. " : "Revisa esta respuesta. ") + f.explanation;
      });
      if (result.passed) {
        $("onb-result").textContent = "¡Listo! " + result.score + "/" + result.total + ". Entrando…";
        setTimeout(startMain, 900);
      } else {
        $("onb-result").textContent = result.score + "/" + result.total + ". Lee las explicaciones e inténtalo de nuevo.";
      }
    } catch (e) {
      $("onb-result").textContent = "Error: " + e.message;
    }
  });

  // ---------- Tutoría ----------

  async function startMain() {
    if (!state.exercises.length) {
      state.exercises = await api("/exercises");
      $("exercise").innerHTML = state.exercises.map((e) =>
        '<option value="' + escapeHtml(e.id) + '">' + escapeHtml(e.id + " · " + e.title) + "</option>"
      ).join("");
    }
    const saved = store("tutoria.exercise");
    const exists = state.exercises.some((e) => e.id === saved);
    selectExercise(exists ? saved : state.exercises[0].id);
    selectTab("tutor");
    show("view-main");
  }

  $("exercise").addEventListener("change", (event) => selectExercise(event.target.value));

  async function selectExercise(id) {
    state.current = id;
    $("exercise").value = id;
    store("tutoria.exercise", id);
    const basic = state.exercises.find((e) => e.id === id);
    $("statement").innerHTML = basic ? renderText(basic.statement) : "";
    $("concepts").innerHTML = "";
    try {
      const detail = await api("/exercises/" + encodeURIComponent(id));
      $("concepts").innerHTML = (detail.concepts || []).map((c) => '<span class="tag">' + escapeHtml(c) + "</span>").join("");
    } catch (e) { /* los conceptos son opcionales */ }
    renderMessages();
    renderLadder();
    $("history-exercise").textContent = id;
    if (!$("panel-history").classList.contains("hidden")) loadHistory();
  }

  function renderLadder() {
    const level = state.level[state.current];
    document.querySelectorAll("#ladder div").forEach((div) => {
      div.classList.toggle("on", level !== undefined && Number(div.dataset.l) === level);
    });
  }

  function renderMessages() {
    const list = state.history[state.current] || [];
    const box = $("messages");
    if (!list.length) {
      box.innerHTML = '<p class="muted small">Cuéntale a TutorIA qué intentaste, qué esperabas que pasara y, si tienes, ' +
        "pega tu código o el mensaje de error.</p>";
      return;
    }
    box.innerHTML = list.map((m) => {
      const meta = [];
      if (m.meta && m.meta.level) meta.push('<span class="badge level">' + escapeHtml(m.meta.level) + "</span>");
      if (m.meta && m.meta.intent) meta.push('<span class="badge">' + escapeHtml(INTENTS[m.meta.intent] || m.meta.intent) + "</span>");
      if (m.meta && m.meta.misconceptions && m.meta.misconceptions.length) {
        meta.push('<span class="badge hint">Posible confusión: ' + escapeHtml(m.meta.misconceptions[0].title) + "</span>");
      }
      if (m.meta && m.meta.suggest_teacher) meta.push('<span class="badge teacher">Consulta al docente</span>');
      const why = m.role === "bot" && m.meta && m.meta.explanation
        ? '<details class="why"><summary>¿Por qué recibí esta ayuda?</summary>' +
          '<div class="why-body">' + escapeHtml(m.meta.explanation) + "</div></details>"
        : "";
      return '<div class="msg ' + m.role + '">' +
        (meta.length ? '<div class="meta">' + meta.join("") + "</div>" : "") +
        '<div class="body">' + renderText(m.text) + "</div>" + why + "</div>";
    }).join("");
    box.scrollTop = box.scrollHeight;
  }

  function push(role, text, meta) {
    (state.history[state.current] = state.history[state.current] || []).push({ role, text, meta });
    renderMessages();
  }

  async function send(text) {
    const message = text.trim();
    if (!message || !state.current) return;
    push("user", message);
    $("message").value = "";
    $("send").disabled = true;
    $("solved").disabled = true;
    const typing = document.createElement("p");
    typing.className = "typing";
    typing.textContent = "TutorIA está pensando…";
    $("messages").appendChild(typing);
    try {
      const reply = await api("/chat", {
        method: "POST",
        body: JSON.stringify({ student_id: state.student, exercise_id: state.current, message }),
      });
      const match = reply.level && reply.level.match(/N(\d)/);
      if (match) state.level[state.current] = Number(match[1]);
      push("bot", reply.reply, reply);
      renderLadder();
    } catch (e) {
      if (e.code === "onboarding_required") {
        await startOnboarding();
        return;
      }
      push("bot", "No pude responder: " + e.message);
    } finally {
      typing.remove();
      $("send").disabled = false;
      $("solved").disabled = false;
      $("message").focus();
    }
  }

  $("composer").addEventListener("submit", (event) => { event.preventDefault(); send($("message").value); });
  $("message").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); send($("message").value); }
  });
  $("solved").addEventListener("click", () => send("Ya lo resolví"));

  // ---------- Pestañas y progreso ----------

  const PANELS = { tutor: "panel-tutor", progress: "panel-progress", history: "panel-history" };

  function selectTab(name) {
    Object.entries(PANELS).forEach(([key, panel]) => {
      const selected = key === name;
      $("tab-" + key).setAttribute("aria-selected", String(selected));
      $(panel).classList.toggle("hidden", !selected);
    });
    if (name === "progress") loadProgress();
    if (name === "history") loadHistory();
  }
  $("tab-tutor").addEventListener("click", () => selectTab("tutor"));
  $("tab-progress").addEventListener("click", () => selectTab("progress"));
  $("tab-history").addEventListener("click", () => selectTab("history"));
  $("history-refresh").addEventListener("click", loadHistory);

  function renderTrace(trace) {
    const sources = (trace.sources || []).length
      ? '<div class="trace-sources"><span class="small muted">Fuentes:</span> ' +
        trace.sources.map((source) => '<span class="tag">' + escapeHtml(source) + "</span>").join(" ") +
        "</div>"
      : '<p class="small muted">Sin fuentes citadas.</p>';
    return '<article class="trace">' +
      '<div class="trace-head">' +
      '<span class="badge level">' + escapeHtml(levelLabel(trace.level)) + "</span>" +
      '<span class="badge">' + escapeHtml(intentLabel(trace.intent)) + "</span>" +
      '<span class="small muted">' + escapeHtml(formatDate(trace.ts)) + "</span>" +
      "</div>" +
      '<p class="trace-why">' + escapeHtml(trace.explanation || "Sin explicación registrada.") + "</p>" +
      sources +
      "</article>";
  }

  async function loadHistory() {
    const box = $("history-list");
    $("history-exercise").textContent = state.current || "—";
    if (!state.student || !state.current) {
      box.innerHTML = '<p class="muted">Selecciona un ejercicio para ver su historial.</p>';
      return;
    }
    box.innerHTML = '<p class="muted">Cargando historial…</p>';
    const params = new URLSearchParams({
      student_id: state.student,
      exercise_id: state.current,
      limit: "20",
    });
    try {
      const traces = await api("/trace?" + params.toString());
      box.innerHTML = traces.length
        ? traces.slice().reverse().map(renderTrace).join("")
        : '<p class="muted">Aún no hay interacciones registradas en este ejercicio.</p>';
    } catch (e) {
      box.innerHTML = '<p class="error">No se pudo cargar el historial: ' + escapeHtml(e.message) + "</p>";
    }
  }

  async function loadProgress() {
    let p;
    try {
      p = await api("/progress?student_id=" + encodeURIComponent(state.student));
    } catch (e) {
      $("kpis").innerHTML = '<p class="error">No se pudo cargar el progreso: ' + escapeHtml(e.message) + "</p>";
      return;
    }
    const t = p.totals;
    $("kpis").innerHTML = [
      [t.resolved + " / " + t.exercises, "ejercicios resueltos"],
      [t.interactions, "consultas a TutorIA"],
      [t.reflections, "reflexiones de cierre"],
      [p.concepts.filter((c) => c.status === "dominado").length, "temas dominados"],
    ].map(([v, l]) => '<div class="kpi"><div class="v">' + escapeHtml(String(v)) + '</div><div class="l">' + l + "</div></div>").join("");

    $("concept-map").innerHTML = p.concepts.map((c) =>
      '<div class="concept ' + c.status + '"><div class="n">' + escapeHtml(c.name) + "</div>" +
      '<div class="s">' + escapeHtml(c.status_label) +
      (c.exercises_total ? " · " + c.exercises_resolved + "/" + c.exercises_total + " ejercicios" : "") + "</div></div>"
    ).join("");

    $("recommendations").innerHTML = p.recommendations.length ? p.recommendations.map((r) =>
      '<div class="doubt"><strong>' + escapeHtml(r.name) + "</strong><br>" +
      '<span class="small muted">' + escapeHtml(r.reason) + "</span>" +
      (r.material ? '<br><span class="small">Repasa: ' + escapeHtml(r.material) + "</span>" : "") +
      (r.next_exercises.length ? '<br><span class="small">Practica con: ' +
        r.next_exercises.map((id) => '<a href="#" data-go="' + escapeHtml(id) + '">' + escapeHtml(id) + "</a>").join(", ") +
        "</span>" : "") +
      "</div>"
    ).join("") : '<p class="muted">Aún no hay recomendaciones.</p>';

    $("exercise-table").innerHTML =
      "<thead><tr><th>Ejercicio</th><th>Estado</th><th class=num>Consultas</th><th>Nivel máx.</th><th>Errores conceptuales</th></tr></thead><tbody>" +
      p.exercises.map((e) =>
        "<tr><td>" + escapeHtml(e.id + " · " + e.title) + "</td>" +
        "<td>" + (e.resolved ? '<span class="badge" style="background:var(--ok-bg);color:var(--ok)">Resuelto</span>' :
                  e.interactions ? '<span class="badge" style="background:var(--warn-bg);color:var(--warn)">En curso</span>' :
                  '<span class="badge">Sin iniciar</span>') + "</td>" +
        '<td class="num">' + e.interactions + "</td>" +
        "<td>" + escapeHtml(e.max_level || "—") + "</td>" +
        "<td>" + (e.misconceptions.length ? escapeHtml(e.misconceptions.map((m) => m.title).join(", ")) : "—") + "</td></tr>"
      ).join("") + "</tbody>";
  }

  document.addEventListener("click", (event) => {
    const target = event.target.closest("[data-go]");
    if (!target) return;
    event.preventDefault();
    selectExercise(target.dataset.go);
    selectTab("tutor");
  });

  // ---------- Inicio ----------

  const savedToken = sessionStore(TOKEN_KEY);
  const savedStudent = sessionStore(STUDENT_KEY);
  if (savedToken && savedStudent) {
    state.token = savedToken;
    state.student = savedStudent;
    afterLogin();
  } else {
    show("view-login");
  }
})();
