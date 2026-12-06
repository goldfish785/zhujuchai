"""
逐句拆诈 · Streamlit 云部署版
部署到 Streamlit Community Cloud 后，会得到一个公开的 https 链接，任何人打开即可使用。

本地运行：
    pip install -r requirements.txt
    streamlit run app.py

云端部署：
    1. 推到 GitHub 仓库
    2. share.streamlit.io → New app → 选仓库、主文件填 app.py
    3. Advanced settings → Secrets 里填 API_KEY 等三项
"""

import re
import time
from pathlib import Path

import requests
import streamlit as st

# ---------------- 配置 ----------------
def cfg(key: str, default: str = "") -> str:
    """优先读 Streamlit secrets，其次读环境变量"""
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    import os
    return os.getenv(key, default)


API_BASE = cfg("API_BASE")
API_KEY = cfg("API_KEY")
MODEL = cfg("MODEL")
DEMO = cfg("DEMO_MODE", "false").lower() == "true"

BASE = Path(__file__).parent
PROMPT_FILE = BASE / "system_prompt.txt"
SYSTEM_PROMPT = PROMPT_FILE.read_text(encoding="utf-8") if PROMPT_FILE.exists() else ""

PRIVACY = "⚠️ 请勿粘贴真实姓名、银行卡号、验证码等隐私信息；本工具仅供风险参考，不代表官方鉴定。"
REFUSAL = "本工具仅用于分析可疑短信、聊天、邮件，请粘贴待核查的消息原文。"
MAX_LEN = 5000

SECTIONS = ["一、风险等级", "二、逐条分析", "三、判断依据", "四、核验方式", "五、下一步建议"]
SECTION_RE = re.compile(r"^(一、风险等级|二、逐条分析|三、判断依据|四、核验方式|五、下一步建议)", re.M)
LEVEL_RE = re.compile(r"一、风险等级[：:]\s*(高|中|低|无法判断)")


def call_model(text: str) -> str:
    url = API_BASE.rstrip("/") + "/chat/completions"
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "temperature": 0.2,
        "max_tokens": 1500,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    resp = requests.post(url, json=payload, headers=headers, timeout=120)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


DEMO_RAW = """⚠️ 请勿粘贴真实姓名、银行卡号、验证码等隐私信息；本工具仅供风险参考，不代表官方鉴定。

一、风险等级：高。触发关键句为"S2 先垫付 58 元，完成三单后本金和佣金一起返还"，属于典型的"先出钱"指令，按定级纪律一律不低于高。

二、逐条分析：

| 编号 | 原句关键片段 | 判定 | 套路依据 | 可疑程度 |
| --- | --- | --- | --- | --- |
| S1 | "日结 200-500，手机就能做" | 可疑 | RL-02 刷单返利 | 中 |
| S2 | "先垫付 58 元，完成三单后返还" | 可疑 | RL-09 刷单连单垫付 | 高 |
| S3 | "加客服微信领取任务" | 可疑 | RL-10 刷单引流 | 中 |

三、判断依据：出现垫付要求，属于资金指令，因此定"高"而非"中"。若用户尚未转账，资金风险为零但风险仍在。

四、核验方式：建议拨打 96110 咨询此类刷单返利是否为诈骗；如已转账，携转账凭证到就近派出所报案；不要点击消息内链接，也不要添加对方微信。

五、下一步建议：先停手——不要垫付任何金额，不要加对方微信。再核实——拨打 96110 确认该模式性质。后处置——如已转账，保存聊天记录与转账凭证，到就近派出所报案。"""


def parse_output(raw: str) -> dict:
    refused = REFUSAL.rstrip("。") in raw.replace("。", "")
    m = LEVEL_RE.search(raw)
    level = m.group(1) if m else ""
    sections = {}
    marks = [(mm.group(1), mm.start()) for mm in SECTION_RE.finditer(raw)]
    for i, (name, start) in enumerate(marks):
        end = marks[i + 1][1] if i + 1 < len(marks) else len(raw)
        body = raw[start:end].strip()
        body = body[len(name):].lstrip("：: ").strip()
        sections[name] = body
    return {"refused": refused, "level": level, "sections": sections, "raw": raw}


# ---------------- 页面 ----------------
st.set_page_config(page_title="逐句拆诈", page_icon="⚠️", layout="centered")

st.title("逐句拆诈")
st.caption("把一条可疑短信、聊天或邮件，逐句拆给你看——哪里可疑 · 凭什么可疑 · 怎么核实 · 下一步怎么办")
st.warning(PRIVACY, icon="⚠️")

text = st.text_area(
    "待核查的消息原文",
    height=180,
    placeholder="把你收到的可疑短信 / 聊天记录 / 邮件原文粘贴到这里……",
)

col1, col2 = st.columns([1, 3])
with col1:
    run = st.button("开始分析", type="primary", use_container_width=True)
with col2:
    st.caption(f"{len(text)} / {MAX_LEN} 字")

if run:
    if not text.strip():
        st.error("请先粘贴待核查的消息原文")
    elif len(text) > MAX_LEN:
        st.error(f"输入过长，请控制在 {MAX_LEN} 字以内")
    elif not DEMO and not (API_BASE and API_KEY and MODEL):
        st.error("服务未配置密钥，请联系作者。")
    else:
        t0 = time.time()
        try:
            with st.spinner("正在逐句分析…"):
                raw = DEMO_RAW if DEMO else call_model(text)
        except Exception as e:
            st.error("本次分析失败，请稍后重试。若紧急，请拨打 96110 咨询。")
            st.caption(f"技术信息：{e}")
        else:
            data = parse_output(raw)
            elapsed = time.time() - t0

            if data["refused"]:
                st.info(REFUSAL)
            else:
                lv = data["level"] or "无法判断"
                color = {"高": "🔴", "中": "🟠", "低": "🟢"}.get(lv, "⚪")
                st.markdown(f"### {color} 风险等级：{lv}")
                for name in SECTIONS:
                    if data["sections"].get(name):
                        st.markdown(f"**{name}**")
                        st.markdown(data["sections"][name])
                st.caption(f"耗时 {elapsed:.1f} 秒 · 本结果仅供风险参考，不代表官方鉴定")

st.divider()
st.caption("不做法律定性，不替代报警与官方核实渠道。如遇紧急情况请拨打 96110 或 110。")
