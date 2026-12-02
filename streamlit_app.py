from __future__ import annotations

from collections import Counter
from datetime import datetime

import streamlit as st

from api_client import ApiRequestError, chat_completion, normalize_endpoint
from core import analyze_scenario, score_answers, search_rules
from quiz_data import QUESTIONS
from rules_data import CATEGORIES, RULES


st.set_page_config(
    page_title="篮球规则学习助手",
    page_icon="🏀",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    :root {
      --court: #0b1712;
      --panel: #13271f;
      --line: rgba(211, 232, 218, .14);
      --text: #f3f7f3;
      --muted: #b9c9be;
      --orange: #f4a640;
      --green: #b8e0c4;
    }
    .stApp {
      background: radial-gradient(ellipse at 82% 0%, #244634 0%, #12271d 30%, #0b1712 76%);
      color: var(--text);
    }
    [data-testid="stHeader"] { background: transparent; }
    .main .block-container {
      max-width: 880px;
      padding: 1.25rem 1.1rem 3rem;
    }
    h1, h2, h3, h4 { color: var(--text); letter-spacing: -.02em; }
    h1 { font-size: clamp(1.9rem, 6vw, 3rem); line-height: 1.08; }
    h2 { font-size: clamp(1.35rem, 4.5vw, 2rem); }
    p, li, label, [data-testid="stMarkdownContainer"] { color: var(--text); }
    .eyebrow {
      color: var(--orange);
      font-size: .75rem;
      font-weight: 800;
      letter-spacing: .15em;
      text-transform: uppercase;
      margin-bottom: .5rem;
    }
    .lead { color: var(--muted); font-size: 1.03rem; line-height: 1.7; }
    .badge-row { display: flex; flex-wrap: wrap; gap: .5rem; margin: .9rem 0 1.2rem; }
    .badge {
      display: inline-flex;
      align-items: center;
      border: 1px solid rgba(244,166,64,.4);
      border-radius: 999px;
      padding: .32rem .7rem;
      background: rgba(244,166,64,.09);
      color: #ffd596;
      font-size: .78rem;
      font-weight: 650;
    }
    .rule-meta { color: var(--orange); font-size: .78rem; font-weight: 750; letter-spacing: .04em; }
    .stButton > button, .stFormSubmitButton > button {
      width: 100%;
      min-height: 2.9rem;
      border-radius: 12px;
      border: 1px solid rgba(244,166,64,.45);
      background: var(--orange);
      color: #172118;
      font-weight: 750;
    }
    .stButton > button:hover, .stFormSubmitButton > button:hover {
      border-color: #ffd18a;
      background: #ffc66e;
      color: #172118;
    }
    [data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea,
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
      border-radius: 11px;
    }
    [data-testid="stMetric"] {
      border: 1px solid var(--line);
      border-radius: 14px;
      background: rgba(19,39,31,.8);
      padding: .8rem .95rem;
    }
    [data-testid="stMetricValue"] { color: var(--orange); }
    [data-testid="stExpander"] {
      border: 1px solid var(--line);
      border-radius: 13px;
      background: rgba(19,39,31,.64);
    }
    div[data-testid="stAlert"] { border-radius: 13px; }
    .footer-note { color: var(--muted); font-size: .82rem; line-height: 1.65; }
    @media (max-width: 640px) {
      .main .block-container { padding: .9rem .85rem 2.5rem; }
      [data-testid="stSidebar"] { width: 85vw !important; }
      .stRadio [role="radiogroup"] { gap: .35rem; }
      .stRadio label { padding: .15rem 0; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def init_state() -> None:
    defaults = {
        "page": "首页",
        "quiz_started": False,
        "quiz_index": 0,
        "quiz_answers": [],
        "quiz_feedback": None,
        "quiz_saved": False,
        "learning_history": [],
        "scenario_result": None,
        "scenario_ai_answer": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def start_quiz() -> None:
    st.session_state["quiz_started"] = True
    st.session_state["quiz_index"] = 0
    st.session_state["quiz_answers"] = []
    st.session_state["quiz_feedback"] = None
    st.session_state["quiz_saved"] = False


def go_to(page: str) -> None:
    st.session_state["page"] = page
    st.rerun()


def render_rule(rule: dict) -> None:
    with st.container(border=True):
        st.markdown(
            f'<div class="rule-meta">{rule["category"]}　·　{rule["article"]}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(f"### {rule['title']}")
        st.write(rule["summary"])
        with st.expander("判断要点、比赛例子与常见误区"):
            st.markdown("**判断时核对**")
            for point in rule["checkpoints"]:
                st.markdown(f"- {point}")
            st.markdown("**比赛例子**")
            st.write(rule["example"])
            st.markdown("**常见误区**")
            st.write(rule["misconception"])
            st.caption(rule["source_note"])
        answer = (
            f"{rule['title']}\n\n{rule['summary']}\n\n"
            + "判断时核对：\n"
            + "\n".join(f"- {point}" for point in rule["checkpoints"])
            + f"\n\n比赛例子：\n{rule['example']}\n\n常见误区：\n{rule['misconception']}"
        )
        st.download_button(
            "下载这条规则说明",
            data=answer,
            file_name=f"{rule['id']}-规则说明.txt",
            mime="text/plain",
            key=f"download_{rule['id']}",
        )


def render_home() -> None:
    st.markdown('<div class="eyebrow">COURTSIDE LEARNING · FIBA 2026</div>', unsafe_allow_html=True)
    st.title("篮球规则学习助手")
    st.markdown('<p class="lead">查规则、拆场景、做练习。用清晰的步骤理解比赛中的判罚线索。</p>', unsafe_allow_html=True)
    api_badge = "API 已配置" if st.session_state.get("api_config") else "可填写 API"
    st.markdown(
        f'<div class="badge-row"><span class="badge">内置规则库</span><span class="badge">{api_badge}</span><span class="badge">手机与电脑可用</span></div>',
        unsafe_allow_html=True,
    )
    st.info("适合课堂学习和快速复习。关键词匹配只提供规则线索，不会自动作出正式裁判结论。", icon="🏀")
    st.markdown("### 选择一个功能")
    for title, description in [
        ("规则查询", "按关键词或类别查阅规则摘要与判断要点。"),
        ("场景分析", "描述比赛过程，查看可能相关的规则线索和待核对信息。"),
        ("知识挑战", f"完成 {len(QUESTIONS)} 道选择题，逐题查看解析。"),
        ("学习记录", "查看本次浏览器会话里的练习次数和错题方向。"),
        ("API 设置", "填写兼容接口地址、模型名和密钥，开启 AI 场景解读。"),
    ]:
        with st.container(border=True):
            st.markdown(f"#### {title}")
            st.write(description)
            if st.button(f"打开{title}", key=f"home_{title}"):
                go_to(title)


def render_rule_lookup() -> None:
    st.title("规则查询")
    st.write("输入规则名称、别名或比赛动作，也可以先按类别浏览。")
    query = st.text_input("搜索规则", placeholder="例如：走步、球回后场、24 秒")
    category = st.selectbox("规则类别", CATEGORIES, index=0)
    if query.strip():
        matches = search_rules(query, RULES, limit=len(RULES))
    else:
        matches = list(RULES)
    if category != "全部规则":
        matches = [rule for rule in matches if rule["category"] == category]
    st.caption(f"共找到 {len(matches)} 条相关规则")
    if not matches:
        st.info("暂时没有匹配内容。试试更短的规则关键词，或切换类别。")
        return
    for rule in matches:
        render_rule(rule)


def render_scenario() -> None:
    st.title("场景分析")
    st.write("按发生顺序描述比赛过程，系统会检索相关规则；配置 API 后还可生成 AI 学习解读。")
    description = st.text_area(
        "比赛中发生了什么？",
        placeholder="例如：进攻队员在前场控球，传球后球落到本队后场，随后由本队队员先触到球。",
        height=135,
        max_chars=4000,
        key="scenario_text",
    )
    if st.button("分析比赛场景", type="primary", key="analyze_scenario"):
        if not description.strip():
            st.session_state["scenario_result"] = None
            st.session_state["scenario_ai_answer"] = None
            st.warning("先写下比赛动作或规则关键词。")
        else:
            result = analyze_scenario(description, RULES)
            st.session_state["scenario_result"] = result
            st.session_state["scenario_ai_answer"] = None
            api_config = st.session_state.get("api_config")
            if api_config:
                rules_context = []
                for rule in result["matches"][:5]:
                    checkpoints = "；".join(rule.get("checkpoints", []))
                    rules_context.append(
                        f"{rule['title']}（{rule['article']}）\n摘要：{rule['summary']}\n核对点：{checkpoints}"
                    )
                context = "\n\n".join(rules_context) if rules_context else "本地规则库没有找到明确匹配项。"
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "你是篮球规则学习助手。请用中文分析用户描述的比赛场景。"
                            "优先依据给定的规则摘要，不要编造条文，也不要把分析说成正式裁判判罚。"
                            "如果事实不足，明确说明还需补充什么。请分为：相关规则、判断思路、还需核对。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"比赛描述：\n{description.strip()}\n\n本地规则线索：\n{context}",
                    },
                ]
                try:
                    with st.spinner("正在请求你配置的 API…"):
                        st.session_state["scenario_ai_answer"] = chat_completion(
                            base_url=api_config["base_url"],
                            api_key=api_config["api_key"],
                            model=api_config["model"],
                            messages=messages,
                        )
                except ApiRequestError as exc:
                    st.session_state["scenario_ai_answer"] = f"API_ERROR:{exc}"

    result = st.session_state.get("scenario_result")
    if result:
        st.markdown("### 分析结果")
        st.info(result["summary"])
        ai_answer = st.session_state.get("scenario_ai_answer")
        if ai_answer and ai_answer.startswith("API_ERROR:"):
            st.error(ai_answer.removeprefix("API_ERROR:"))
            st.caption("以下本地规则线索仍可用于学习；也可以到“API 设置”检查参数。")
        elif ai_answer:
            st.markdown("### AI 学习解读")
            st.markdown(ai_answer)
        elif not st.session_state.get("api_config"):
            st.caption("当前显示本地规则线索。前往“API 设置”填写接口信息后，可启用 AI 场景解读。")
        if result["matches"]:
            for rule in result["matches"]:
                render_rule(rule)
        st.markdown("#### 还需要核对")
        for question in result["next_questions"]:
            st.markdown(f"- {question}")
        st.warning("该结果用于学习参考。复杂情形请对照正式规则文本和完整比赛事实。", icon="⚠️")


def save_api_configuration() -> None:
    base_url = str(st.session_state.get("api_base_url_input", "")).strip()
    model = str(st.session_state.get("api_model_input", "")).strip()
    api_key = str(st.session_state.get("api_key_input", "")).strip()
    current_config = st.session_state.get("api_config", {})
    try:
        normalize_endpoint(base_url)
        if not model:
            raise ApiRequestError("请填写模型 ID 或推理接入点 ID。")
        resolved_key = api_key or current_config.get("api_key", "")
        if not resolved_key:
            raise ApiRequestError("请填写 API 密钥。")
        st.session_state["api_config"] = {
            "base_url": base_url.rstrip("/"),
            "model": model,
            "api_key": resolved_key,
        }
        st.session_state["api_settings_notice"] = ("success", "配置已保存在当前会话。密钥不会写入公共仓库。")
        st.session_state["api_key_input"] = ""
    except ApiRequestError as exc:
        st.session_state["api_settings_notice"] = ("error", str(exc))


def render_api_settings() -> None:
    st.title("API 设置")
    st.write("填写 OpenAI Chat Completions 兼容服务的地址、模型名称和 API 密钥。")
    st.caption(
        "火山方舟填写提示：模型栏填 Model ID 或 Endpoint ID；密钥栏粘贴完整 API Key。"
        "控制台列表中的密钥名称或资源 ID 不是密钥正文。"
    )
    st.info(
        "密钥会通过 HTTPS 发送到本网站的托管服务器，用于当前会话的 API 请求；不会写入 GitHub、config.json 或共享文件。"
        "提交比赛场景分析时，场景文字和匹配到的规则摘要会发送给你填写的 API 服务商。"
    )
    current_config = st.session_state.get("api_config", {})
    if current_config:
        st.success(f"当前会话已配置：{current_config['model']} · {current_config['base_url']}")
    else:
        st.caption("目前未配置 API；规则查询和练习仍可使用本地功能。")

    with st.form("api_configuration_form"):
        st.text_input(
            "API 基础地址",
            value=current_config.get("base_url", "https://ark.cn-beijing.volces.com/api/v3"),
            key="api_base_url_input",
            help="已按火山方舟预填北京地域地址。使用其他 OpenAI 兼容服务时，可替换为服务商给出的 HTTPS 地址。",
        )
        st.text_input(
            "模型 ID / 推理接入点 ID",
            value=current_config.get("model", ""),
            key="api_model_input",
            placeholder="填写服务商控制台提供的模型 ID",
            help="火山方舟中填已开通模型的 Model ID；使用自定义推理接入点时填 Endpoint ID。",
        )
        st.text_input(
            "API 密钥",
            value="",
            key="api_key_input",
            type="password",
            placeholder="在这里粘贴密钥，不要发到聊天里",
            help="出于安全考虑，保存后不会重新显示。若更换密钥，请再次填写并保存。",
        )
        st.form_submit_button("保存到本次会话", type="primary", on_click=save_api_configuration)

    notice = st.session_state.get("api_settings_notice")
    if notice:
        if notice[0] == "success":
            st.success(notice[1])
        else:
            st.error(notice[1])

    active_config = st.session_state.get("api_config")
    if active_config:
        if st.button("测试 API 连接", key="test_api_connection"):
            try:
                with st.spinner("正在发送一条简短的连接测试请求…"):
                    answer = chat_completion(
                        base_url=active_config["base_url"],
                        api_key=active_config["api_key"],
                        model=active_config["model"],
                        messages=[{"role": "user", "content": "请只回复：连接成功。"}],
                        max_tokens=24,
                    )
                st.success(f"API 已响应：{answer[:120]}")
            except ApiRequestError as exc:
                st.error(str(exc))
        st.caption("每次 AI 场景分析都会调用模型；连接测试也会发送一次简短请求，都可能产生 API 费用。")
        if st.button("清除本次会话的 API 设置", key="clear_api_settings"):
            st.session_state.pop("api_config", None)
            st.session_state.pop("api_settings_notice", None)
            st.session_state.pop("api_key_input", None)
            st.rerun()

    st.caption("火山方舟模型 API 与 OpenAI Chat Completions 兼容。API Key 管理表格中的名称和资源 ID 不是 API 密钥；请使用创建密钥时提供的完整 Key。")
    st.caption("如果之前创建过密钥但没有保存完整 Key，请在方舟控制台新建一个密钥，再把完整值直接粘贴到这里。不要发在聊天或截图里。")
    st.caption("安全限制：只接受 HTTPS 的公网 API 地址，并且不会跟随服务端重定向。")


def render_quiz() -> None:
    st.title("知识挑战")
    st.write(f"一共 {len(QUESTIONS)} 题，每题提交后都会显示解释。")

    if not st.session_state["quiz_started"]:
        if st.button("开始练习", type="primary", key="start_quiz"):
            start_quiz()
            st.rerun()
        st.caption("答题记录只保存在当前浏览器会话的内存中，不同访问者互相隔离。")
        return

    index = st.session_state["quiz_index"]
    answers = st.session_state["quiz_answers"]
    if index >= len(QUESTIONS):
        result = score_answers(QUESTIONS, answers)
        st.success(f"本轮完成：答对 {result['correct']} / {result['total']} 题，正确率 {result['percentage']}%。")
        if not st.session_state["quiz_saved"]:
            history = list(st.session_state["learning_history"])
            history.append(
                {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "correct": result["correct"],
                    "total": result["total"],
                    "missed_rule_ids": result["missed_rule_ids"],
                }
            )
            st.session_state["learning_history"] = history[-100:]
            st.session_state["quiz_saved"] = True
        if st.button("再练一轮", type="primary", key="restart_quiz"):
            start_quiz()
            st.rerun()
        st.caption("练习历史只在当前会话期间保留；会话结束或过期后会清除。")
        return

    question = QUESTIONS[index]
    st.progress(index / len(QUESTIONS), text=f"第 {index + 1} 题 / {len(QUESTIONS)}")
    feedback = st.session_state["quiz_feedback"]
    if feedback is None:
        st.markdown(f"### {question['question']}")
        with st.form(f"question_form_{index}"):
            chosen = st.radio(
                "选择一个答案",
                range(len(question["options"])),
                format_func=lambda choice: f"{'ABCD'[choice]}. {question['options'][choice]}",
                key=f"quiz_choice_{index}",
            )
            submitted = st.form_submit_button("提交答案")
        if submitted:
            answers.append(chosen)
            st.session_state["quiz_answers"] = answers
            st.session_state["quiz_feedback"] = {
                "correct": chosen == question["answer_index"],
                "correct_index": question["answer_index"],
                "explanation": question["explanation"],
            }
            st.rerun()
        return

    if feedback["correct"]:
        st.success("答对了。")
    else:
        correct_index = feedback["correct_index"]
        st.error(f"还要再想一想。正确答案：{'ABCD'[correct_index]}. {question['options'][correct_index]}")
    st.info(feedback["explanation"], icon="📘")
    label = "查看成绩" if index == len(QUESTIONS) - 1 else "下一题"
    if st.button(label, type="primary", key=f"next_{index}"):
        st.session_state["quiz_index"] = index + 1
        st.session_state["quiz_feedback"] = None
        st.rerun()


def render_progress() -> None:
    st.title("学习记录")
    st.caption("记录只保存在当前浏览器会话的运行内存中，不会写入访问者共用的文件。")
    history = st.session_state["learning_history"]
    if not history:
        st.info("完成一次知识挑战后，这里会显示本次会话的练习情况。")
        return

    attempts = len(history)
    correct = sum(int(item["correct"]) for item in history)
    total = sum(int(item["total"]) for item in history)
    accuracy = round(correct * 100 / total) if total else 0
    st.metric("练习次数", attempts)
    st.metric("累计正确率", f"{accuracy}%")
    st.metric("累计答对", f"{correct} / {total}")

    missed = Counter(rule_id for item in history for rule_id in item["missed_rule_ids"])
    titles = {rule["id"]: rule["title"] for rule in RULES}
    st.markdown("### 建议复习")
    if missed:
        for rule_id, count in missed.most_common(5):
            st.markdown(f"- **{titles.get(rule_id, rule_id)}**：答错 {count} 次")
    else:
        st.write("暂时没有错题记录。")

    st.markdown("### 最近练习")
    for item in reversed(history[-8:]):
        pct = round(100 * item["correct"] / item["total"]) if item["total"] else 0
        st.write(f"{item['timestamp']}　·　{item['correct']}/{item['total']} 题　·　{pct}%")


init_state()
st.markdown('<div class="eyebrow">AI BASKETBALL RULES · STUDY EDITION</div>', unsafe_allow_html=True)
page = st.selectbox(
    "功能导航",
    ["首页", "规则查询", "场景分析", "知识挑战", "学习记录", "API 设置"],
    key="page",
    label_visibility="collapsed",
)
st.divider()

if page == "首页":
    render_home()
elif page == "规则查询":
    render_rule_lookup()
elif page == "场景分析":
    render_scenario()
elif page == "API 设置":
    render_api_settings()
elif page == "知识挑战":
    render_quiz()
else:
    render_progress()

st.divider()
st.markdown(
    """
    <div class="footer-note">
    规则内容为课堂学习摘要，不代替 FIBA 正式规则、官方解释或裁判判断。<br>
    <a href="https://about.fiba.basketball/en/services/resource-hub/downloads" target="_blank">FIBA 官方规则下载</a>　·　
    <a href="https://about.fiba.basketball/en/news/fiba-official-basketball-rules-2026-to-take-effect-october-1" target="_blank">FIBA 2026 规则变更说明</a><br>
    未配置 API 时使用内置规则库；配置后，场景分析会向所填服务商发送场景文字和相关规则摘要。API 密钥只保存在当前会话内存中。
    </div>
    """,
    unsafe_allow_html=True,
)

