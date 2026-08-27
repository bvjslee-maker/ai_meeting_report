"""회의 메모 → Gemini 정리 → Word 회의 결과 보고서."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from docx_fill import fill_template
from report_ai import MODEL_NAME, REPORT_FIELDS, summarize_meeting, today_label

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = BASE_DIR / "회의 결과 보고서 템플릿_서식.docx"
SEOUL = ZoneInfo("Asia/Seoul")

SAMPLE_NOTES = """2026. 8. 27. 14:00, 본사 3층 회의실
참석: 김부장, 이과장, 박대리 / 보고: 이과장
회의명: 3분기 마케팅 캠페인 점검

김부장: 예산이 빠듯해서 채널을 줄여야 할 것 같습니다.
이과장: SNS는 유지하고 오프라인 광고만 축소하는 게 좋겠습니다.
박대리: 알겠습니다. 수정안은 다음 주 금요일까지 올리겠습니다.
이과장: 지난번 공유한 캠페인 초안 기준으로 정리해 주세요.
"""


def _get_api_key() -> str:
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        key = ""
    if isinstance(key, str):
        key = key.strip()
    else:
        key = ""
    if not key or key.startswith("YOUR_"):
        return ""
    return key


def _init_field_state(report: dict[str, str]) -> None:
    for field in REPORT_FIELDS:
        st.session_state[f"field_{field}"] = report.get(field, "")


def _collect_fields() -> dict[str, str]:
    return {field: st.session_state.get(f"field_{field}", "") for field in REPORT_FIELDS}


def _download_name() -> str:
    stamp = datetime.now(SEOUL).strftime("%Y%m%d")
    meeting = st.session_state.get("field_회의명", "").strip()
    if meeting:
        safe = "".join(ch for ch in meeting if ch.isalnum() or ch in "._- ")
        safe = safe.strip()[:40] or "회의결과보고서"
        return f"{safe}_{stamp}.docx"
    return f"회의결과보고서_{stamp}.docx"


st.set_page_config(
    page_title="회의 결과 보고서",
    page_icon="📋",
    layout="wide",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 1.4rem; max-width: 1100px; }
      h1 { letter-spacing: -0.03em; }
      .hint { color: #5c6570; font-size: 0.92rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

if "report_ready" not in st.session_state:
    st.session_state.report_ready = False

api_key = _get_api_key()

with st.sidebar:
    st.subheader("사용 방법")
    st.markdown(
        "1. 회의 메모를 붙여 넣습니다.\n"
        "2. **AI로 정리하기**를 누릅니다.\n"
        "3. 결과를 수정합니다.\n"
        "4. Word 파일로 다운로드합니다."
    )
    st.divider()
    st.caption("Gemini 모델")
    st.code(MODEL_NAME, language=None)
    st.caption("API Key")
    if api_key:
        st.success("st.secrets 에서 읽었습니다.")
    else:
        st.error("미설정")
        st.markdown(
            "`.streamlit/secrets.toml`에 아래처럼 저장하세요.\n\n"
            "```toml\nGEMINI_API_KEY = \"실제_키\"\n```\n\n"
            "이 파일은 `.gitignore`에 포함되어 GitHub에 올라가지 않습니다."
        )

st.title("회의 결과 보고서")
st.markdown(
    f'<p class="hint">메모를 넣으면 개조식 보고서로 정리하고, '
    f'템플릿에 채워 .docx로 내려받습니다. 오늘 날짜: {today_label()}</p>',
    unsafe_allow_html=True,
)

if st.session_state.pop("load_sample_notes", False):
    st.session_state.notes_input = SAMPLE_NOTES

st.subheader("1. 회의 메모 입력")
notes = st.text_area(
    "회의 메모",
    height=240,
    placeholder=SAMPLE_NOTES,
    label_visibility="collapsed",
    key="notes_input",
)

col_run, col_sample, _ = st.columns([1.2, 1, 3])
with col_run:
    generate = st.button("AI로 정리하기", type="primary", use_container_width=True)
with col_sample:
    if st.button("예시 메모 넣기", use_container_width=True):
        st.session_state.load_sample_notes = True
        st.rerun()

if generate:
    if not api_key:
        st.error("Gemini API Key가 없습니다. `.streamlit/secrets.toml`에 GEMINI_API_KEY를 넣어 주세요.")
    elif not (notes or "").strip():
        st.warning("회의 메모를 입력해 주세요.")
    else:
        with st.spinner("Gemini가 회의 메모를 정리하는 중입니다..."):
            try:
                report = summarize_meeting(notes, api_key)
            except Exception as exc:
                st.session_state.report_ready = False
                st.error(f"정리에 실패했습니다. {exc}")
            else:
                _init_field_state(report)
                st.session_state.report_ready = True
                st.success("정리가 완료되었습니다. 내용을 확인·수정한 뒤 Word로 내려받으세요.")

if st.session_state.report_ready:
    st.divider()
    st.subheader("2. 정리 결과 수정")
    st.caption("Word에 그대로 들어갑니다. 빠진 내용이 있으면 여기서 고치면 됩니다.")

    row1 = st.columns(3)
    with row1[0]:
        st.text_input("일시", key="field_일시")
    with row1[1]:
        st.text_input("회의 장소", key="field_회의장소")
    with row1[2]:
        st.text_input("회의명", key="field_회의명")

    row2 = st.columns(3)
    with row2[0]:
        st.text_input("참석자", key="field_참석자")
    with row2[1]:
        st.text_input("보고자", key="field_보고자")
    with row2[2]:
        st.text_input("참고 자료", key="field_참고자료")

    st.text_area("회의 안건", key="field_회의안건", height=90)
    st.text_area("회의 내용", key="field_회의내용", height=220)
    st.text_area("향후 업무 계획", key="field_향후업무계획", height=150)

    st.subheader("3. Word 다운로드")
    if not TEMPLATE_PATH.exists():
        st.error(f"템플릿 파일이 없습니다: {TEMPLATE_PATH.name}")
    else:
        try:
            docx_bytes = fill_template(TEMPLATE_PATH, _collect_fields())
        except Exception as exc:
            st.error(f"Word 파일을 만들지 못했습니다. {exc}")
        else:
            st.download_button(
                label="회의 결과 보고서 다운로드 (.docx)",
                data=docx_bytes,
                file_name=_download_name(),
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
                key="download_docx",
            )
