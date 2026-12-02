/* 本地检索、场景分析与判分逻辑（由原项目 core.py 迁移，规则保持一致）。
 * 纯前端实现，不依赖后端。
 */

// 文本规范化：NFKC、转小写、删除空白与非字母数字字符。
function normalizeText(value) {
  if (!value) return "";
  const normalized = value.normalize("NFKC").toLowerCase();
  return normalized.replace(/[^\p{L}\p{N}]+/gu, "");
}

// 最长公共子序列长度（用于字符相似度兜底）。
function lcsLength(a, b) {
  const m = a.length, n = b.length;
  if (m === 0 || n === 0) return 0;
  let prev = new Array(n + 1).fill(0);
  let curr = new Array(n + 1).fill(0);
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      if (a[i - 1] === b[j - 1]) {
        curr[j] = prev[j - 1] + 1;
      } else {
        curr[j] = Math.max(prev[j], curr[j - 1]);
      }
    }
    [prev, curr] = [curr, prev];
  }
  return prev[n];
}

// 近似 SequenceMatcher 相似度：2 * LCS / (lenA + lenB)。
function similarity(a, b) {
  if (!a || !b) return 0;
  const lcs = lcsLength(a, b);
  return (2 * lcs) / (a.length + b.length);
}

// 按别名、标题、关键词重叠给规则排序，返回命中规则列表。
function searchRules(query, rules, limit = 5) {
  const normalizedQuery = normalizeText(query);
  if (!normalizedQuery) return [];

  const ranked = [];
  for (const rule of rules) {
    const aliases = (rule.aliases || []).map(normalizeText).filter(Boolean);
    const title = normalizeText(rule.title || "");
    const keywords = (rule.keywords || []).map(normalizeText).filter(Boolean);
    let score = 0;

    for (const alias of aliases) {
      if (alias && normalizedQuery.includes(alias)) {
        score = Math.max(score, 10 + Math.min(alias.length, 8));
      } else if (alias && alias.includes(normalizedQuery)) {
        score = Math.max(score, 6);
      }
    }

    if (title && title.includes(normalizedQuery)) score = Math.max(score, 12);
    if (normalizedQuery && title.includes(normalizedQuery)) score = Math.max(score, 6);

    const matchedKeywords = keywords.filter((k) => k && normalizedQuery.includes(k)).length;
    score += Math.min(matchedKeywords, 4) * 2;

    // 中文短语没有空白分词；显式词检查之后，字符相似度只作低权重兜底。
    if (score === 0) {
      const candidates = [title, ...aliases];
      const sim = Math.max(...candidates.filter(Boolean).map((t) => similarity(normalizedQuery, t)), 0);
      if (sim >= 0.55) score = Math.round(sim * 4);
    }

    if (score > 0) ranked.push({ score, rule });
  }

  ranked.sort((a, b) => b.score - a.score || a.rule.title.localeCompare(b.rule.title, "zh"));
  return ranked.slice(0, limit).map((item) => item.rule);
}

// 场景分析：复用规则检索，无匹配时返回需要补充的信息。
function analyzeScenario(description, rules, limit = 3) {
  const matches = searchRules(description, rules, limit);
  if (!matches.length) {
    return {
      status: "needs_context",
      summary: "暂时没有在本地规则库中找到明确匹配项。",
      matches: [],
      nextQuestions: [
        "补充球员当时是否控制球、球在前场还是后场。",
        "说明动作发生顺序，以及球是否已离手或触及篮圈。",
        "写出比赛计时、球权和犯规接触等关键信息。",
      ],
    };
  }
  return {
    status: "matched",
    summary: "本地关键词匹配到以下规则。匹配结果用于学习参考，不等同于正式裁判判罚。",
    matches,
    nextQuestions: [
      "动作发生前，哪支球队控制球？",
      "请按时间顺序描述球员和球的位置变化。",
      "如果涉及身体接触，请说明接触位置、方向和影响。",
    ],
  };
}

// 判分：返回答对题数、总题数、正确率、答错对应的规则 id。
function scoreAnswers(questions, answers) {
  let correct = 0;
  const missedRuleIds = [];
  questions.forEach((question, index) => {
    const answer = index < answers.length ? answers[index] : null;
    if (answer === question.answer_index) {
      correct += 1;
    } else if (question.rule_id) {
      missedRuleIds.push(question.rule_id);
    }
  });
  const total = questions.length;
  return {
    correct,
    total,
    percentage: total ? Math.round((correct * 100) / total) : 0,
    missedRuleIds,
  };
}
