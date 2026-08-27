"""Gemini로 회의 메모를 보고서 필드 JSON으로 정리한다."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types

REPORT_FIELDS = (
    "일시",
    "회의장소",
    "참석자",
    "보고자",
    "회의명",
    "회의안건",
    "회의내용",
    "향후업무계획",
    "참고자료",
)

MODEL_NAME = "models/gemini-3.6-flash"
SEOUL = ZoneInfo("Asia/Seoul")

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {field: {"type": "string"} for field in REPORT_FIELDS},
    "required": list(REPORT_FIELDS),
}


def today_label(now: datetime | None = None) -> str:
    dt = now or datetime.now(SEOUL)
    weekdays = "월화수목금토일"
    return f"{dt.year}. {dt.month}. {dt.day}.({weekdays[dt.weekday()]})"


def _build_prompt(notes: str, today: str) -> str:
    return f"""당신은 사내 회의 결과 보고서를 작성하는 담당자입니다.
아래 회의 메모를 공식 보고서 문장으로 정리해 JSON으로만 답하세요.

[오늘 날짜]
{today}

[회의 메모]
{notes}

[작성 규칙]
1. 대화체·구어체를 개조식 보고서 말투로 바꾼다. (예: "~하기로 함", "~을 요청함", "~으로 결정함")
2. 메모에 나온 주요 논의와 결정사항은 빠뜨리지 않는다.
3. 메모에 없는 사실·담당자·일정·수치는 절대 만들어내지 않는다. 모르면 해당 항목을 빈 문자열("")로 둔다.
4. 일시: 메모에 날짜/시간이 있으면 정규화한다. 전혀 없으면 "{today}"를 사용한다. 시간은 있을 때만 붙인다.
5. 회의장소, 참석자, 보고자, 회의명, 회의안건: 메모에서 확인되는 내용만 적는다.
6. 회의내용: 소제목 2~3개를 잡아 아래 형식으로 작성한다. 소제목은 메모의 실제 논의 주제에만 근거한다.
■ 소제목
- 내용
- 내용
7. 향후업무계획: 실행사항 / 담당자 / 마감일을 메모에 나온 범위에서만 정리한다.
   형식 예: "- 실행사항: … / 담당자: … / 마감일: …"
   담당자나 마감일이 없으면 해당 부분 자체를 생략하고, 없는 사람을 임의로 지정하지 않는다.
   실행사항이 전혀 없으면 빈 문자열로 둔다.
8. 참고자료: 메모에 자료·첨부·링크가 없으면 반드시 "없음"이다.

JSON 키는 다음만 사용한다: {", ".join(REPORT_FIELDS)}
회의내용·향후업무계획은 줄바꿈(\\n)을 포함한 하나의 문자열로 넣는다."""


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _normalize(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n").strip()
    return text


def _postprocess(data: dict[str, Any], today: str) -> dict[str, str]:
    result = {field: _normalize(data.get(field, "")) for field in REPORT_FIELDS}
    if not result["일시"]:
        result["일시"] = today
    if not result["참고자료"]:
        result["참고자료"] = "없음"
    return result


def summarize_meeting(notes: str, api_key: str) -> dict[str, str]:
    notes = notes.strip()
    if not notes:
        raise ValueError("회의 메모가 비어 있습니다.")

    today = today_label()
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=_build_prompt(notes, today),
        config=types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=RESPONSE_SCHEMA,
        ),
    )
    raw = _strip_code_fence(response.text or "")
    if not raw:
        raise RuntimeError("Gemini 응답이 비어 있습니다.")

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Gemini 응답을 JSON으로 읽지 못했습니다: {exc}") from exc

    if not isinstance(parsed, dict):
        raise RuntimeError("Gemini 응답 형식이 올바르지 않습니다.")

    return _postprocess(parsed, today)
