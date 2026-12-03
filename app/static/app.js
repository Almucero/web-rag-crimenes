const state = {
  mode: "rag",
  history: [],
  busy: false,
};

const statusPillsEl = document.getElementById("statusPills");
const presetsBarEl = document.getElementById("presetsBar");
const chatFeedEl = document.getElementById("chatFeed");
const emptyStateEl = document.getElementById("emptyState");
const chatForm = document.getElementById("chatForm");
const questionInput = document.getElementById("questionInput");
const sendBtn = document.getElementById("sendBtn");
const clearChatBtn = document.getElementById("clearChatBtn");
const kbModal = document.getElementById("kbModal");
const openKbModalBtn = document.getElementById("openKbModalBtn");
const closeKbModalBtn = document.getElementById("closeKbModalBtn");

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderInlineMarkdown(line) {
  return escapeHtml(line)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function renderMarkdown(md) {
  const lines = String(md || "").split(/\r?\n/);
  const out = [];
  let inList = false;
  let inTable = false;

  const closeBlocks = () => {
    if (inList) {
      out.push("</ul>");
      inList = false;
    }
    if (inTable) {
      out.push("</tbody></table>");
      inTable = false;
    }
  };

  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      closeBlocks();
      continue;
    }
    if (line.startsWith("|") && line.endsWith("|")) {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      const cells = line
        .slice(1, -1)
        .split("|")
        .map((c) => c.trim());
      if (cells.every((c) => /^:?-+:?$/.test(c))) {
        continue;
      }
      if (!inTable) {
        out.push("<table><thead><tr>");
        for (const cell of cells) {
          out.push(`<th>${renderInlineMarkdown(cell)}</th>`);
        }
        out.push("</tr></thead><tbody>");
        inTable = true;
      } else {
        out.push("<tr>");
        for (const cell of cells) {
          out.push(`<td>${renderInlineMarkdown(cell)}</td>`);
        }
        out.push("</tr>");
      }
      continue;
    }

    if (inTable) {
      out.push("</tbody></table>");
      inTable = false;
    }

    if (/^[-*]\s+/.test(line) || /^\d+\.\s+/.test(line)) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      const itemText = line.replace(/^([-*]|\d+\.)\s+/, "");
      out.push(`<li>${renderInlineMarkdown(itemText)}</li>`);
      continue;
    }

    if (inList) {
      out.push("</ul>");
      inList = false;
    }
    out.push(`<p>${renderInlineMarkdown(line)}</p>`);
  }
  closeBlocks();
  return out.join("");
}

function formatNumber(n) {
  return typeof n === "number" ? n.toLocaleString("es-ES") : "—";
}

function buildSourcesHtml(sources) {
  if (!sources || !sources.length) {
    return "";
  }
  const itemsHtml = sources
    .map((src) => {
      const score = src.score !== null && src.score !== undefined ? `Relevancia: ${src.score}` : "";
      return `
        <div class="source-item">
          <div class="source-item-head">
            <span>[${src.index}] ${escapeHtml(src.filename)}</span>
            <span>${escapeHtml(score)}</span>
          </div>
          <div class="source-item-text">${escapeHtml(src.excerpt)}</div>
        </div>
      `;
    })
    .join("");

  return `
    <details class="sources-box">
      <summary>Fuentes y fragmentos recuperados (${sources.length})</summary>
      <div class="source-list">${itemsHtml}</div>
    </details>
  `;
}

function buildAssistantCard(res, labelOverride) {
  const isRag = Boolean(res.use_rag);
  const badgeClass = isRag ? "badge-rag" : "badge-norag";
  const cardClass = isRag ? "is-rag" : "is-norag";
  const title = labelOverride || (isRag ? "Respuesta Con RAG (Open WebUI)" : "Respuesta Sin RAG (Solo LLM TextGen)");
  return `
    <article class="msg-assistant ${cardClass}">
      <div class="msg-header">
        <span class="${badgeClass}">${escapeHtml(title)}</span>
        <span class="latency-tag">${escapeHtml(res.model)} · ${res.latency_seconds} s</span>
      </div>
      <div class="msg-body">${renderMarkdown(res.answer)}</div>
      ${buildSourcesHtml(res.sources)}
    </article>
  `;
}

function appendUserMessage(text) {
  if (emptyStateEl) {
    emptyStateEl.remove();
  }
  const el = document.createElement("div");
  el.className = "msg-user";
  el.textContent = text;
  chatFeedEl.appendChild(el);
  chatFeedEl.scrollTop = chatFeedEl.scrollHeight;
}

function appendLoadingCard() {
  const el = document.createElement("div");
  el.className = "msg-assistant";
  el.textContent = "Consultando a Open WebUI y TextGen...";
  chatFeedEl.appendChild(el);
  chatFeedEl.scrollTop = chatFeedEl.scrollHeight;
  return el;
}

async function loadHealthAndOverview() {
  try {
    const [healthRes, overviewRes] = await Promise.all([fetch("/api/health"), fetch("/api/overview")]);
    const health = await healthRes.json();
    const overview = await overviewRes.json();

    const pills = [
      {
        ok: health.openwebui_ok,
        text: health.openwebui_ok ? "Open WebUI API: Conectado" : "Open WebUI API: Sin conexión",
      },
      {
        ok: (health.textgen_models || []).length > 0,
        text: (health.textgen_models || []).length
          ? `TextGen: ${health.active_model}`
          : "TextGen: Sin modelo cargado",
      },
      {
        ok: Boolean(health.embedding_model),
        text: `Embeddings: ${(health.embedding_model || "N/D").split("/").pop()}`,
      },
      {
        ok: health.kb_file_count > 0,
        text: `KB Open WebUI: ${health.kb_file_count} docs (${health.hybrid_search ? "Híbrido" : "Vectorial"})`,
      },
    ];

    statusPillsEl.innerHTML = pills
      .map((p) => `<span class="pill ${p.ok ? "pill-ok" : "pill-warn"}">${escapeHtml(p.text)}</span>`)
      .join("");

    const kpis = overview.kpis || {};
    document.getElementById("kpiExt").textContent = formatNumber(kpis.extranjeros_2022);
    document.getElementById("kpiCrim").textContent =
      kpis.tasa_criminalidad_2023 !== null ? `${kpis.tasa_criminalidad_2023.toFixed(1).replace(".", ",")} ‰` : "—";
    document.getElementById("kpiHom").textContent =
      kpis.tasa_homicidios_2023 !== null ? `${kpis.tasa_homicidios_2023.toFixed(2).replace(".", ",")} / 100k` : "—";

    const maxC = kpis.mayor_criminalidad_2023;
    const minC = kpis.menor_criminalidad_2023;
    if (maxC && minC) {
      document.getElementById("kpiRange").textContent =
        `Máx: ${maxC.ccaa} (${maxC.valor.toFixed(1).replace(".", ",")}) · Mín: ${minC.ccaa} (${minC.valor.toFixed(1).replace(".", ",")})`;
    }

    presetsBarEl.innerHTML = '<span class="presets-label">Pruebas rápidas:</span>';
    for (const item of overview.sample_questions || []) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "preset-chip";
      btn.textContent = item.label;
      btn.title = item.question;
      btn.addEventListener("click", () => {
        questionInput.value = item.question;
        questionInput.focus();
      });
      presetsBarEl.appendChild(btn);
    }
  } catch (err) {
    statusPillsEl.innerHTML = `<span class="pill pill-warn">Error conectando backend: ${escapeHtml(err.message)}</span>`;
  }
}

async function sendQuestion(question) {
  if (state.busy || !question.trim()) {
    return;
  }
  state.busy = true;
  sendBtn.disabled = true;

  appendUserMessage(question);
  const loader = appendLoadingCard();

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        mode: state.mode,
        history: state.mode === "compare" ? [] : state.history,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || `HTTP ${resp.status}`);
    }

    loader.remove();
    if (data.mode === "compare") {
      const grid = document.createElement("div");
      grid.className = "compare-grid";
      grid.innerHTML =
        buildAssistantCard(data.rag, "Con RAG (Open WebUI + KB INE)") +
        buildAssistantCard(data.no_rag, "Sin RAG (Solo TextGen)");
      chatFeedEl.appendChild(grid);
    } else {
      const wrapper = document.createElement("div");
      wrapper.innerHTML = buildAssistantCard(data.result);
      chatFeedEl.appendChild(wrapper.firstElementChild);
      state.history.push({ role: "user", content: question });
      state.history.push({ role: "assistant", content: data.result.answer });
    }
  } catch (err) {
    loader.className = "msg-assistant is-norag";
    loader.textContent = `Error: ${err.message}`;
  } finally {
    state.busy = false;
    sendBtn.disabled = false;
    chatFeedEl.scrollTop = chatFeedEl.scrollHeight;
  }
}

document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".mode-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.mode = btn.dataset.mode;
  });
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = questionInput.value.trim();
  if (!q) {
    return;
  }
  questionInput.value = "";
  sendQuestion(q);
});

questionInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    chatForm.requestSubmit();
  }
});

clearChatBtn.addEventListener("click", () => {
  state.history = [];
  chatFeedEl.innerHTML = "";
  if (emptyStateEl) {
    chatFeedEl.appendChild(emptyStateEl);
  }
});

openKbModalBtn.addEventListener("click", async () => {
  kbModal.showModal();
  const cfgGrid = document.getElementById("kbConfigGrid");
  const filesList = document.getElementById("kbFilesList");
  const subtitle = document.getElementById("kbModalSubtitle");
  cfgGrid.innerHTML = "";
  filesList.innerHTML = '<div class="kb-file-row">Cargando documentos desde Open WebUI...</div>';

  try {
    const resp = await fetch("/api/knowledge/files");
    const data = await resp.json();
    const st = data.status || {};
    subtitle.textContent = `${st.kb_name || "Base de Conocimiento"} · ID: ${st.kb_id || "—"}`;
    cfgGrid.innerHTML = `
      <div class="kb-cfg-item"><strong>Embeddings</strong>${escapeHtml(st.embedding_model || "—")}</div>
      <div class="kb-cfg-item"><strong>Chunking</strong>Tamaño ${st.chunk_size || "—"} · Solape ${st.chunk_overlap || "—"}</div>
      <div class="kb-cfg-item"><strong>Recuperación</strong>Top-K: ${st.top_k || "—"} · ${st.hybrid_search ? "Híbrida (BM25 + Vector)" : "Vectorial"}</div>
    `;
    const files = data.files || [];
    filesList.innerHTML = files
      .map(
        (f) =>
          `<div class="kb-file-row"><span>${escapeHtml(f.filename)}</span><span>${
            f.size_bytes ? `${(f.size_bytes / 1024).toFixed(1)} KB` : ""
          }</span></div>`
      )
      .join("");
  } catch (err) {
    filesList.innerHTML = `<div class="kb-file-row">Error: ${escapeHtml(err.message)}</div>`;
  }
});

closeKbModalBtn.addEventListener("click", () => kbModal.close());

loadHealthAndOverview();
