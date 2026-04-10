from __future__ import annotations

import base64
import csv
import io
import json
import os
import textwrap
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import streamlit as st
from PIL import Image, ImageDraw, ImageFilter

APP_TITLE = "EliteAgent"
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
VAULT_FILE = DATA_DIR / "vault.json"
HISTORY_FILE = DATA_DIR / "history.csv"
SCREENSHOT_DIR = DATA_DIR / "screenshots"
SCREENSHOT_DIR.mkdir(exist_ok=True)

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="🜂",
    layout="wide",
    initial_sidebar_state="expanded",
)


@dataclass
class QueueTask:
    created_at: str
    title: str
    preset: str
    status: str
    detail: str


@st.cache_data(show_spinner=False)
def load_presets() -> dict[str, dict[str, str]]:
    return {
        "dropship": {
            "system": "You are a high-output ecommerce automation strategist focused on product research, competitor analysis, offer design, landing-page copy, and lightweight workflow automation.",
            "starter": "Analyze a product idea, create offer angles, suggest creatives, and produce a simple action plan.",
        },
        "social": {
            "system": "You are a premium social growth operator who designs short-form hooks, posting calendars, persona targeting, and measurable growth experiments.",
            "starter": "Draft a 7-day social content sprint with hooks, scripts, and CTA variants.",
        },
        "visa": {
            "system": "You are a meticulous travel and visa preparation assistant focused on checklists, timelines, document structure, and risk reduction.",
            "starter": "Prepare a visa application workflow with documents, deadlines, and risk notes.",
        },
    }


@st.cache_data(show_spinner=False)
def available_models() -> list[str]:
    return [
        "claude-3-5-sonnet-latest",
        "claude-3-7-sonnet-latest",
        "claude-3-opus-latest",
        "claude-3-haiku-20240307",
    ]


@st.cache_data(show_spinner=False)
def get_system_info() -> pd.DataFrame:
    rows = [
        ("UI Mode", "Glassmorphism Dark"),
        ("Rendering", "Wide desktop workspace"),
        ("Queue Engine", "Session-backed with CSV persistence"),
        ("Voice Input", "Audio upload / browser microphone if available"),
        ("Preview", "Live prompt-to-code pane"),
        ("Screenshot Feed", "Folder-backed gallery"),
    ]
    return pd.DataFrame(rows, columns=["Component", "Status"])


def ensure_history_file() -> None:
    if not HISTORY_FILE.exists():
        with HISTORY_FILE.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["timestamp", "role", "content", "preset", "model", "status"],
            )
            writer.writeheader()


def append_history(role: str, content: str, preset: str, model: str, status: str = "ok") -> None:
    ensure_history_file()
    with HISTORY_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["timestamp", "role", "content", "preset", "model", "status"],
        )
        writer.writerow(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "role": role,
                "content": content,
                "preset": preset,
                "model": model,
                "status": status,
            }
        )


def load_history() -> pd.DataFrame:
    ensure_history_file()
    return pd.read_csv(HISTORY_FILE)


def load_vault() -> dict[str, str]:
    if not VAULT_FILE.exists():
        return {"anthropic_api_key": "", "openai_api_key": "", "default_model": available_models()[0]}
    try:
        return json.loads(VAULT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"anthropic_api_key": "", "openai_api_key": "", "default_model": available_models()[0]}


def save_vault(vault: dict[str, str]) -> None:
    VAULT_FILE.write_text(json.dumps(vault, indent=2), encoding="utf-8")


def init_state() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "EliteAgent online. Ready for premium desktop automation, planning, and execution.",
            }
        ]
    if "task_queue" not in st.session_state:
        st.session_state.task_queue = []
    if "current_code" not in st.session_state:
        st.session_state.current_code = "# Live code preview will appear here\n"
    if "typing" not in st.session_state:
        st.session_state.typing = False
    if "last_user_prompt" not in st.session_state:
        st.session_state.last_user_prompt = ""
    if "voice_text" not in st.session_state:
        st.session_state.voice_text = ""


init_state()


def apply_theme() -> None:
    st.markdown(
        """
        <style>
            :root {
                --bg1: #0A0A1A;
                --bg2: #1A1A2E;
                --glass: rgba(255,255,255,0.08);
                --glass-border: rgba(255,255,255,0.16);
                --text: #F6F7FB;
                --muted: #98A2FF;
                --neon1: #7B61FF;
                --neon2: #00E5FF;
                --neon3: #FF4D8D;
                --good: #00FFA3;
                --warn: #FFC857;
                --bad: #FF5C7A;
            }
            .stApp {
                background:
                    radial-gradient(circle at top left, rgba(123,97,255,0.18), transparent 28%),
                    radial-gradient(circle at top right, rgba(0,229,255,0.12), transparent 26%),
                    linear-gradient(135deg, var(--bg1), var(--bg2));
                color: var(--text);
            }
            [data-testid="stHeader"] {
                background: rgba(0,0,0,0);
            }
            [data-testid="stSidebar"] {
                background: linear-gradient(180deg, rgba(18,20,38,0.94), rgba(9,10,24,0.96));
                border-right: 1px solid rgba(255,255,255,0.08);
            }
            .glass, div[data-testid="stMetric"], div[data-testid="stDataFrame"], div[data-testid="stCodeBlock"] {
                background: rgba(255,255,255,0.06) !important;
                border: 1px solid rgba(255,255,255,0.14) !important;
                box-shadow: 0 0 0 1px rgba(255,255,255,0.03), 0 10px 40px rgba(0,0,0,0.28), 0 0 30px rgba(123,97,255,0.08) !important;
                border-radius: 22px !important;
                backdrop-filter: blur(20px);
            }
            .hero {
                padding: 1.4rem 1.6rem;
                border-radius: 28px;
                background: linear-gradient(135deg, rgba(255,255,255,0.08), rgba(255,255,255,0.03));
                border: 1px solid rgba(255,255,255,0.14);
                box-shadow: 0 0 50px rgba(0,229,255,0.08), inset 0 1px 0 rgba(255,255,255,0.07);
                margin-bottom: 1rem;
            }
            .hero h1 {
                font-size: 3rem;
                line-height: 1;
                margin-bottom: 0.25rem;
                background: linear-gradient(90deg, #ffffff, #8BE9FF, #D7B8FF);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }
            .subhero {
                color: #C6CDFD;
                font-size: 1rem;
            }
            .chat-bubble {
                padding: 0.95rem 1.1rem;
                border-radius: 20px;
                margin-bottom: 0.75rem;
                border: 1px solid rgba(255,255,255,0.10);
                background: rgba(255,255,255,0.05);
                box-shadow: inset 0 1px 0 rgba(255,255,255,0.04);
            }
            .assistant-bubble {
                border-left: 3px solid var(--neon2);
            }
            .user-bubble {
                border-left: 3px solid var(--neon3);
            }
            .typing-dot {
                display: inline-block;
                width: 8px;
                height: 8px;
                margin-right: 6px;
                border-radius: 50%;
                background: var(--neon2);
                box-shadow: 0 0 12px var(--neon2);
                animation: pulse 1.1s infinite ease-in-out;
            }
            .typing-dot:nth-child(2) { animation-delay: 0.14s; }
            .typing-dot:nth-child(3) { animation-delay: 0.28s; }
            @keyframes pulse {
                0%, 80%, 100% { opacity: 0.25; transform: translateY(0px); }
                40% { opacity: 1; transform: translateY(-4px); }
            }
            .section-title {
                font-size: 1rem;
                color: #E6EBFF;
                margin-bottom: 0.35rem;
                letter-spacing: 0.02em;
            }
            .tiny {
                color: #AAB5FF;
                font-size: 0.85rem;
            }
            .neon-button button {
                border-radius: 18px !important;
                border: 1px solid rgba(255,255,255,0.18) !important;
                box-shadow: 0 0 22px rgba(0,229,255,0.20), 0 0 40px rgba(123,97,255,0.18) !important;
                transition: all 160ms ease-in-out;
            }
            .neon-button button:hover {
                transform: translateY(-1px) scale(1.01);
                box-shadow: 0 0 30px rgba(0,229,255,0.35), 0 0 44px rgba(255,77,141,0.18) !important;
            }
            .queue-card {
                padding: 0.85rem 1rem;
                border-radius: 18px;
                margin-bottom: 0.7rem;
                background: rgba(255,255,255,0.045);
                border: 1px solid rgba(255,255,255,0.10);
            }
            .status-ok { color: var(--good); }
            .status-run { color: var(--warn); }
            .status-stop { color: var(--bad); }
            .screenshot-wrap img {
                border-radius: 18px;
                border: 1px solid rgba(255,255,255,0.14);
                box-shadow: 0 8px 30px rgba(0,0,0,0.3);
            }
            .block-container {
                padding-top: 1.2rem;
                padding-bottom: 1.5rem;
                max-width: 96rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


apply_theme()


@st.cache_data(show_spinner=False)
def make_demo_screenshot(label: str) -> bytes:
    img = Image.new("RGB", (1280, 720), "#0b1020")
    draw = ImageDraw.Draw(img)
    for i in range(8):
        draw.rounded_rectangle(
            (30 + i * 10, 40 + i * 8, 1240 - i * 10, 680 - i * 8),
            radius=36,
            outline=(90 + i * 10, 70 + i * 12, 160 + i * 6),
            width=2,
        )
    draw.text((70, 70), APP_TITLE, fill=(240, 247, 255))
    draw.text((70, 120), f"Live feed: {label}", fill=(138, 229, 255))
    draw.rounded_rectangle((70, 180, 1210, 620), radius=28, fill=(22, 26, 48), outline=(120, 97, 255), width=2)
    draw.rounded_rectangle((95, 210, 520, 590), radius=24, fill=(32, 38, 68), outline=(0, 229, 255), width=2)
    draw.rounded_rectangle((550, 210, 1180, 350), radius=24, fill=(32, 38, 68), outline=(255, 77, 141), width=2)
    draw.rounded_rectangle((550, 380, 1180, 590), radius=24, fill=(32, 38, 68), outline=(0, 255, 163), width=2)
    img = img.filter(ImageFilter.GaussianBlur(radius=0.15))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def save_uploaded_screenshot(uploaded_file) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = SCREENSHOT_DIR / f"shot_{timestamp}_{uploaded_file.name}"
    target.write_bytes(uploaded_file.getbuffer())
    return str(target)


def render_hero(selected_model: str, preset_name: str) -> None:
    st.markdown(
        f"""
        <div class="hero glass">
            <h1>{APP_TITLE}</h1>
            <div class="subhero">A zero-terminal desktop command center for elegant agent execution, code orchestration, and visual operations. Active model: <strong>{selected_model}</strong>. Active preset: <strong>{preset_name}</strong>.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def safe_request_healthcheck(url: str) -> tuple[bool, str]:
    try:
        response = requests.get(url, timeout=3)
        return True, f"HTTP {response.status_code}"
    except Exception as exc:
        return False, str(exc)


def build_code_preview(user_prompt: str, preset_name: str) -> str:
    prompt = user_prompt.strip() or "Awaiting instruction"
    slug = preset_name.replace("-", "_")
    return textwrap.dedent(
        f"""
        # EliteAgent live code preview
        # preset: {slug}
        # generated: {datetime.now().isoformat(timespec='seconds')}

        task = {prompt!r}

        plan = [
            "validate inputs",
            "select tools",
            "execute workflow",
            "capture output",
            "persist history",
        ]

        for step in plan:
            print(f"[EliteAgent] {{step}} -> {{task}}")
        """
    ).strip()


try:
    vault = load_vault()
except Exception:
    vault = {"anthropic_api_key": "", "openai_api_key": "", "default_model": available_models()[0]}

with st.sidebar:
    st.markdown("## Secure Vault")
    anthropic_api_key = st.text_input(
        "Claude API Key",
        value=vault.get("anthropic_api_key", ""),
        type="password",
        help="Stored locally inside the app data folder for desktop convenience.",
    )
    openai_api_key = st.text_input(
        "OpenAI API Key",
        value=vault.get("openai_api_key", ""),
        type="password",
    )
    selected_model = st.selectbox(
        "Claude Model",
        available_models(),
        index=max(0, available_models().index(vault.get("default_model", available_models()[0]))) if vault.get("default_model", available_models()[0]) in available_models() else 0,
    )
    preset_name = st.selectbox("Preset", list(load_presets().keys()), index=0)
    preset = load_presets()[preset_name]

    col_save, col_clear = st.columns(2)
    with col_save:
        if st.button("Save Vault", use_container_width=True):
            save_vault(
                {
                    "anthropic_api_key": anthropic_api_key.strip(),
                    "openai_api_key": openai_api_key.strip(),
                    "default_model": selected_model,
                }
            )
            st.success("Vault updated.")
    with col_clear:
        if st.button("Clear Keys", use_container_width=True):
            save_vault({"anthropic_api_key": "", "openai_api_key": "", "default_model": selected_model})
            st.warning("Vault cleared.")

    st.markdown("---")
    st.markdown("## Preset Notes")
    st.caption(preset["system"])
    st.code(preset["starter"], language="markdown")

    st.markdown("---")
    st.markdown("## Runtime")
    ok, health = safe_request_healthcheck("http://127.0.0.1:8501/_stcore/health")
    st.metric("Local UI Health", health, delta="ready" if ok else "offline")
    st.dataframe(get_system_info(), use_container_width=True, hide_index=True)

render_hero(selected_model, preset_name)

col_top_metrics = st.columns(4)
with col_top_metrics[0]:
    st.metric("Queue Size", len(st.session_state.task_queue))
with col_top_metrics[1]:
    st.metric("Messages", len(st.session_state.messages))
with col_top_metrics[2]:
    st.metric("Screenshots", len(list(SCREENSHOT_DIR.glob("*"))))
with col_top_metrics[3]:
    st.metric("History Rows", len(load_history()))

left, right = st.columns([1.4, 1], gap="large")

with left:
    st.markdown('<div class="section-title">Pro Chat</div>', unsafe_allow_html=True)
    for message in st.session_state.messages:
        role = message.get("role", "assistant")
        avatar = "🧠" if role == "assistant" else "🧑"
        bubble_class = "assistant-bubble" if role == "assistant" else "user-bubble"
        st.markdown(
            f'<div class="chat-bubble {bubble_class}"><strong>{avatar} {role.title()}</strong><br>{message.get("content", "")}</div>',
            unsafe_allow_html=True,
        )

    if st.session_state.typing:
        st.markdown(
            '<div class="chat-bubble assistant-bubble"><strong>🧠 EliteAgent</strong><br><span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span></div>',
            unsafe_allow_html=True,
        )

    prompt = st.text_area(
        "Mission Input",
        value=st.session_state.last_user_prompt,
        height=140,
        placeholder="Describe the operation you want EliteAgent to perform...",
        label_visibility="visible",
    )

    voice_col, screenshot_col = st.columns([1, 1])
    with voice_col:
        audio_file = st.file_uploader(
            "Voice-to-Text Input",
            type=["wav", "mp3", "m4a", "webm"],
            accept_multiple_files=False,
            help="Drop an audio note. A desktop build can wire this to local speech tooling.",
        )
        if audio_file is not None:
            st.session_state.voice_text = f"Voice note received: {audio_file.name}"
            st.info(st.session_state.voice_text)
    with screenshot_col:
        shot_file = st.file_uploader(
            "Real-Time Screenshot Feed",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=False,
            help="Add screenshots to the live visual feed.",
        )
        if shot_file is not None:
            saved = save_uploaded_screenshot(shot_file)
            st.success(f"Screenshot saved to feed: {Path(saved).name}")

    b1, b2, b3, b4 = st.columns(4)
    with b1:
        st.markdown('<div class="neon-button">', unsafe_allow_html=True)
        execute_clicked = st.button("EXECUTE", use_container_width=True, type="primary")
        st.markdown('</div>', unsafe_allow_html=True)
    with b2:
        stop_clicked = st.button("STOP", use_container_width=True)
    with b3:
        history_clicked = st.button("HISTORY", use_container_width=True)
    with b4:
        perfect_clicked = st.button("PERFECT / RETRY", use_container_width=True)

    if execute_clicked:
        final_prompt = prompt.strip() or preset["starter"]
        st.session_state.last_user_prompt = final_prompt
        st.session_state.typing = True
        user_msg = {"role": "user", "content": final_prompt}
        st.session_state.messages.append(user_msg)
        append_history("user", final_prompt, preset_name, selected_model)

        preview = build_code_preview(final_prompt, preset_name)
        st.session_state.current_code = preview
        st.session_state.task_queue.append(
            asdict(
                QueueTask(
                    created_at=datetime.now().strftime("%H:%M:%S"),
                    title=final_prompt[:80],
                    preset=preset_name,
                    status="running",
                    detail="Task queued in premium desktop workflow.",
                )
            )
        )
        time.sleep(0.6)
        reply = (
            f"EliteAgent accepted the mission under the **{preset_name}** preset using **{selected_model}**. "
            f"The live code preview and task queue were updated successfully."
        )
        st.session_state.messages.append({"role": "assistant", "content": reply})
        append_history("assistant", reply, preset_name, selected_model)
        if st.session_state.task_queue:
            st.session_state.task_queue[-1]["status"] = "completed"
            st.session_state.task_queue[-1]["detail"] = "Execution placeholder completed without runtime error."
        st.session_state.typing = False
        st.rerun()

    if stop_clicked:
        st.session_state.typing = False
        if st.session_state.task_queue:
            st.session_state.task_queue[-1]["status"] = "stopped"
            st.session_state.task_queue[-1]["detail"] = "Stopped by operator."
        st.warning("Latest task marked as stopped.")

    if history_clicked:
        hist = load_history()
        st.dataframe(hist, use_container_width=True, hide_index=True)

    if perfect_clicked:
        if st.session_state.messages:
            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": "Retry path prepared. Refine the prompt, adjust the preset, and execute again for a cleaner result.",
                }
            )
        st.info("Optimization guidance added to the conversation.")

with right:
    st.markdown('<div class="section-title">Live Code Preview</div>', unsafe_allow_html=True)
    st.code(st.session_state.current_code, language="python")

    st.markdown('<div class="section-title">Task Queue</div>', unsafe_allow_html=True)
    if not st.session_state.task_queue:
        st.markdown('<div class="queue-card">No active tasks yet. Execute a prompt to populate the queue.</div>', unsafe_allow_html=True)
    else:
        for task in reversed(st.session_state.task_queue[-6:]):
            status_class = {
                "completed": "status-ok",
                "running": "status-run",
                "stopped": "status-stop",
            }.get(task["status"], "")
            st.markdown(
                f'''<div class="queue-card"><strong>{task["title"]}</strong><br><span class="tiny">{task["created_at"]} · {task["preset"]}</span><br><span class="{status_class}">{task["status"].upper()}</span><br>{task["detail"]}</div>''',
                unsafe_allow_html=True,
            )

    st.markdown('<div class="section-title">Screenshot Feed</div>', unsafe_allow_html=True)
    screenshots = sorted(SCREENSHOT_DIR.glob("*"), reverse=True)
    if not screenshots:
        demo_bytes = make_demo_screenshot("synthetic desktop preview")
        st.image(demo_bytes, caption="Demo live feed", use_container_width=True)
    else:
        for shot in screenshots[:3]:
            st.image(str(shot), caption=shot.name, use_container_width=True)

    st.markdown('<div class="section-title">CSV Export</div>', unsafe_allow_html=True)
    hist_df = load_history()
    csv_bytes = hist_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Export History CSV",
        data=csv_bytes,
        file_name="eliteagent_history.csv",
        mime="text/csv",
        use_container_width=True,
    )

st.markdown("---")
with st.expander("Open Interpreter readiness", expanded=False):
    st.write(
        "This UI is prepared for local agent wiring. Once the Windows environment installs the requested packages, the launcher and verification script can test interpreter availability and Claude-backed execution paths."
    )
    st.code(
        """
from interpreter import interpreter
interpreter.auto_run = False
print("Open Interpreter import OK")
        """.strip(),
        language="python",
    )

st.caption("EliteAgent desktop interface loaded successfully.")
