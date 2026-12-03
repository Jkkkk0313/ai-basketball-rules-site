/* 前端交互：页签切换、规则查询、场景分析、AI 解答、知识挑战、学习记录。
 * 数据与检索逻辑见 data.js / core.js；学习记录与 AI 配置存浏览器 localStorage。
 */

(function () {
  "use strict";

  const HISTORY_KEY = "ai_basketball_learning_history";
  const SETTINGS_KEY = "ai_basketball_settings";

  const DEFAULT_SETTINGS = {
    api_key: "",
    base_url: "https://ark.cn-beijing.volces.com/api/v3",
    model: "doubao-seed-2-1-lite-260915",
    temperature: "0.3",
    timeout_seconds: "90",
  };

  // ---------- 通用工具 ----------

  function loadSettings() {
    let saved = {};
    try {
      saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");
    } catch (e) {
      saved = {};
    }
    return { ...DEFAULT_SETTINGS, ...saved };
  }

  function saveSettings(settings) {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  }

  function loadHistory() {
    try {
      const data = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
      return Array.isArray(data) ? data : [];
    } catch (e) {
      return [];
    }
  }

  function recordAttempt(correct, total, missedRuleIds) {
    const history = loadHistory();
    history.push({
      timestamp: new Date().toISOString(),
      correct,
      total,
      missed_rule_ids: missedRuleIds,
    });
    const saved = history.slice(-100);
    localStorage.setItem(HISTORY_KEY, JSON.stringify(saved));
    return saved;
  }

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function el(id) {
    return document.getElementById(id);
  }

  // ---------- 页签切换 ----------

  const TABS = ["rule-lookup", "scenario", "ai-assistant", "quiz", "progress"];

  function switchTab(tabId) {
    TABS.forEach((id) => {
      el(id).classList.toggle("hidden", id !== tabId);
    });
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabId);
    });
  }

  // ---------- 规则查询 ----------

  function renderRuleCard(rule) {
    const checkpoints = rule.checkpoints
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join("");
    return `
      <div class="panel rule-card">
        <div class="kicker">${escapeHtml(rule.category)} · ${escapeHtml(rule.article)}</div>
        <div class="rule-title">${escapeHtml(rule.title)}</div>
        <p>${escapeHtml(rule.summary)}</p>
        <div class="row">
          <div>
            <h3>判断时核对</h3>
            <ul class="check-list">${checkpoints}</ul>
            <h3>比赛例子</h3>
            <p class="note">🏀 ${escapeHtml(rule.example)}</p>
          </div>
          <div>
            <h3>常见误区</h3>
            <p class="note">💡 ${escapeHtml(rule.misconception)}</p>
            <h3>规则来源说明</h3>
            <p class="caption">${escapeHtml(rule.source_note)}</p>
          </div>
        </div>
      </div>`;
  }

  function initRuleLookup() {
    const categorySelect = el("rule-category");
    CATEGORIES.forEach((cat) => {
      const opt = document.createElement("option");
      opt.value = cat;
      opt.textContent = cat;
      categorySelect.appendChild(opt);
    });

    el("rule-search-btn").addEventListener("click", () => {
      const query = el("rule-query").value.trim();
      const category = categorySelect.value;
      const pool =
        category === "全部规则"
          ? RULES
          : RULES.filter((r) => r.category === category);
      const matches = query ? searchRules(query, pool, pool.length) : [];

      const listEl = el("rule-list");
      const detailEl = el("rule-detail");
      if (query && !matches.length) {
        listEl.innerHTML =
          '<p class="warn">这句话暂时没有匹配到本地规则。试试关键词“走步”“24秒”“回场”或“技术犯规”。</p>';
        detailEl.innerHTML = "";
        return;
      }
      if (!query) {
        listEl.innerHTML = '<p class="caption">输入规则名称或动作关键词后查询。</p>';
        detailEl.innerHTML = "";
        return;
      }

      const ordered = [...matches, ...pool.filter((r) => !matches.includes(r))];
      listEl.innerHTML = `<p class="caption">找到 ${matches.length} 条相关说明。匹配来自本地关键词与规则别名。</p>`;

      const select = document.createElement("select");
      ordered.forEach((rule) => {
        const opt = document.createElement("option");
        opt.value = rule.id;
        opt.textContent = rule.title;
        select.appendChild(opt);
      });
      select.addEventListener("change", () => {
        const rule = RULES.find((r) => r.id === select.value);
        detailEl.innerHTML = rule ? renderRuleCard(rule) : "";
      });
      listEl.appendChild(select);
      detailEl.innerHTML = renderRuleCard(ordered[0]);
    });
  }

  // ---------- 场景分析 ----------

  function initScenario() {
    el("scenario-btn").addEventListener("click", () => {
      const text = el("scenario-input").value.trim();
      const out = el("scenario-out");
      if (!text) {
        out.innerHTML = '<p class="warn">请先描述比赛发生了什么。</p>';
        return;
      }
      const analysis = analyzeScenario(text, RULES);
      let html = `<div class="panel"><p class="note">${escapeHtml(analysis.summary)}</p>`;
      analysis.matches.forEach((rule) => {
        const checkpoints = rule.checkpoints
          .map((item) => `<li>${escapeHtml(item)}</li>`)
          .join("");
        html += `
          <details open>
            <summary><strong>${escapeHtml(rule.title)}</strong> · ${escapeHtml(rule.article)}</summary>
            <p>${escapeHtml(rule.summary)}</p>
            <p class="note">建议核对：</p>
            <ul class="check-list">${checkpoints}</ul>
            <p class="caption">${escapeHtml(rule.misconception)}</p>
          </details>`;
      });
      html += `<h3>想让判断更清楚，可以补充</h3><ul>`;
      analysis.nextQuestions.forEach((q) => {
        html += `<li>${escapeHtml(q)}</li>`;
      });
      html += `</ul><p class="caption">⚠️ 本模块按关键词检索知识库，不会根据完整视频或比赛事实自动作出正式裁判结论。</p></div>`;
      out.innerHTML = html;
    });
  }

  // ---------- AI 规则解答 ----------

  function buildMessages(question, contextRules) {
    let systemPrompt =
      "你是一名篮球规则学习助教，面向高中/大学课堂讲解 FIBA 篮球规则。" +
      "请根据用户描述的比赛动作，结合下方“本地规则要点”，用清晰、分步、通俗的中文讲解：" +
      "1) 可能涉及的规则；2) 判断时需要核对的要点；3) 还缺少哪些信息才能下结论。" +
      "要求：语言简洁，分点作答；不要虚构规则条文；明确说明这只是学习参考，" +
      "不替代 FIBA 正式规则、官方解释或比赛中的裁判判罚。";

    const contextLines = contextRules.slice(0, 5).map((rule) => {
      const checkpoints = (rule.checkpoints || []).join("；");
      return `- ${rule.title}（${rule.article}）：${rule.summary} 核对要点：${checkpoints}`;
    });
    const contextBlock = contextLines.length
      ? contextLines.join("\n")
      : "本地规则库暂未匹配到明确条目。";
    systemPrompt += `\n\n本地规则要点：\n${contextBlock}`;

    return [
      { role: "system", content: systemPrompt },
      { role: "user", content: question },
    ];
  }

  async function callChatComplete(messages, settings) {
    const apiKey = (settings.api_key || "").trim();
    const baseUrl = (settings.base_url || "").trim().replace(/\/$/, "");
    const model = (settings.model || "").trim();
    let temperature = 0.3;
    let timeout = 90;
    try {
      temperature = parseFloat(settings.temperature) || 0.3;
      timeout = parseInt(settings.timeout_seconds, 10) || 90;
    } catch (e) {
      temperature = 0.3;
      timeout = 90;
    }

    if (!apiKey) {
      return { ok: false, error: "尚未配置 API 密钥。请在下方接入设置里填入密钥。" };
    }

    const endpoint = `${baseUrl}/chat/completions`;
    const body = JSON.stringify({
      model,
      messages,
      temperature,
      stream: false,
    });

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout * 1000);

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${apiKey}`,
        },
        body,
        signal: controller.signal,
      });
      const raw = await resp.text();
      let data;
      try {
        data = JSON.parse(raw);
      } catch (e) {
        return { ok: false, error: `解析模型返回失败：${resp.status}。请核对接口兼容性。` };
      }
      const text = (data.choices && data.choices[0] && data.choices[0].message.content || "").trim();
      if (!text) return { ok: false, error: "模型返回了空内容，请换个问题再试。" };
      return { ok: true, text, model };
    } catch (err) {
      if (err.name === "AbortError") {
        return { ok: false, error: `请求超时（${timeout} 秒）。请检查网络或接入点。` };
      }
      return { ok: false, error: `网络连接失败：${err.message}。请检查网络或 base_url。` };
    } finally {
      clearTimeout(timer);
    }
  }

  function initAiAssistant() {
    const settings = loadSettings();
    el("ai-base-url").value = settings.base_url;
    el("ai-model").value = settings.model;
    el("ai-temperature").value = settings.temperature;
    el("ai-timeout").value = settings.timeout_seconds;
    if (settings.api_key) el("ai-key").placeholder = "已保存密钥（留空则不修改）";

    function currentSettings() {
      const saved = loadSettings();
      return {
        api_key: el("ai-key").value.trim() || saved.api_key,
        base_url: el("ai-base-url").value.trim() || DEFAULT_SETTINGS.base_url,
        model: el("ai-model").value.trim() || DEFAULT_SETTINGS.model,
        temperature: el("ai-temperature").value.trim() || DEFAULT_SETTINGS.temperature,
        timeout_seconds: el("ai-timeout").value.trim() || DEFAULT_SETTINGS.timeout_seconds,
      };
    }

    el("ai-save-settings").addEventListener("click", () => {
      saveSettings(currentSettings());
      el("ai-settings-msg").textContent = "接入设置已保存到本机浏览器。";
    });

    el("ai-btn").addEventListener("click", async () => {
      const question = el("ai-question").value.trim();
      const out = el("ai-out");
      if (!question) {
        out.innerHTML = '<p class="warn">请先描述具体的规则问题或比赛场景，再点击解答。</p>';
        return;
      }
      const current = currentSettings();
      const localMatches = searchRules(question, RULES, 5);

      let hint = "<p class=\"caption\">本地规则库匹配到的参考要点：</p><ul>";
      if (localMatches.length) {
        localMatches.forEach((rule) => {
          hint += `<li><strong>${escapeHtml(rule.title)}</strong>（${escapeHtml(rule.article)}）</li>`;
        });
      } else {
        hint = "<p class=\"caption\">本地规则库暂未匹配到明确条目，模型将依据通用规则知识作答。</p>";
      }
      hint += "</ul>";

      out.innerHTML = hint + '<p class="note">正在调用大模型接口，请稍候……</p>';
      const messages = buildMessages(question, localMatches);
      const result = await callChatComplete(messages, current);

      if (result.ok) {
        out.innerHTML =
          hint +
          `<div class="ai-answer">${escapeHtml(result.text)}</div>` +
          `<p class="caption">由模型 ${escapeHtml(result.model)} 生成，仅供课堂学习参考。</p>`;
      } else {
        out.innerHTML = hint + `<p class="error">⚠️ ${escapeHtml(result.error)}</p>`;
      }
    });
  }

  // ---------- 知识挑战 ----------

  const quizState = {
    started: false,
    index: 0,
    answers: [],
    feedback: null,
    saved: false,
  };

  function startQuiz() {
    quizState.started = true;
    quizState.index = 0;
    quizState.answers = [];
    quizState.feedback = null;
    quizState.saved = false;
  }

  function renderQuiz() {
    const out = el("quiz-out");

    if (!quizState.started) {
      out.innerHTML = `
        <div class="panel">
          <p>共 ${QUESTIONS.length} 题。每题提交后会看到答案解析。</p>
          <button class="btn" id="quiz-start">开始练习</button>
          <p class="caption">答题结果会记在这台设备的本机浏览器学习记录中，不会上传到网络。</p>
        </div>`;
      el("quiz-start").addEventListener("click", () => {
        startQuiz();
        renderQuiz();
      });
      return;
    }

    if (quizState.index >= QUESTIONS.length) {
      const result = scoreAnswers(QUESTIONS, quizState.answers);
      if (!quizState.saved) {
        recordAttempt(result.correct, result.total, result.missedRuleIds);
        quizState.saved = true;
      }
      out.innerHTML = `
        <div class="panel">
          <p class="success">本轮完成：答对 ${result.correct} / ${result.total} 题，正确率 ${result.percentage}%。</p>
          <button class="btn" id="quiz-restart">再练一轮</button>
        </div>`;
      el("quiz-restart").addEventListener("click", () => {
        startQuiz();
        renderQuiz();
      });
      return;
    }

    const question = QUESTIONS[quizState.index];
    const progressPct = Math.round((quizState.index / QUESTIONS.length) * 100);
    let html = `
      <div class="panel">
        <div class="caption">第 ${quizState.index + 1} 题 / ${QUESTIONS.length}</div>
        <div class="progress"><span style="width:${progressPct}%"></span></div>
        <h3>${escapeHtml(question.question)}</h3>`;

    if (quizState.feedback === null) {
      question.options.forEach((opt, i) => {
        const letter = "ABCD"[i];
        html += `
          <label class="option" data-index="${i}">
            <input type="radio" name="quiz-option" value="${i}" ${i === 0 ? "checked" : ""}/>
            <span>${letter}. ${escapeHtml(opt)}</span>
          </label>`;
      });
      html += `<button class="btn" id="quiz-submit">提交答案</button></div>`;
      out.innerHTML = html;

      out.querySelectorAll(".option").forEach((opt) => {
        opt.addEventListener("click", () => {
          out.querySelectorAll(".option").forEach((o) => o.classList.remove("selected"));
          opt.classList.add("selected");
          const input = opt.querySelector("input");
          if (input) input.checked = true;
        });
      });

      el("quiz-submit").addEventListener("click", () => {
        const chosen = parseInt(
          (out.querySelector("input[name=quiz-option]:checked") || {}).value || "0",
          10
        );
        quizState.answers.push(chosen);
        quizState.feedback = {
          correct: chosen === question.answer_index,
          correct_index: question.answer_index,
          explanation: question.explanation,
        };
        renderQuiz();
      });
      return;
    }

    const fb = quizState.feedback;
    if (fb.correct) {
      html += `<p class="success">答对了。</p>`;
    } else {
      const correctLetter = "ABCD"[fb.correct_index];
      html += `<p class="error">这题还要再想一想。正确答案：${correctLetter}. ${escapeHtml(question.options[fb.correct_index])}</p>`;
    }
    html += `<p class="note">📘 ${escapeHtml(fb.explanation)}</p>`;
    const last = quizState.index === QUESTIONS.length - 1;
    html += `<button class="btn" id="quiz-next">${last ? "完成本题" : "下一题"}</button></div>`;
    out.innerHTML = html;
    el("quiz-next").addEventListener("click", () => {
      quizState.index += 1;
      quizState.feedback = null;
      renderQuiz();
    });
  }

  // ---------- 学习记录 ----------

  function renderProgress() {
    const out = el("progress-out");
    const history = loadHistory();
    const ruleTitles = Object.fromEntries(RULES.map((r) => [r.id, r.title]));

    if (!history.length) {
      out.innerHTML = `
        <div class="panel">
          <p class="note">完成一次知识挑战后，这里会显示本机保存的练习记录。</p>
          <p class="caption">记录只保存在本次浏览器本地存储中；清除浏览器数据会一并删除。</p>
        </div>`;
      return;
    }

    const attempts = history.length;
    const totalCorrect = history.reduce((sum, item) => sum + Number(item.correct || 0), 0);
    const totalQuestions = history.reduce((sum, item) => sum + Number(item.total || 0), 0);
    const accuracy = totalQuestions ? Math.round((100 * totalCorrect) / totalQuestions) : 0;
    const best = Math.max(...history.map((item) => Number(item.correct || 0)), 0);

    const missedCount = {};
    history.forEach((item) => {
      (item.missed_rule_ids || []).forEach((id) => {
        missedCount[id] = (missedCount[id] || 0) + 1;
      });
    });
    const missedEntries = Object.entries(missedCount).sort((a, b) => b[1] - a[1]).slice(0, 5);

    let html = `
      <div class="stats">
        <div class="stat"><div class="stat-label">练习次数</div><div class="stat-value">${attempts}</div></div>
        <div class="stat"><div class="stat-label">累计正确率</div><div class="stat-value">${accuracy}%</div></div>
        <div class="stat"><div class="stat-label">单次最高答对</div><div class="stat-value">${best} / ${QUESTIONS.length}</div></div>
      </div>`;

    html += "<h3>建议复习</h3>";
    if (missedEntries.length) {
      html += "<ul>";
      missedEntries.forEach(([id, count]) => {
        html += `<li><strong>${escapeHtml(ruleTitles[id] || id)}</strong>：本地练习中答错 ${count} 次</li>`;
      });
      html += "</ul>";
    } else {
      html += "<p class=\"note\">暂时没有错题记录。</p>";
    }

    html += "<h3>最近练习</h3><ul>";
    [...history].slice(-8).reverse().forEach((item) => {
      const total = Number(item.total || 0);
      const correct = Number(item.correct || 0);
      const pct = total ? Math.round((100 * correct) / total) : 0;
      const ts = (item.timestamp || "").slice(0, 16).replace("T", " ");
      html += `<li>${escapeHtml(ts)}　<strong>${correct}/${total} 题</strong>　${pct}%</li>`;
    });
    html += `</ul><p class="caption">练习记录只保存在本机浏览器本地存储中。</p>`;

    out.innerHTML = html;
  }

  // ---------- 启动 ----------

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    initRuleLookup();
    initScenario();
    initAiAssistant();
    renderQuiz();
    renderProgress();
    switchTab("rule-lookup");
  });
})();
