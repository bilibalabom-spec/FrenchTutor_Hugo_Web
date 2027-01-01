from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_ROOT_DIR = str(Path(__file__).resolve().parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from google import genai
from google.genai import types

from loader import load_system_prompt

FAST_MODEL = "gemini-3.5-flash-lite"  # ~1.1s with thinking_level="MINIMAL"
DETAILED_MODEL = "gemini-3.5-flash"   # ~5.7s with thinking_budget=0
DEFAULT_MODEL = FAST_MODEL


def server_has_shared_key() -> bool:
    return bool((os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip())


def server_requires_access_code() -> bool:
    return bool((os.getenv("APP_ACCESS_CODE") or "").strip())


def resolve_api_key(user_api_key: str | None = None, access_code: str | None = None) -> str:
    """
    Secure dual-mode key resolution for Vercel Web App:
    1. Prefer user's own BYOK Gemini API Key (sent via X-Gemini-Api-Key header; never stored on server).
    2. Otherwise allow Vercel server GEMINI_API_KEY if configured (guarded by optional APP_ACCESS_CODE).
    """
    byok = (user_api_key or "").strip()
    if byok:
        return byok

    server_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if server_key:
        expected_code = (os.getenv("APP_ACCESS_CODE") or "").strip()
        if expected_code and (access_code or "").strip().lower() != expected_code.lower():
            raise PermissionError(
                "此網頁啟用了站長邀請碼保護。請點右上角「⚙ 設定金鑰」輸入站長給你的邀請碼，或貼上你自己的免費 Google AI Studio 金鑰。"
            )
        return server_key

    raise RuntimeError(
        "尚未設定 Gemini API Key。請點右上角「⚙ 設定金鑰」，貼上你自己的免費 Google AI Studio 金鑰（僅保存在你的瀏覽器中，不會上傳留存）。"
    )


def _get_client(user_api_key: str | None = None, access_code: str | None = None) -> genai.Client:
    api_key = resolve_api_key(user_api_key=user_api_key, access_code=access_code)
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1),
            timeout=12_000,
        ),
    )


def _resolve_model_and_config(
    speed_mode: str = "fast",
    temperature: float = 0.35,
) -> tuple[str, types.GenerateContentConfig]:
    if speed_mode == "detailed":
        return (
            DETAILED_MODEL,
            types.GenerateContentConfig(
                response_mime_type="application/json",
                thinking_config=types.ThinkingConfig(thinking_budget=0),
                temperature=temperature,
            ),
        )
    return (
        FAST_MODEL,
        types.GenerateContentConfig(
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            temperature=temperature,
        ),
    )


def _extract_json(text: str) -> dict[str, Any]:
    raw = text.strip()
    fenced = re.search(r"```(?:json)?\s*([\{\[].*[\}\]])\s*```", raw, re.DOTALL)
    if fenced:
        raw = fenced.group(1)
    parsed = json.loads(raw)
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        return parsed[0]
    return parsed


def _normalize_mime(mime_type: str | None) -> str:
    if not mime_type:
        return "audio/webm"
    base = mime_type.split(";")[0].strip().lower()
    if base in {"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav"}:
        return "audio/mpeg" if base == "audio/mp3" else ("audio/wav" if base == "audio/x-wav" else base)
    return "audio/webm"


def _generate_json(
    client: genai.Client,
    contents: Any,
    speed_mode: str = "fast",
    temperature: float = 0.35,
) -> dict[str, Any]:
    modes = [speed_mode, "detailed" if speed_mode == "fast" else "fast"]
    last_err: Exception | None = None
    for idx, mode in enumerate(modes):
        model_name, gen_config = _resolve_model_and_config(speed_mode=mode, temperature=temperature)
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=gen_config,
            )
            return _extract_json(resp.text or "{}")
        except Exception as exc:
            last_err = exc
            msg = str(exc)
            if idx == 0 and any(
                k in msg
                for k in ("503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED", "429", "RESOURCE_EXHAUSTED", "timed out")
            ):
                continue
            raise
    assert last_err is not None
    raise last_err


def evaluate_speaking_audio(
    audio_bytes: bytes,
    mime_type: str | None,
    lesson_title: str,
    segment_label: str,
    reference_text: str,
    stage: str,
    recent_progress: str = "",
    speed_mode: str = "fast",
    user_api_key: str | None = None,
    access_code: str | None = None,
) -> dict[str, Any]:
    client = _get_client(user_api_key=user_api_key, access_code=access_code)
    system_prompt = load_system_prompt()
    progress_ctx = (recent_progress or "（尚無歷史紀錄）")[-900:]

    instruction = f"""
{system_prompt}

---
【當前任務：單句／短段快速聽音糾錯＋帶讀引導】
- 課程：{lesson_title}（段落：{segment_label}）
- 當前階段：{stage}
- 練習目標句：
{reference_text}

- 近期卡點（參考）：
{progress_ctx}

請仔細聽附上的法語錄音，**保持精簡、快節奏、像真實一對一面對面微調**（只抓最關鍵的 1 個、最多 2 個發音／連音／語調／文法點），**嚴格回傳單一 JSON 物件**：
{{
  "student_transcript_fr": "忠實轉錄學生實際說出的法語",
  "praise_fr": "1 句簡短溫暖的法語肯定（約 8-15 字，適合直接朗讀）",
  "correction_fr": "1-2 句精簡清楚的法語修正建議，直指最關鍵的 1-2 個發音、連音或用詞點（無 Markdown 符號）",
  "natural_version_fr": "這句話最自然道地的法語版本（與目標句同長度，供慢速帶讀與學生再發音一次）",
  "guided_repeat_prompt_fr": "簡短法語帶讀提示，例如：Écoute lentement, puis répète après moi !",
  "brief_zh_hint": "1 行極簡繁中重點（點出最關鍵的發音或文法原因）",
  "pronunciation_points": ["1-2 個關鍵發音或連音卡點"],
  "new_vocab": ["1-2 個本句實用表達"]
}}
""".strip()

    return _generate_json(
        client,
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=_normalize_mime(mime_type)),
            instruction,
        ],
        speed_mode=speed_mode,
        temperature=0.35,
    )


def verify_repeat_audio(
    audio_bytes: bytes,
    mime_type: str | None,
    target_sentence_fr: str,
    previous_points: list[str],
    speed_mode: str = "fast",
    user_api_key: str | None = None,
    access_code: str | None = None,
) -> dict[str, Any]:
    client = _get_client(user_api_key=user_api_key, access_code=access_code)

    instruction = f"""
你是溫和專業的法語老師 Hugo。學生剛聽完你的修正與慢速帶讀，現在**再次發音**這句法語：
- 目標正確句：{target_sentence_fr}
- 剛才提醒的重點：{", ".join(previous_points) if previous_points else "發音清晰與自然連音"}

請快速聆聽學生第二次錄音，判斷核心發音與流暢度是否已明顯改善到位（不須苛求播音員級完美）。
**嚴格回傳單一 JSON 物件**：
{{
  "passed": true 或 false,
  "student_repeat_transcript_fr": "學生重唸的轉錄",
  "feedback_fr": "1 句溫暖俐落的法語回饋（約 8-18 字，適合直接朗讀；若 passed=false 只指出還需微調的 1 個音並請再試一次）",
  "brief_zh_hint": "極簡一句繁中備註"
}}
""".strip()

    return _generate_json(
        client,
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=_normalize_mime(mime_type)),
            instruction,
        ],
        speed_mode=speed_mode,
        temperature=0.25,
    )


def ask_hugo_question(
    lesson_title: str,
    current_sentence: str,
    question_text: str = "",
    audio_bytes: bytes | None = None,
    mime_type: str | None = None,
    speed_mode: str = "fast",
    user_api_key: str | None = None,
    access_code: str | None = None,
) -> dict[str, Any]:
    client = _get_client(user_api_key=user_api_key, access_code=access_code)
    q_desc = (
        question_text.strip()
        if question_text and question_text.strip()
        else "（請聆聽附上的學生語音提問，學生可能用中文或法文發問）"
    )

    instruction = f"""
你是溫和、專業、擅長跨文化溝通的法語家教 Hugo。
學生正在跟讀課文時遇到不懂的單字、片語或文法，舉手向你發問：
- 當前課程：{lesson_title}
- 正在讀的這一句：{current_sentence}
- 學生提問：{q_desc}

請結合「正在讀的這一句」的語境，精簡、直覺、親切地回答，**嚴格回傳單一 JSON 物件**：
{{
  "detected_question": "精簡重述學生問了什麼（若是語音提問請轉錄重點）",
  "target_term_fr": "本次解答的核心法文單字或片語",
  "pronunciation_ipa": "該詞的音標與簡短連音提示",
  "answer_fr": "Hugo 用自然、簡單、適合朗讀的法語解釋這個詞在這句裡的意思（1-2 句，無 Markdown 符號）",
  "example_fr": "1 句自然實用的法語生活例句（無 Markdown 符號）",
  "explanation_zh": "1-2 行精簡白話的繁體中文釋義（直接講清楚這句裡的意思、語氣或用法重點）",
  "vocab_entry": "適合寫入生字本的精簡單行（格式：法文詞（音標）— 簡短中文意思）"
}}
""".strip()

    contents: list[Any] = []
    if audio_bytes:
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=_normalize_mime(mime_type)))
    contents.append(instruction)

    return _generate_json(
        client,
        contents=contents,
        speed_mode=speed_mode,
        temperature=0.35,
    )


def generate_french_quiz(
    lesson_title: str,
    reference_text: str,
    recent_progress: str = "",
    num_questions: int = 3,
    speed_mode: str = "fast",
    user_api_key: str | None = None,
    access_code: str | None = None,
) -> dict[str, Any]:
    client = _get_client(user_api_key=user_api_key, access_code=access_code)
    system_prompt = load_system_prompt()
    progress_ctx = (recent_progress or "（尚無歷史紀錄）")[-900:]

    instruction = f"""
{system_prompt}

---
【當前任務：測驗模式出題（全法語短對話情境題）】
- 課程：{lesson_title}
- 教材原文：
{reference_text}

- 近期進度：
{progress_ctx}

設計 {num_questions} 題**全法語**自然口語提問（直接以法國朋友口吻提問，無答案、無中文提示、適合口答 1-2 句）。
**嚴格回傳單一 JSON 物件**：
{{
  "intro_fr": "1 句簡短法語開場白",
  "questions": [
    {{
      "id": 1,
      "context_tag_fr": "2-4 字法語場景標籤",
      "question_fr": "全法語口語提問"
    }}
  ]
}}
""".strip()

    return _generate_json(
        client,
        contents=instruction,
        speed_mode=speed_mode,
        temperature=0.6,
    )


def evaluate_quiz_answers(
    lesson_title: str,
    reference_text: str,
    questions: list[dict[str, Any]],
    audio_items: list[tuple[bytes, str | None]],
    speed_mode: str = "fast",
    user_api_key: str | None = None,
    access_code: str | None = None,
) -> dict[str, Any]:
    client = _get_client(user_api_key=user_api_key, access_code=access_code)
    system_prompt = load_system_prompt()

    contents: list[Any] = []
    q_lines = []
    for idx, (q, (audio_bytes, mime)) in enumerate(zip(questions, audio_items), 1):
        q_lines.append(f"Question {idx} ({q.get('context_tag_fr', '')}): {q.get('question_fr', '')}")
        contents.append(f"--- 學生第 {idx} 題法語語音回答 ---")
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=_normalize_mime(mime)))

    instruction = f"""
{system_prompt}

---
【當前任務：測驗交卷後逐題精簡講評（全法語為主）】
- 課程：{lesson_title}
- 參考課文：
{reference_text}

- 題目：
{chr(10).join(q_lines)}

請依序聆聽上述 {len(questions)} 段語音回答，每題給出精簡有力的法語講評與道地母語版（供帶讀與再發音）。
**嚴格回傳單一 JSON 物件**：
{{
  "overall_praise_fr": "1-2 句法語總評",
  "results": [
    {{
      "id": 1,
      "question_fr": "原題目",
      "student_transcript_fr": "學生實際法語轉錄",
      "praise_fr": "1 句法語肯定",
      "correction_fr": "1-2 句精簡法語修正（無 Markdown 符號）",
      "natural_version_fr": "1-2 句道地法語版（供慢速帶讀與重唸）",
      "brief_zh_hint": "1 行極簡繁中重點",
      "pronunciation_points": ["1-2 個發音或連音卡點"],
      "new_vocab": ["1-2 個實用道地表達"]
    }}
  ]
}}
""".strip()
    contents.append(instruction)

    return _generate_json(
        client,
        contents=contents,
        speed_mode=speed_mode,
        temperature=0.35,
    )
