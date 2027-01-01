from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_ROOT_DIR = str(Path(__file__).resolve().parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from gemini_service import (
    DEFAULT_MODEL,
    DETAILED_MODEL,
    FAST_MODEL,
    ask_hugo_question,
    evaluate_quiz_answers,
    evaluate_speaking_audio,
    generate_french_quiz,
    server_has_shared_key,
    server_requires_access_code,
    verify_repeat_audio,
)
from loader import HUGO_PROMPT_PATH, ROOT_DIR, get_lesson_and_segment, load_all_lessons
from tts_service import DEFAULT_VOICE_ID, HUGO_VOICE, list_voice_presets, synthesize_french_bytes

PUBLIC_INDEX_PATH = ROOT_DIR / "public" / "index.html"

app = FastAPI(title="Hugo — Atelier de Français (Vercel Web Edition)")


class TTSRequest(BaseModel):
    text: str
    speed: str = "normal"
    voice_id: str = DEFAULT_VOICE_ID


class QuizGenerateRequest(BaseModel):
    lesson_id: str
    segment_id: str | None = None
    num_questions: int = 3
    speed_mode: str = "fast"
    recent_progress: str = ""


@app.get("/", response_class=HTMLResponse)
async def root_page() -> HTMLResponse:
    if PUBLIC_INDEX_PATH.exists():
        return HTMLResponse(PUBLIC_INDEX_PATH.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Hugo Web API Ready</h1>")


@app.get("/favicon.ico")
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/config")
async def api_config() -> dict[str, Any]:
    return {
        "deployment": "vercel-web",
        "server_shared_key": server_has_shared_key(),
        "requires_access_code": server_requires_access_code(),
        "model": DEFAULT_MODEL,
        "fast_model": FAST_MODEL,
        "detailed_model": DETAILED_MODEL,
        "voice": HUGO_VOICE,
        "default_voice_id": DEFAULT_VOICE_ID,
        "voice_presets": list_voice_presets(),
        "prompt_source": str(HUGO_PROMPT_PATH.relative_to(ROOT_DIR)).replace("\\", "/"),
    }


@app.get("/api/lessons")
async def api_lessons() -> dict[str, Any]:
    return {"lessons": load_all_lessons()}


@app.post("/api/tts")
async def api_tts(req: TTSRequest) -> Response:
    try:
        audio_bytes = await synthesize_french_bytes(req.text, speed=req.speed, voice_id=req.voice_id)
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"TTS 產生失敗：{exc}") from exc


@app.post("/api/evaluate")
async def api_evaluate(
    audio: UploadFile = File(...),
    lesson_id: str = Form(...),
    segment_id: str = Form(""),
    stage: str = Form("Étape 2 — Correction et répétition"),
    target_text: str = Form(""),
    recent_progress: str = Form(""),
    speed_mode: str = Form("fast"),
    x_gemini_api_key: str | None = Header(default=None),
    x_access_code: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        lesson, segment = get_lesson_and_segment(lesson_id, segment_id or None)
        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="錄音檔是空的，請重新錄音。")
        ref_text = target_text.strip() or segment["text"]
        result = evaluate_speaking_audio(
            audio_bytes=audio_bytes,
            mime_type=audio.content_type,
            lesson_title=lesson["title"],
            segment_label=segment["label"],
            reference_text=ref_text,
            stage=stage,
            recent_progress=recent_progress,
            speed_mode=speed_mode,
            user_api_key=x_gemini_api_key,
            access_code=x_access_code,
        )
        return {"ok": True, "lesson": lesson["code"], "segment": segment["label"], "data": result}
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/verify-repeat")
async def api_verify_repeat(
    audio: UploadFile = File(...),
    target_sentence_fr: str = Form(...),
    previous_points_json: str = Form("[]"),
    speed_mode: str = Form("fast"),
    x_gemini_api_key: str | None = Header(default=None),
    x_access_code: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="再發音錄音檔是空的，請重錄。")
        points = json.loads(previous_points_json) if previous_points_json else []
        result = verify_repeat_audio(
            audio_bytes=audio_bytes,
            mime_type=audio.content_type,
            target_sentence_fr=target_sentence_fr,
            previous_points=points,
            speed_mode=speed_mode,
            user_api_key=x_gemini_api_key,
            access_code=x_access_code,
        )
        return {"ok": True, "data": result}
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/ask")
async def api_ask_hugo(
    lesson_id: str = Form(...),
    current_sentence: str = Form(""),
    question_text: str = Form(""),
    speed_mode: str = Form("fast"),
    audio: UploadFile | None = File(None),
    x_gemini_api_key: str | None = Header(default=None),
    x_access_code: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        lesson, segment = get_lesson_and_segment(lesson_id)
        audio_bytes = await audio.read() if audio is not None else None
        if not question_text.strip() and not audio_bytes:
            raise HTTPException(status_code=400, detail="請輸入問題、雙擊課文單字，或錄下你的語音提問。")
        sentence_ctx = current_sentence.strip() or segment["text"]
        result = ask_hugo_question(
            lesson_title=lesson["title"],
            current_sentence=sentence_ctx,
            question_text=question_text,
            audio_bytes=audio_bytes if audio_bytes else None,
            mime_type=audio.content_type if audio is not None else None,
            speed_mode=speed_mode,
            user_api_key=x_gemini_api_key,
            access_code=x_access_code,
        )
        return {"ok": True, "data": result}
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/quiz/generate")
async def api_quiz_generate(
    req: QuizGenerateRequest,
    x_gemini_api_key: str | None = Header(default=None),
    x_access_code: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        lesson, segment = get_lesson_and_segment(req.lesson_id, req.segment_id)
        quiz = generate_french_quiz(
            lesson_title=lesson["title"],
            reference_text=segment["text"],
            recent_progress=req.recent_progress,
            num_questions=max(3, min(5, req.num_questions)),
            speed_mode=req.speed_mode,
            user_api_key=x_gemini_api_key,
            access_code=x_access_code,
        )
        return {"ok": True, "lesson": lesson["code"], "data": quiz}
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/quiz/submit")
async def api_quiz_submit(
    lesson_id: str = Form(...),
    segment_id: str = Form(""),
    questions_json: str = Form(...),
    speed_mode: str = Form("fast"),
    audios: list[UploadFile] = File(...),
    x_gemini_api_key: str | None = Header(default=None),
    x_access_code: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        lesson, segment = get_lesson_and_segment(lesson_id, segment_id or None)
        questions = json.loads(questions_json)
        if len(audios) != len(questions):
            raise HTTPException(status_code=400, detail="錄音題數與測驗題數不符，請先完成全部題目錄音。")
        audio_items = [(await f.read(), f.content_type) for f in audios]
        evaluation = evaluate_quiz_answers(
            lesson_title=lesson["title"],
            reference_text=segment["text"],
            questions=questions,
            audio_items=audio_items,
            speed_mode=speed_mode,
            user_api_key=x_gemini_api_key,
            access_code=x_access_code,
        )
        return {"ok": True, "data": evaluation}
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
