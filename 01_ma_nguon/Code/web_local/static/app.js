/* Bác Sĩ AI — Web Local Client (Vanilla ES6 + GSAP + Chart.js, 100% Offline) */

const DEFAULT_CHAT_PLACEHOLDER = "Mô tả triệu chứng (VD: sốt cao, đau hốc mắt, phát ban)...";

const RECOMMENDED_MODEL_BY_DS = {
  symptom2disease: "linear_svc",
  symptom_to_diagnosis: "logistic_regression",
  disease_symptom_extensive: "naive_bayes",
};

const state = {
  sessionId: "local_" + Math.random().toString(36).slice(2, 10),
  config: null,
  experiments: null,
  datasetKey: "symptom2disease",
  modelKey: "linear_svc",
  useEnsemble: false,
  messages: [],
  dialogueState: null,
  pickedSymptoms: new Set(),
  batchMode: "text",
  batchResult: null,
  expChart: null,
  isSending: false,
};

const els = {};

function $(id) {
  return document.getElementById(id);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function prefersReducedMotion() {
  return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function animateEntrance(selector) {
  if (typeof gsap === "undefined" || prefersReducedMotion()) return;
  const targets = document.querySelectorAll(selector);
  if (!targets.length) return;
  gsap.from(targets, {
    y: 14,
    autoAlpha: 0,
    duration: 0.42,
    stagger: 0.055,
    ease: "power2.out",
    clearProps: "transform,opacity,visibility",
  });
}

function animateElement(el) {
  if (!el || typeof gsap === "undefined" || prefersReducedMotion()) return;
  gsap.from(el, {
    y: 12,
    autoAlpha: 0,
    duration: 0.34,
    ease: "power2.out",
    clearProps: "transform,opacity,visibility",
  });
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Yêu cầu thất bại (${res.status})`);
  }
  return data;
}

/* ============================================================
   INITIALIZATION & CONFIG
   ============================================================ */
async function initApp() {
  bindElements();
  bindEvents();

  try {
    const [config, historyPayload, expPayload] = await Promise.all([
      apiJson("/api/config"),
      apiJson(`/api/history?session_id=${encodeURIComponent(state.sessionId)}`),
      apiJson("/api/experiments"),
    ]);

    state.config = config;
    state.experiments = expPayload;
    state.messages = historyPayload.messages || [];
    state.dialogueState = historyPayload.dialogue_state || null;

    populateSelectors();
    renderQuickSymptoms();
    renderChatStream();
    updateInspectors();
    renderExperimentsTab();
    updateBatchConfigLabel();

    animateEntrance(".gsap-enter");
  } catch (err) {
    els.chatStream.innerHTML = `<div class="alert-banner alert-danger">Không thể khởi tạo dữ liệu cục bộ: ${escapeHtml(err.message)}</div>`;
  }
}

function bindElements() {
  els.datasetSelect = $("dataset-select");
  els.modelSelect = $("model-select");
  els.ensembleToggle = $("ensemble-toggle");
  els.chatStream = $("chat-stream");
  els.chatForm = $("chat-form");
  els.chatInput = $("chat-input");
  els.btnSend = $("btn-send");
  els.btnNewCase = $("btn-new-case");
  els.btnClearChat = $("btn-clear-chat");
  els.btnToggleSymptoms = $("btn-toggle-symptoms");
  els.quickDrawer = $("quick-symptom-drawer");
  els.quickGrid = $("quick-symptom-grid");
  els.pickedBadge = $("picked-count-badge");
  els.btnClearPicks = $("btn-clear-picks");
  els.btnSendPicks = $("btn-send-picks");
  els.caseTurnPill = $("case-turn-pill");
  els.caseInspectorBody = $("case-inspector-body");
  els.globalStatusText = $("global-status-text");
  els.expDatasetFilter = $("exp-dataset-filter");
  els.expDummyToggle = $("exp-dummy-toggle");
  els.cmDatasetSelect = $("cm-dataset-select");
  els.cmModelSelect = $("cm-model-select");
  els.cmImage = $("cm-image");
  els.batchTextarea = $("batch-textarea");
  els.batchCsvFile = $("batch-csv-file");
  els.csvFileLabel = $("csv-file-label");
  els.btnSampleCsv = $("btn-download-sample-csv");
}

function bindEvents() {
  // Tab navigation
  document.querySelectorAll(".nav-pill").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Top configuration changes
  els.datasetSelect.addEventListener("change", () => {
    state.datasetKey = els.datasetSelect.value;
    const recModel = RECOMMENDED_MODEL_BY_DS[state.datasetKey];
    if (recModel && state.config?.models?.[recModel]) {
      state.modelKey = recModel;
      els.modelSelect.value = recModel;
    }
    updateInspectors();
    updateBatchConfigLabel();
  });
  els.modelSelect.addEventListener("change", () => {
    state.modelKey = els.modelSelect.value;
    updateInspectors();
    updateBatchConfigLabel();
  });
  els.ensembleToggle.addEventListener("change", () => {
    state.useEnsemble = els.ensembleToggle.checked;
    els.modelSelect.disabled = state.useEnsemble;
    updateInspectors();
  });

  // Chat actions
  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    submitCurrentInput();
  });
  els.chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitCurrentInput();
    }
  });
  els.chatInput.addEventListener("input", () => {
    els.chatInput.style.height = "auto";
    const nextH = Math.min(els.chatInput.scrollHeight, 130);
    els.chatInput.style.height = nextH + "px";
    els.chatInput.style.overflowY = els.chatInput.scrollHeight > 130 ? "auto" : "hidden";
  });

  els.btnNewCase.addEventListener("click", handleNewCase);
  els.btnClearChat.addEventListener("click", handleClearChat);

  // Quick symptom drawer
  els.btnToggleSymptoms.addEventListener("click", () => {
    const collapsed = els.quickDrawer.classList.toggle("is-collapsed");
    els.btnToggleSymptoms.setAttribute("aria-expanded", String(!collapsed));
  });
  els.btnClearPicks.addEventListener("click", () => {
    state.pickedSymptoms.clear();
    renderQuickSymptoms();
    syncAllSelectedToInput();
  });
  els.btnSendPicks.addEventListener("click", () => {
    submitCurrentInput();
  });

  // Tab 2 filters
  els.expDatasetFilter.addEventListener("change", renderExperimentsChartAndTable);
  els.expDummyToggle.addEventListener("change", renderExperimentsChartAndTable);
  els.cmDatasetSelect.addEventListener("change", updateConfusionMatrixImage);
  els.cmModelSelect.addEventListener("change", updateConfusionMatrixImage);

  // Tab 3 batch controls
  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.batchMode = btn.dataset.batchMode;
      document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
      $("batch-mode-text-pane").hidden = state.batchMode !== "text";
      $("batch-mode-csv-pane").hidden = state.batchMode !== "csv";
    });
  });

  els.batchCsvFile.addEventListener("change", () => {
    const f = els.batchCsvFile.files?.[0];
    els.csvFileLabel.innerHTML = f
      ? `Đã chọn: <strong>${escapeHtml(f.name)}</strong> (${Math.round(f.size / 1024)} KB)`
      : `Kéo thả hoặc bấm để chọn tệp <strong>.csv</strong>`;
  });

  $("btn-run-batch").addEventListener("click", handleRunBatch);
  $("btn-batch-reset").addEventListener("click", handleResetBatch);
  $("btn-export-csv").addEventListener("click", exportBatchCsv);
  $("btn-export-json").addEventListener("click", exportBatchJson);
}

function switchTab(tabName) {
  document.querySelectorAll(".nav-pill").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  });

  document.querySelectorAll(".tab-panel").forEach((panel) => {
    const active = panel.id === `panel-${tabName}`;
    panel.classList.toggle("is-active", active);
    panel.hidden = !active;
  });

  if (tabName === "experiments" && state.expChart) {
    state.expChart.resize();
  }
}

function populateSelectors() {
  const { datasets, models } = state.config;
  const dsEntries = Object.entries(datasets);
  const mdEntries = Object.entries(models);

  const dsOptionsHtml = dsEntries
    .map(([k, v]) => `<option value="${escapeHtml(k)}">${escapeHtml(v.ten_hien_thi || v.ten_ngan)}</option>`)
    .join("");
  const mdOptionsHtml = mdEntries
    .map(([k, label]) => `<option value="${escapeHtml(k)}">${escapeHtml(label)}</option>`)
    .join("");

  els.datasetSelect.innerHTML = dsOptionsHtml;
  els.datasetSelect.value = state.datasetKey;

  els.modelSelect.innerHTML = mdOptionsHtml;
  els.modelSelect.value = state.modelKey;

  els.expDatasetFilter.innerHTML =
    `<option value="all">Tất cả bộ dữ liệu</option>` + dsOptionsHtml;
  els.cmDatasetSelect.innerHTML = dsOptionsHtml;
  els.cmModelSelect.innerHTML = mdOptionsHtml;
}

/* ============================================================
   TAB 1: CHAT & DIAGNOSTIC INSPECTOR
   ============================================================ */
function renderQuickSymptoms() {
  const list = state.config?.quick_symptoms || [];
  els.quickGrid.innerHTML = list
    .map((sym) => {
      const picked = state.pickedSymptoms.has(sym) ? "is-picked" : "";
      return `<button type="button" class="sym-pick-btn ${picked}" data-sym="${escapeHtml(sym)}">${escapeHtml(sym)}</button>`;
    })
    .join("");

  els.quickGrid.querySelectorAll(".sym-pick-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = btn.dataset.sym;
      if (state.pickedSymptoms.has(s)) state.pickedSymptoms.delete(s);
      else state.pickedSymptoms.add(s);
      renderQuickSymptoms();
      syncAllSelectedToInput();
    });
  });

  const count = state.pickedSymptoms.size;
  els.pickedBadge.textContent = String(count);
  els.pickedBadge.classList.toggle("is-hidden", count === 0);
  if (els.btnSendPicks) {
    els.btnSendPicks.classList.add("is-hidden");
  }
}

function renderChatStream() {
  if (!state.messages.length) {
    const samples = state.config?.sample_questions || [];
    const sampleCards = samples
      .map(
        (item, idx) => `
        <button type="button" class="sample-case-btn" data-sample-idx="${idx}">
          <span class="sample-case-kicker">Ca tham khảo 0${idx + 1}</span>
          <span class="sample-case-title">${escapeHtml(item.nhan)}</span>
          <span class="sample-case-preview">${escapeHtml(item.noi_dung)}</span>
        </button>`
      )
      .join("");

    els.chatStream.innerHTML = `
      <div class="welcome-canvas">
        <div class="welcome-hero">
          <div class="welcome-badge-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none"><path d="M12 2l8 3.2v6c0 5.1-3.4 9.6-8 11.3C7.4 20.8 4 16.3 4 11.2v-6L12 2z" stroke="currentColor" stroke-width="2"/><path d="M12 8.5v7M8.5 12h7" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          </div>
          <h2>Bắt đầu phiên đối chiếu triệu chứng</h2>
          <p>Nhập tự nhiên bằng tiếng Việt hoặc tiếng Anh, hoặc chọn nhanh một ca mẫu bên dưới để kiểm tra ngay.</p>
        </div>
        <div class="sample-bento-grid">${sampleCards}</div>
      </div>`;

    els.chatStream.querySelectorAll(".sample-case-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.sampleIdx);
        const text = state.config?.sample_questions?.[idx]?.noi_dung;
        if (text) sendChatMessage(text);
      });
    });
    return;
  }

  els.chatStream.innerHTML = state.messages
    .map((msg, index) => (msg.role === "user" ? buildUserBubbleHtml(msg) :
      buildAssistantCardHtml(msg, state.dialogueState?.active && index === state.messages.length - 1)))
    .join("");

  bindClarifyingButtons();
  scrollToBottom();
}

function buildUserBubbleHtml(msg) {
  return `
    <div class="msg-user-wrap">
      <div class="msg-user-bubble">${escapeHtml(msg.content).replace(/\n/g, "<br>")}</div>
      ${msg.timestamp ? `<span class="msg-time">${escapeHtml(msg.timestamp)}</span>` : ""}
    </div>`;
}

function buildClarifyAnswerSamples(questions, clarificationItems) {
  const answers = [];
  const seen = new Set();
  const addAns = (label, text, group = "") => {
    const key = text.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    answers.push({ label, text, group });
  };

  (questions || []).forEach((q, idx) => {
    const lower = String(q || "").toLowerCase();
    const isYesNo = clarificationItems?.[idx]?.kind === "yes_no";
    if (isYesNo) {
      const n = idx + 1;
      addAns(`${n}: Có`, `${n}: có`, `question-${n}`);
      addAns(`${n}: Không`, `${n}: không`, `question-${n}`);
      return;
    }
    if (lower.includes("ho khan") || lower.includes("có đờm")) {
      addAns("Ho khan", "ho khan");
      addAns("Ho có đờm", "ho có đờm");
    }
    if (lower.includes("khó thở")) {
      addAns("Có khó thở", "có khó thở", "breathlessness");
      addAns("Không khó thở", "không khó thở", "breathlessness");
    }
    if (lower.includes("tức ngực")) {
      addAns("Có tức ngực", "có tức ngực");
    }
    if (lower.includes("bắt đầu từ khi nào") || lower.includes("kéo dài")) {
      addAns("Mới bị 1-2 ngày", "mới bị 1-2 ngày trước");
      addAns("Khoảng 3-5 ngày", "bị khoảng 3-5 ngày trước");
      addAns("Hơn 1 tuần", "kéo dài hơn 1 tuần");
    }
    if (lower.includes("sốt")) {
      addAns("Có sốt cao", "sốt cao", "fever");
      addAns("Không sốt", "không sốt", "fever");
    }
    if (lower.includes("chảy mũi") || lower.includes("hắt hơi")) {
      addAns("Có sổ mũi", "sổ mũi");
      addAns("Có hắt hơi", "hắt hơi");
    }
    if (lower.includes("đau họng")) {
      addAns("Có đau họng", "đau họng");
    }
    if (lower.includes("buồn nôn") || lower.includes("tiêu chảy")) {
      addAns("Có buồn nôn", "buồn nôn");
      addAns("Có tiêu chảy", "tiêu chảy");
    }
  });
  return answers.slice(0, 8);
}

function buildAssistantCardHtml(msg, isCurrentTurn) {
  const disabled = isCurrentTurn ? "" : " disabled";
  const s = msg.structured;
  if (!s) {
    return `<div class="diagnosis-card"><p>${escapeHtml(msg.content)}</p></div>`;
  }

  const chips = [];
  if (s.nmt_english_text) {
    chips.push(`<span class="chip-item chip-nmt">NMT (EN): ${escapeHtml(s.nmt_english_text)}</span>`);
  }
  (s.vi_matches || []).forEach((m) => chips.push(`<span class="chip-item">${escapeHtml(m)}</span>`));
  (s.matched_tabular_features || []).forEach((f) =>
    chips.push(`<span class="chip-item chip-feat">Đặc trưng: ${escapeHtml(f)}</span>`)
  );
  if (!chips.length) {
    chips.push(`<span class="chip-item chip-feat">Chưa trích xuất được đặc trưng khớp</span>`);
  }

  let alertsHtml = "";
  if (s.red_flag_detected) {
    alertsHtml += `<div class="alert-banner alert-danger"><strong>Cảnh báo dấu hiệu nguy hiểm:</strong> Có dấu hiệu cần thăm khám cấp cứu hoặc đến cơ sở y tế ngay, không nên tự theo dõi tại nhà.</div>`;
  }
  if (s.is_treatment_request) {
    alertsHtml += `<div class="alert-banner alert-warn"><strong>Giới hạn điều trị / dùng thuốc:</strong> Hệ thống chỉ đối chiếu triệu chứng tham khảo, không kê đơn thuốc hay hướng dẫn liều dùng.</div>`;
  }

  let mainSectionHtml = "";
  const reason = s.reason || "";
  if (reason === "general_info_query") {
    mainSectionHtml = `<div class="alert-banner alert-info"><strong>Câu hỏi kiến thức y khoa chung:</strong> Nếu bạn hoặc người thân đang có triệu chứng thực tế, hãy mô tả trực tiếp triệu chứng đang gặp.</div>`;
  } else if (reason === "past_resolved_only") {
    mainSectionHtml = `<div class="alert-banner alert-info"><strong>Triệu chứng đã hết / tiền sử:</strong> Hệ thống ghi nhận triệu chứng bạn nêu đã hết nên chưa đủ biểu hiện đang diễn tiến để đối chiếu.</div>`;
  } else if (reason === "folk_concept_needs_symptoms") {
    mainSectionHtml = `<div class="alert-banner alert-info"><strong>Cần triệu chứng cụ thể:</strong> Các khái niệm dân gian (<em>nóng trong, gan yếu, trúng gió...</em>) không nằm trong nhãn bệnh. Hãy mô tả triệu chứng thực tế như sốt, đau đầu, phát ban...</div>`;
  } else if (reason === "unsupported_zero_train_features") {
    mainSectionHtml = `<div class="alert-banner alert-warn"><strong>Triệu chứng ngoài dữ liệu huấn luyện:</strong> Đặc trưng <code>${escapeHtml((s.unsupported_features || []).join(", "))}</code> không có mẫu dương trong tập Train của bộ này.</div>`;
  } else if (reason === "out_of_scope_low_confidence") {
    mainSectionHtml = `<div class="alert-banner alert-warn"><strong>Chưa đủ cơ sở đối chiếu:</strong> Phân bố điểm chưa đủ rõ để gợi ý bệnh trong bộ dữ liệu này.</div>`;
  } else if (reason === "out_of_scope_specialty") {
    mainSectionHtml = `<div class="alert-banner alert-warn"><strong>Ngoài phạm vi dữ liệu:</strong> Bộ dữ liệu hiện tại chưa hỗ trợ mô tả này.</div>`;
  } else if (reason === "insufficient_evidence") {
    mainSectionHtml = `<div class="alert-banner alert-warn"><strong>Chưa đủ cơ sở để trả kết quả tham khảo:</strong> Các thông tin đã ghi nhận vẫn chưa đủ để phân biệt các khả năng.</div>`;
  } else if (reason === "tabular_needs_clarification" || reason === "text_needs_clarification") {
    mainSectionHtml = `<div class="alert-banner alert-info"><strong>Cần thêm thông tin triệu chứng:</strong> Hãy mô tả thêm triệu chứng đi kèm hoặc trả lời các câu hỏi bên dưới.</div>`;
  } else if (reason === "subject_switch_confirmation") {
    mainSectionHtml = `<div class="alert-banner alert-info"><strong>Phát hiện chuyển người bệnh:</strong> Hãy bấm nút <strong>Ca mới</strong> ở thanh công cụ phía trên trước khi nhập triệu chứng cho người khác để tránh trộn lẫn dữ liệu.</div>`;
  } else if (reason === "uncertain_only") {
    mainSectionHtml = `<div class="alert-banner alert-info"><strong>Thông tin chưa chắc chắn:</strong> Hãy bổ sung các triệu chứng bạn đang cảm nhận rõ ràng để đối chiếu chính xác hơn.</div>`;
  } else if (s.no_feature_matched) {
    mainSectionHtml = `<div class="alert-banner alert-warn"><strong>Chưa đủ triệu chứng khớp:</strong> Hãy mô tả chi tiết hơn bằng tiếng Việt/Anh hoặc chuyển sang bộ <strong>Symptom2Disease</strong>.</div>`;
  } else if (s.predictions && s.predictions.length) {
    const top1 = s.predictions[0];
    const pct = top1.confidence != null ? Math.max(0, Math.min(100, Number(top1.confidence))) : 0;
    const radius = 30;
    const circumference = 2 * Math.PI * radius;
    const dashOffset = circumference * (1 - pct / 100);
    const pctLabel = top1.confidence != null ? `${pct.toFixed(1)}%` : "N/A";

    mainSectionHtml = `
      <div class="diag-hero-box">
        <div class="confidence-ring" aria-label="Điểm khớp mô hình ${pctLabel}">
          <svg viewBox="0 0 72 72">
            <circle class="ring-bg" cx="36" cy="36" r="${radius}"></circle>
            <circle class="ring-fg" cx="36" cy="36" r="${radius}" stroke-dasharray="${circumference.toFixed(2)}" stroke-dashoffset="${dashOffset.toFixed(2)}"></circle>
          </svg>
          <span class="ring-label">${pctLabel}</span>
        </div>
        <div class="diag-hero-content">
          <h3 class="diag-disease-title">${escapeHtml(top1.disease_vi)} <span class="diag-disease-en">(${escapeHtml(top1.disease_en)})</span></h3>
          <p class="diag-disease-desc">${escapeHtml(top1.description_vi)}</p>
          <p class="diag-disease-desc">Điểm mô hình dùng để xếp hạng gợi ý tham khảo.</p>
        </div>
      </div>`;

    if (s.low_confidence_warning) {
      mainSectionHtml += `<div class="alert-banner alert-warn"><strong>Lưu ý độ tin cậy thấp:</strong> Mức độ khớp hiện còn thấp hoặc khá cân bằng giữa nhiều khả năng.</div>`;
    }

    if (s.predictions.length > 1) {
      const others = s.predictions
        .slice(1, 3)
        .map((p) => {
          const val = p.confidence != null ? Number(p.confidence) : 0;
          return `
            <div class="diff-card">
              <div class="diff-row">
                <span>${escapeHtml(p.disease_vi)}</span>
                <span class="diff-score">${val.toFixed(2)}%</span>
              </div>
              <div class="diff-bar-track"><div class="diff-bar-fill" style="width:${Math.min(100, val).toFixed(1)}%"></div></div>
            </div>`;
        })
        .join("");
      mainSectionHtml += `<div class="diff-grid">${others}</div>`;
    }

  }
  const top1ConfVal = s.predictions?.[0]?.confidence != null ? Number(s.predictions[0].confidence) : null;
  const shouldShowSuggested =
    Array.isArray(s.suggested_symptoms) &&
    s.suggested_symptoms.length > 0 &&
    (reason === "text_needs_clarification" ||
      reason === "tabular_needs_clarification" ||
      s.low_confidence_warning ||
      (top1ConfVal !== null && top1ConfVal < 75));

  if (shouldShowSuggested) {
    const symBtns = s.suggested_symptoms
      .map(
        (sym) =>
          `<button type="button" class="sym-suggest-btn" data-sym="${escapeHtml(sym)}"${disabled}>+ ${escapeHtml(sym)}</button>`
      )
      .join("");
    mainSectionHtml += `
      <div class="sym-suggest-box">
        <div class="sym-suggest-header">
          <p class="sym-suggest-title">Triệu chứng mẫu thường đi kèm (bấm để thêm vào ô nhập bên dưới):</p>
        </div>
        <div class="sym-suggest-grid">${symBtns}</div>
      </div>`;
  }

  if (s.clarifying_questions && s.clarifying_questions.length) {
    const qBtns = s.clarifying_questions
      .map((q, index) => {
        const numbered = s.clarification_items?.[index]?.kind === "yes_no" ? index + 1 : "";
        return `<button type="button" class="clarify-pill-btn" data-clarify="${escapeHtml(q)}" data-question-number="${numbered}"${disabled}>${numbered ? `${numbered}. ` : ""}${escapeHtml(q)}</button>`;
      })
      .join("");
    const sampleAnswers = buildClarifyAnswerSamples(s.clarifying_questions, s.clarification_items);
    const ansBtnsHtml = sampleAnswers.length
      ? `
        <p class="clarify-sub-label">Mẫu câu trả lời nhanh (bấm để thêm vào ô nhập bên dưới):</p>
        <div class="clarify-actions clarify-answer-list">
          ${sampleAnswers
            .map(
              (a) =>
                `<button type="button" class="clarify-answer-btn" data-answer-text="${escapeHtml(a.text)}" data-answer-group="${a.group}" aria-pressed="false"${disabled}>${escapeHtml(a.label)}</button>`
            )
            .join("")}
        </div>`
      : "";
    mainSectionHtml += `
      <div class="clarify-box">
        <div class="clarify-header-row">
          <p class="clarify-title">Bổ sung nhanh thông tin để làm rõ:</p>
        </div>
        <div class="clarify-actions">${qBtns}</div>
        ${ansBtnsHtml}
      </div>`;
  }

  const isClarifyOnly = reason === "tabular_needs_clarification" || reason === "text_needs_clarification";
  const footerMeta = isClarifyOnly
    ? (msg.timestamp ? `${escapeHtml(msg.timestamp)} · Kết quả tham khảo` : "Kết quả tham khảo")
    : `${escapeHtml(s.disclaimer)}${msg.timestamp ? ` · ${escapeHtml(msg.timestamp)}` : ""}`;

  return `
    <article class="diagnosis-card${isClarifyOnly ? " is-compact-clarify" : ""}">
      <div class="diag-top-row">
        <span class="diag-kicker">Kết quả đối chiếu lâm sàng</span>
        <span class="diag-meta-tag">${escapeHtml(s.dataset_name)} · ${escapeHtml(s.model_name)} · ${escapeHtml(s.inference_ms)} ms</span>
      </div>
      <div class="chip-row">${chips.join("")}</div>
      ${alertsHtml}
      ${mainSectionHtml}
      <div class="msg-time">${footerMeta}</div>
    </article>`;
}

function syncAllSelectedToInput() {
  const pickedItems = [];
  const seen = new Set();
  const pushUnique = (text) => {
    const clean = String(text || "").trim();
    if (!clean) return;
    const key = clean.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    pickedItems.push(clean);
  };

  els.chatStream.querySelectorAll(".sym-suggest-btn.is-selected").forEach((b) => pushUnique(b.dataset.sym));
  els.chatStream.querySelectorAll(".clarify-answer-btn.is-selected").forEach((b) => pushUnique(b.dataset.answerText));
  state.pickedSymptoms.forEach((s) => pushUnique(s));

  const prevAuto = els.chatInput.dataset.autoText || "";
  let manualPart = els.chatInput.value;
  if (prevAuto && manualPart.endsWith(prevAuto)) {
    manualPart = manualPart.slice(0, manualPart.length - prevAuto.length).replace(/[,.\s]+$/g, "");
  } else if (prevAuto && manualPart === prevAuto) {
    manualPart = "";
  }

  const nextAuto = pickedItems.join(", ");
  els.chatInput.dataset.autoText = nextAuto;

  if (manualPart && nextAuto) {
    els.chatInput.value = `${manualPart}, ${nextAuto}`;
  } else {
    els.chatInput.value = manualPart || nextAuto;
  }

  els.chatInput.style.height = "auto";
  const nextH = Math.min(els.chatInput.scrollHeight, 130);
  els.chatInput.style.height = nextH + "px";
  els.chatInput.style.overflowY = els.chatInput.scrollHeight > 130 ? "auto" : "hidden";
}

function bindClarifyingButtons() {
  els.chatStream.querySelectorAll(".clarify-pill-btn:enabled").forEach((btn) => {
    btn.addEventListener("click", () => {
      const q = btn.dataset.clarify || "";
      els.chatInput.placeholder = `Trả lời gợi ý: ${q}`;
      if (btn.dataset.questionNumber) {
        els.chatInput.value = `${btn.dataset.questionNumber}: `;
      } else if (/\b(?:có|không)\?/i.test(q) && !/\bhay\b|\bhoặc\b/i.test(q)) {
        els.chatInput.value = "Có";
      }
      els.chatInput.focus();
    });
  });

  els.chatStream.querySelectorAll(".clarify-answer-btn:enabled, .sym-suggest-btn:enabled").forEach((btn) => {
    btn.addEventListener("click", () => {
      const selected = btn.classList.toggle("is-selected");
      const group = btn.dataset.answerGroup;
      if (selected && group) {
        btn.closest(".clarify-answer-list").querySelectorAll(".clarify-answer-btn.is-selected").forEach((other) => {
          if (other !== btn && other.dataset.answerGroup === group) {
            other.classList.remove("is-selected");
            other.setAttribute("aria-pressed", "false");
          }
        });
      }
      if (btn.hasAttribute("aria-pressed")) btn.setAttribute("aria-pressed", String(selected));
      syncAllSelectedToInput();
      els.chatInput.focus();
    });
  });
}

function scrollToBottom() {
  els.chatStream.scrollTop = els.chatStream.scrollHeight;
}

function resetChatInput() {
  els.chatInput.value = "";
  els.chatInput.dataset.autoText = "";
  els.chatInput.placeholder = DEFAULT_CHAT_PLACEHOLDER;
  els.chatInput.style.height = "auto";
  state.pickedSymptoms.clear();
  renderQuickSymptoms();
  if (!els.quickDrawer.classList.contains("is-collapsed")) {
    els.quickDrawer.classList.add("is-collapsed");
    els.btnToggleSymptoms.setAttribute("aria-expanded", "false");
  }
}

async function submitCurrentInput() {
  if (state.isSending) return;
  const fullText = els.chatInput.value.trim();
  if (!fullText) return;
  resetChatInput();
  await sendChatMessage(fullText);
}

async function sendChatMessage(text) {
  if (state.isSending) return;
  state.isSending = true;
  els.btnSend.disabled = true;
  els.btnSend.querySelector("span").textContent = "Đang xử lý...";

  // Hiển thị ngay tin nhắn người dùng để phản hồi tức thì
  const tempUser = { timestamp: "", role: "user", content: text };
  state.messages.push(tempUser);
  renderChatStream();

  try {
    const payload = await apiJson("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        dataset_key: state.datasetKey,
        model_key: state.modelKey,
        use_ensemble: state.useEnsemble,
        session_id: state.sessionId,
      }),
    });

    state.messages[state.messages.length - 1] = payload.user_message;
    state.messages.push(payload.assistant_message);
    state.dialogueState = payload.dialogue_state;
    renderChatStream();
    updateInspectors();

    const latestCard = els.chatStream.lastElementChild;
    animateElement(latestCard);
  } catch (err) {
    state.messages.push({
      timestamp: "",
      role: "assistant",
      content: `Lỗi xử lý: ${err.message}`,
    });
    renderChatStream();
  } finally {
    state.isSending = false;
    els.btnSend.disabled = false;
    els.btnSend.querySelector("span").textContent = "Phân tích";
    els.chatInput.focus();
  }
}

async function handleNewCase() {
  if (state.isSending) return;
  state.isSending = true;
  els.btnNewCase.disabled = true;
  els.btnClearChat.disabled = true;
  els.btnSend.disabled = true;
  try {
    const res = await apiJson("/api/chat/new-case", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: state.sessionId }),
    });
    state.dialogueState = res.dialogue_state;
    resetChatInput();
    renderChatStream();
    updateInspectors();
  } catch (err) {
    console.error(err);
  } finally {
    state.isSending = false;
    els.btnNewCase.disabled = false;
    els.btnClearChat.disabled = false;
    els.btnSend.disabled = false;
    els.chatInput.focus();
  }
}

async function handleClearChat() {
  if (state.isSending) return;
  try {
    const res = await apiJson(`/api/history?session_id=${encodeURIComponent(state.sessionId)}`, {
      method: "DELETE",
    });
    state.messages = [];
    state.dialogueState = res.dialogue_state;
    resetChatInput();
    renderChatStream();
    updateInspectors();
  } catch (err) {
    console.error(err);
  }
}

function updateInspectors() {
  // 1. Global status badge
  const avail = state.config?.available_models?.[state.datasetKey] || [];
  const isReady = avail.includes(state.modelKey);
  els.globalStatusText.textContent = isReady ? "100% Offline · Sẵn sàng" : "Thiếu tệp mô hình";

  // 2. Active case telemetry
  const d = state.dialogueState;
  if (!d || !d.active) {
    els.caseTurnPill.textContent = "Chưa bắt đầu";
    els.caseInspectorBody.innerHTML = `<p class="muted-empty">Hệ thống đang chờ lượt mô tả đầu tiên để ghi nhận triệu chứng khẳng định và phủ định qua nhiều lượt hỏi.</p>`;
  } else {
    els.caseTurnPill.textContent = `Lượt ${d.turn_count}`;
    const pos = (d.current_clauses || []).map((c) => `<span class="chip-item">${escapeHtml(c)}</span>`).join("");
    const neg = (d.negated_clauses || []).map((c) => `<span class="chip-item chip-feat">Không: ${escapeHtml(c)}</span>`).join("");
    const unc = (d.uncertain_clauses || []).map((c) => `<span class="chip-item chip-nmt">Chưa rõ: ${escapeHtml(c)}</span>`).join("");
    els.caseInspectorBody.innerHTML = `
      <div class="case-section-label">Triệu chứng đang theo dõi</div>
      <div class="chip-row">${pos || '<span class="muted-empty">Chưa có</span>'}</div>
      ${neg ? `<div class="case-section-label">Đã phủ định</div><div class="chip-row">${neg}</div>` : ""}
      ${unc ? `<div class="case-section-label">Chưa rõ</div><div class="chip-row">${unc}</div>` : ""}
    `;
  }

  // 3. Model telemetry from real 09_ket_qua/
  const dsMeta = state.config?.datasets?.[state.datasetKey];
  const counts = dsMeta?.split_rows;
  const sampleTotal = counts && (counts.train + counts.val + counts.test);
  $("dataset-desc-note").textContent = [dsMeta?.mo_ta,
    sampleTotal ? `${sampleTotal.toLocaleString("vi-VN")} mẫu trong phiên bản đã huấn luyện.` : ""
  ].filter(Boolean).join(" ");

  const metrics = state.experiments?.metrics || [];
  const dsRows = metrics
    .filter((r) => r.dataset === state.datasetKey && r.run_id === dsMeta?.run_id && r.model !== "dummy_baseline")
    .sort((a, b) => b.test_macro_f1 - a.test_macro_f1);

  const row = dsRows.find((r) => r.model === state.modelKey);
  const rank = row ? dsRows.findIndex((r) => r.model === state.modelKey) + 1 : null;

  $("model-rank-pill").textContent = state.useEnsemble
    ? "Chế độ Hội chẩn"
    : rank
    ? `Hạng #${rank}/${dsRows.length}`
    : "Test set";

  $("stat-macro-f1").textContent = row ? row.test_macro_f1.toFixed(4) : "—";
  $("stat-top3").textContent = row ? `${(row.test_top3_accuracy * 100).toFixed(1)}%` : "—";
  $("stat-latency").textContent = row ? `${row.model_single_query_median_ms.toFixed(2)} ms` : "—";
  $("stat-classes").textContent = dsMeta?.num_classes ? `${dsMeta.num_classes} bệnh` : "—";
}

/* ============================================================
   TAB 2: EXPERIMENTS BENTO DASHBOARD (Chart.js)
   ============================================================ */
function renderExperimentsTab() {
  if (!state.experiments) return;
  const { metrics, dataset_stats } = state.experiments;

  // Top 3 KPI Bento Cards
  const dsKeys = Object.keys(state.config?.datasets || {});
  $("exp-kpi-row").innerHTML = dsKeys
    .map((dsKey) => {
      const dsRows = metrics
        .filter((r) => r.dataset === dsKey && r.model !== "dummy_baseline")
        .sort((a, b) => b.test_macro_f1 - a.test_macro_f1);
      const best = dsRows[0];
      const stats = (dataset_stats || []).find((s) => s.dataset === dsKey);
      return `
        <div class="kpi-bento-card">
          <div class="kpi-ds-name">${escapeHtml(state.config.datasets[dsKey].ten_ngan)}</div>
          <div class="kpi-score">${best ? best.test_macro_f1.toFixed(4) : "—"}</div>
          <div class="kpi-winner">
            Tốt nhất: <strong>${best ? escapeHtml(best.model_name) : "—"}</strong>
            ${stats ? ` · ${stats.clean_rows.toLocaleString("vi-VN")} mẫu · ${stats.num_classes} bệnh` : ""}
          </div>
        </div>`;
    })
    .join("");

  // Dataset stats table
  const statsBody = document.querySelector("#exp-stats-table tbody");
  statsBody.innerHTML = (dataset_stats || [])
    .map((s) => {
      const removed =
        (s.exact_duplicates_removed || 0) +
        (s.near_duplicates_removed || 0) +
        (s.conflicting_vectors_merged || 0);
      return `
        <tr>
          <td><strong>${escapeHtml(s.dataset_name)}</strong></td>
          <td>${s.group === "nhom_text" ? "Văn bản" : "Bảng (0/1)"}</td>
          <td class="num">${Number(s.raw_rows).toLocaleString("vi-VN")}</td>
          <td class="num">${Number(removed).toLocaleString("vi-VN")}</td>
          <td class="num"><strong>${Number(s.clean_rows).toLocaleString("vi-VN")}</strong></td>
          <td class="num">${s.num_classes}</td>
          <td>${s.train_rows} / ${s.val_rows} / ${s.test_rows}</td>
          <td class="num">${s.leakage_overlap_rows}</td>
        </tr>`;
    })
    .join("");

  renderExperimentsChartAndTable();
  updateConfusionMatrixImage();
}

function renderExperimentsChartAndTable() {
  const dsFilter = els.expDatasetFilter.value;
  const showDummy = els.expDummyToggle.checked;

  let rows = [...(state.experiments?.metrics || [])];
  if (dsFilter !== "all") rows = rows.filter((r) => r.dataset === dsFilter);
  if (!showDummy) rows = rows.filter((r) => r.model !== "dummy_baseline");

  // Table
  const tbody = document.querySelector("#exp-metrics-table tbody");
  tbody.innerHTML = rows
    .map(
      (r) => `
      <tr class="${r.is_best ? "is-best-row" : ""}">
        <td>${escapeHtml(r.dataset_name)}</td>
        <td>${escapeHtml(r.model_name)}${r.is_best ? " ★" : ""}</td>
        <td class="num">${Number(r.test_macro_f1).toFixed(4)}</td>
        <td class="num">${Number(r.test_accuracy).toFixed(4)}</td>
        <td class="num">${Number(r.test_top3_accuracy).toFixed(4)}</td>
        <td class="num">${Number(r.test_log_loss).toFixed(4)}</td>
        <td class="num">${Number(r.test_brier_score).toFixed(4)}</td>
        <td class="num">${Number(r.test_ece_10bins).toFixed(4)}</td>
        <td class="num">${Number(r.fit_winner_time_s).toFixed(3)}</td>
        <td class="num">${Number(r.model_single_query_median_ms).toFixed(2)}</td>
      </tr>`
    )
    .join("");

  // Chart.js Grouped Bar Chart
  if (typeof Chart === "undefined") return;
  const ctx = $("exp-chart-canvas").getContext("2d");
  const modelNames = [...new Set(rows.map((r) => r.model_name))];
  const datasetNames = [...new Set(rows.map((r) => r.dataset_name))];
  const palette = ["#047857", "#0d9488", "#38bdf8"];

  const datasets = datasetNames.map((dsName, idx) => ({
    label: dsName,
    backgroundColor: palette[idx % palette.length],
    borderRadius: 6,
    data: modelNames.map((mName) => {
      const match = rows.find((r) => r.dataset_name === dsName && r.model_name === mName);
      return match ? Number(match.test_macro_f1) : 0;
    }),
  }));

  if (state.expChart) state.expChart.destroy();
  state.expChart = new Chart(ctx, {
    type: "bar",
    data: { labels: modelNames, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "bottom" },
      },
      scales: {
        y: { beginAtZero: true, max: 1, title: { display: true, text: "Macro F1 (Test)" } },
      },
    },
  });
}

function updateConfusionMatrixImage() {
  const ds = els.cmDatasetSelect.value;
  const md = els.cmModelSelect.value;
  els.cmImage.src = `/api/experiments/image/confusion_matrix/${encodeURIComponent(ds)}?model_key=${encodeURIComponent(md)}`;
}

/* ============================================================
   TAB 3: BATCH PIPELINE
   ============================================================ */
function updateBatchConfigLabel() {
  const dsName = state.config?.datasets?.[state.datasetKey]?.ten_ngan || state.datasetKey;
  const mdName = state.config?.models?.[state.modelKey] || state.modelKey;
  $("batch-active-config-label").innerHTML = `Cấu hình: <strong>${escapeHtml(dsName)}</strong> · <strong>${escapeHtml(mdName)}</strong>`;
  els.btnSampleCsv.href = `/api/batch/sample/${encodeURIComponent(state.datasetKey)}`;
}

async function handleRunBatch() {
  const btn = $("btn-run-batch");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Đang chạy dự đoán...";

  try {
    let payload;
    if (state.batchMode === "text") {
      const lines = els.batchTextarea.value
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      payload = await apiJson("/api/batch/text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset_key: state.datasetKey,
          model_key: state.modelKey,
          lines,
        }),
      });
    } else {
      const file = els.batchCsvFile.files?.[0];
      if (!file) throw new Error("Vui lòng chọn một tệp CSV trước khi chạy.");
      const formData = new FormData();
      formData.append("dataset_key", state.datasetKey);
      formData.append("model_key", state.modelKey);
      formData.append("file", file);
      payload = await apiJson("/api/batch/csv", { method: "POST", body: formData });
    }

    state.batchResult = payload;
    renderBatchResults(payload);
  } catch (err) {
    $("batch-table-wrap").innerHTML = `<div class="alert-banner alert-danger">${escapeHtml(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.querySelector("span").textContent = "Chạy dự đoán hàng loạt";
  }
}

function renderBatchResults(payload) {
  $("batch-result-subtitle").textContent = `Đã xử lý ${payload.total} dòng bằng ${payload.dataset_name} · ${payload.model_name}`;
  $("batch-kpi-total").textContent = String(payload.total);
  $("batch-kpi-ok").textContent = String(payload.ok_count);
  $("batch-kpi-rej").textContent = String(payload.rejected_count);
  $("batch-kpi-strip").hidden = false;
  $("batch-export-actions").hidden = false;

  const rows = payload.rows || [];
  if (!rows.length) {
    $("batch-table-wrap").innerHTML = `<p class="muted-empty">Không có dòng kết quả nào.</p>`;
    return;
  }

  const headerLabels = {
    stt: "STT",
    mo_ta_trieu_chung: "Mô tả triệu chứng",
    trang_thai: "Trạng thái",
    ly_do: "Lý do",
    trieu_chung_anh_xa: "Triệu chứng ánh xạ",
    benh_du_doan: "Bệnh dự đoán",
    diem_du_doan_pct: "Điểm (%)",
    predicted_disease: "Bệnh dự đoán",
    confidence: "Điểm (%)",
    status: "Trạng thái",
    reason: "Lý do",
  };
  const cols = Object.keys(rows[0]);
  const thead = cols.map((c) => `<th>${escapeHtml(headerLabels[c] || c)}</th>`).join("");
  const tbody = rows
    .map((r) => {
      const cells = cols
        .map((c) => {
          const val = r[c];
          if (c === "trang_thai" || c === "status") {
            const cls = val === "ok" ? "status-ok" : "status-rejected";
            return `<td><span class="status-badge ${cls}">${escapeHtml(val)}</span></td>`;
          }
          return `<td>${escapeHtml(val ?? "")}</td>`;
        })
        .join("");
      return `<tr>${cells}</tr>`;
    })
    .join("");

  $("batch-table-wrap").innerHTML = `<table class="data-table"><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table>`;
}

function handleResetBatch() {
  els.batchTextarea.value = "";
  els.batchCsvFile.value = "";
  els.csvFileLabel.innerHTML = `Kéo thả hoặc bấm để chọn tệp <strong>.csv</strong>`;
  state.batchResult = null;
  $("batch-kpi-strip").hidden = true;
  $("batch-export-actions").hidden = true;
  $("batch-result-subtitle").textContent = "Chưa chạy phân tích";
  $("batch-table-wrap").innerHTML = `<div class="empty-results-placeholder"><p>Nhập các dòng mô tả hoặc tải lên tệp CSV rồi nhấn <strong>Chạy dự đoán hàng loạt</strong> để xem kết quả tại đây.</p></div>`;
}

function exportBatchCsv() {
  if (!state.batchResult?.rows?.length) return;
  const rows = state.batchResult.rows;
  const cols = Object.keys(rows[0]);
  const escapeCsv = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => escapeCsv(r[c])).join(","))].join("\n");
  triggerDownload("\uFEFF" + csv, `ket_qua_${state.batchResult.dataset_key}_${state.batchResult.model_key}.csv`, "text/csv;charset=utf-8");
}

function exportBatchJson() {
  if (!state.batchResult?.rows?.length) return;
  const json = JSON.stringify(state.batchResult.rows, null, 2);
  triggerDownload(json, `ket_qua_${state.batchResult.dataset_key}_${state.batchResult.model_key}.json`, "application/json");
}

function triggerDownload(content, filename, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

document.addEventListener("DOMContentLoaded", initApp);
