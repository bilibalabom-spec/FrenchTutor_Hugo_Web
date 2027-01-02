from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from embedded_assets import HUGO_PROMPT, TEXT_FILES

ROOT_DIR = Path(__file__).resolve().parent
MATERIALS_DIR = ROOT_DIR / "01_materials"
TEXTS_DIR = MATERIALS_DIR / "texts"
PROMPT_DIR = ROOT_DIR / "02_system_prompt"
HUGO_PROMPT_PATH = PROMPT_DIR / "hugo_prompt.md"


def load_system_prompt() -> str:
    """Read 02_system_prompt/hugo_prompt.md with embedded fallback for Vercel Serverless."""
    if HUGO_PROMPT_PATH.exists():
        return HUGO_PROMPT_PATH.read_text(encoding="utf-8").strip()
    return HUGO_PROMPT.strip()


def _read_text_material(filename: str) -> str:
    path = TEXTS_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8")
    return TEXT_FILES.get(filename, "")


def _material_exists(filename: str) -> bool:
    return (TEXTS_DIR / filename).exists() or filename in TEXT_FILES


def _clean_text(raw: str) -> str:
    if "```" in raw:
        raw = raw.split("```", 1)[0]
    return raw.strip()


def _split_sentences(text: str) -> list[str]:
    """Split French text into comfortable 5-10s spoken breath phrases."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []

    raw_sentences = [
        p.strip()
        for p in re.split(
            r"(?<!\bM\.)(?<!\bMme\.)(?<!\bMlle\.)(?<=[.!?])\s+(?=[A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ—«\"])",
            cleaned,
        )
        if p.strip()
    ]

    phrases: list[str] = []
    for sent in raw_sentences:
        semi_parts = [p.strip() for p in re.split(r"(?<=;)\s+", sent) if p.strip()]
        for part in semi_parts:
            if len(part) > 155:
                sub = re.split(
                    r",\s+(?=(?:parce qu'|comme nous|et que|et enfin|mais |qui sera))",
                    part,
                    maxsplit=1,
                )
                if len(sub) == 2 and len(sub[0]) >= 35 and len(sub[1]) >= 25:
                    phrases.append(sub[0].strip() + ",")
                    phrases.append(sub[1].strip())
                    continue
            phrases.append(part)
    return phrases


def _group_paragraphs_into_parts(
    lesson_id: str,
    paragraphs: list[str],
    target_chars: int = 1250,
) -> list[dict[str, Any]]:
    """Group full-story paragraphs into balanced ~8-12 phrase practice parts."""
    if not paragraphs:
        return []

    groups: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for para in paragraphs:
        if cur and cur_len + len(para) > target_chars:
            groups.append(cur)
            cur = [para]
            cur_len = len(para)
        else:
            cur.append(para)
            cur_len += len(para)
    if cur:
        groups.append(cur)

    # Merge a tiny trailing part into the previous part
    if len(groups) > 1 and sum(len(x) for x in groups[-1]) < 450:
        groups[-2].extend(groups[-1])
        groups.pop()

    segments: list[dict[str, Any]] = []
    for i, grp in enumerate(groups, 1):
        joined = " ".join(grp)
        sents = _split_sentences(joined)
        segments.append(
            {
                "id": f"{lesson_id}_part_{i}",
                "label": f"第 {i} 部分（{len(sents)} 句）",
                "timestamp": None,
                "start_seconds": 0,
                "text": joined,
                "sentences": sents,
            }
        )
    return segments


def _parse_text_lesson(
    lesson_id: str,
    code: str,
    subtitle: str,
    filename: str,
    default_title: str,
    source_work: str,
    chapter_title: str,
    excerpt_range: str,
) -> dict[str, Any]:
    raw = _read_text_material(filename)
    clean = _clean_text(raw)
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    title = lines[0] if lines else default_title
    paragraphs = lines[1:] if len(lines) > 1 else ([clean] if clean else [])
    segments = _group_paragraphs_into_parts(lesson_id, paragraphs)
    total_words = sum(len(p.split()) for p in paragraphs)

    return {
        "id": lesson_id,
        "code": code,
        "title": title,
        "subtitle": subtitle,
        "type": "text",
        "source_work": source_work,
        "chapter_title": chapter_title,
        "excerpt_range": f"完整全文（共 {len(paragraphs)} 段 · 約 {total_words} 字 · 切為 {len(segments)} 個口說部分）",
        "source_file": f"01_materials/texts/{filename}",
        "youtube_url": None,
        "youtube_id": None,
        "full_paragraphs": paragraphs,
        "total_words": total_words,
        "segments": segments,
    }


def _timestamp_to_seconds(ts: str) -> int:
    parts = [int(p) for p in ts.split(":")]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return 0


def _parse_youtube_lesson(
    lesson_id: str,
    code: str,
    title: str,
    subtitle: str,
    filename: str,
    youtube_id: str,
    source_work: str,
    chapter_title: str,
    excerpt_range: str,
) -> dict[str, Any]:
    path = TEXTS_DIR / filename
    raw = _read_text_material(filename)
    youtube_url = f"https://www.youtube.com/watch?v={youtube_id}"

    segments: list[dict[str, Any]] = []
    section_pattern = re.compile(
        r"^###\s+(.+?)\r?\n(.*?)(?=^###\s+|^##\s+|\Z)", re.MULTILINE | re.DOTALL
    )
    idx = 0
    for match in section_pattern.finditer(raw):
        heading = match.group(1).strip()
        block = match.group(2).strip()
        if "片尾結語" in heading:
            continue
        ts_match = re.search(r"\[(\d{2}:\d{2}:\d{2})\]-\[(\d{2}:\d{2}:\d{2})\]", heading)
        ts_label = f"{ts_match.group(1)}-{ts_match.group(2)}" if ts_match else None
        start_sec = _timestamp_to_seconds(ts_match.group(1)) if ts_match else 0

        lines_clean: list[str] = []
        for ln in block.splitlines():
            ln = ln.strip()
            if not ln.startswith("- "):
                continue
            txt = re.sub(r"^-\s*`\[\d{2}:\d{2}:\d{2}\]`\s*", "", ln)
            txt = re.sub(r"\s*\*\(註：.*?\)\*\s*", "", txt).strip()
            if txt:
                lines_clean.append(txt)

        joined = " ".join(lines_clean)
        idx += 1
        segments.append(
            {
                "id": f"{lesson_id}_seg_{idx}",
                "label": re.sub(r"`", "", heading),
                "timestamp": ts_label,
                "start_seconds": start_sec,
                "text": joined,
                "sentences": _split_sentences(joined),
            }
        )

    full_paragraphs = [f"{s['label']}：{s['text']}" for s in segments if s.get("text")]
    total_words = sum(len(s["text"].split()) for s in segments if s.get("text"))

    return {
        "id": lesson_id,
        "code": code,
        "title": title,
        "subtitle": subtitle,
        "type": "youtube",
        "source_work": source_work,
        "chapter_title": chapter_title,
        "excerpt_range": excerpt_range,
        "source_file": f"01_materials/texts/{filename}",
        "youtube_url": youtube_url,
        "youtube_id": youtube_id,
        "full_paragraphs": full_paragraphs,
        "total_words": total_words,
        "segments": segments,
    }


def load_all_lessons() -> list[dict[str, Any]]:
    builders = [
        (
            "lesson_01.txt",
            lambda: _parse_text_lesson(
                lesson_id="lesson_01",
                code="Lesson 01",
                subtitle="第一課（奇數課主線｜經典文學口語與連音）",
                filename="lesson_01.txt",
                default_title="Un souvenir qu'on va chérir",
                source_work="《Le Petit Nicolas》（第一冊，Sempé-Goscinny）",
                chapter_title="第 1 篇〈Un souvenir qu'on va chérir〉",
                excerpt_range="開場前 2 段節錄（結尾句：...et que sinon il s'en irait.）",
            ),
        ),
        (
            "lesson_02_geographie_transcript.md",
            lambda: _parse_youtube_lesson(
                lesson_id="lesson_02",
                code="Lesson 02",
                title="Géographie de la France en cartes.",
                subtitle="第二課（偶數課主線｜法國地理與旅遊）",
                filename="lesson_02_geographie_transcript.md",
                youtube_id="jJw46_cCv3U",
                source_work="YouTube｜AS Pass Formation",
                chapter_title="〈Géographie de la France en cartes.〉",
                excerpt_range="全片 03:56（切分為 3 個時間戳記段落）",
            ),
        ),
        (
            "lesson_03.txt",
            lambda: _parse_text_lesson(
                lesson_id="lesson_03",
                code="Lesson 03",
                subtitle="第三課（奇數課主線｜校園口語與連音）",
                filename="lesson_03.txt",
                default_title="Clotaire a des lunettes !",
                source_work="《Le Petit Nicolas et les copains》（《小尼古拉和夥伴們》）",
                chapter_title="第 1 篇〈Clotaire a des lunettes !〉",
                excerpt_range="開場前 4 段節錄（結尾句：Agnan, il n'a pas été content...）",
            ),
        ),
        (
            "lesson_04_cuisine_transcript.md",
            lambda: _parse_youtube_lesson(
                lesson_id="lesson_04",
                code="Lesson 04",
                title="La cuisine française — Culture française (A1)",
                subtitle="第四課（偶數課主線｜法國美食文化）",
                filename="lesson_04_cuisine_transcript.md",
                youtube_id="AJIIA5zbjDY",
                source_work="YouTube｜L'atelier du français | Paris",
                chapter_title="〈La cuisine française - Culture française (Niveau A1)〉",
                excerpt_range="全片 03:17（切分為 4 個料理時間戳記段落）",
            ),
        ),
        (
            "lesson_05.txt",
            lambda: _parse_text_lesson(
                lesson_id="lesson_05",
                code="Lesson 05",
                subtitle="第五課（奇數課主線｜鄉間出遊敘事）",
                filename="lesson_05.txt",
                default_title="Le chouette bol d'air",
                source_work="《Le Petit Nicolas et les copains》（《小尼古拉和夥伴們》）",
                chapter_title="第 2 篇〈Le chouette bol d'air〉",
                excerpt_range="開場前 3 段節錄（至「...au carrefour suivant.」）",
            ),
        ),
        (
            "lesson_06_louis_xiv_transcript.md",
            lambda: _parse_youtube_lesson(
                lesson_id="lesson_06",
                code="Lesson 06",
                title="Louis XIV — Quelle Histoire (TV5 Monde)",
                subtitle="第六課（偶數課主線｜歷史與王權文化）",
                filename="lesson_06_louis_xiv_transcript.md",
                youtube_id="JqNXR73Du48",
                source_work="YouTube｜Quelle Histoire (TV5 Monde)",
                chapter_title="〈Louis XIV I Quelle Histoire - TV5 Monde〉",
                excerpt_range="全片 04:21（切分為 3 個歷史時間戳記段落）",
            ),
        ),
        (
            "lesson_07.txt",
            lambda: _parse_text_lesson(
                lesson_id="lesson_07",
                code="Lesson 07",
                subtitle="第七課（奇數課主線｜家庭日常對話）",
                filename="lesson_07.txt",
                default_title="Les crayons de couleur",
                source_work="《Le Petit Nicolas et les copains》（《小尼古拉和夥伴們》）",
                chapter_title="第 3 篇〈Les crayons de couleur〉",
                excerpt_range="開場精華 8 句節錄（至「...mes crayons de couleur.」）",
            ),
        ),
        (
            "lesson_08_regions_transcript.md",
            lambda: _parse_youtube_lesson(
                lesson_id="lesson_08",
                code="Lesson 08",
                title="Les régions de France ! — Le French Club",
                subtitle="第八課（偶數課主線｜區域與旅行版圖）",
                filename="lesson_08_regions_transcript.md",
                youtube_id="BWulZ2a43SA",
                source_work="YouTube｜Le French Club",
                chapter_title="〈Apprendre le français : les RÉGIONS de FRANCE !〉",
                excerpt_range="全片 15:07（優先練習前 3:49 共 3 大區；其餘 10 大區列為延伸索引）",
            ),
        ),
        (
            "lesson_09.txt",
            lambda: _parse_text_lesson(
                lesson_id="lesson_09",
                code="Lesson 09",
                subtitle="第九課（奇數課主線｜露營口語對白）",
                filename="lesson_09.txt",
                default_title="Les campeurs",
                source_work="《Le Petit Nicolas et les copains》（《小尼古拉和夥伴們》）",
                chapter_title="第 4 篇〈Les campeurs〉",
                excerpt_range="開場對話 7 句節錄（至「...dans le terrain vague !」）",
            ),
        ),
        (
            "lesson_10_feuilles_mortes_transcript.md",
            lambda: _parse_youtube_lesson(
                lesson_id="lesson_10",
                code="Lesson 10",
                title="Les feuilles mortes — Yves Montand",
                subtitle="第十課（偶數課主線｜香頌與詩意收尾｜備援卡待人工校對原詞）",
                filename="lesson_10_feuilles_mortes_transcript.md",
                youtube_id="Ur9XthDjkq0",
                source_work="YouTube｜amdr19（詞：Jacques Prévert｜曲：Joseph Kosma）",
                chapter_title="〈Les feuilles mortes - Yves Montand〉",
                excerpt_range="全曲 03:22（3 段詩意詞彙與音樂語感備援卡，需人工校對原詞）",
            ),
        ),
    ]

    lessons: list[dict[str, Any]] = []
    for fname, fn in builders:
        if _material_exists(fname):
            lessons.append(fn())
    return lessons


def get_lesson_and_segment(lesson_id: str, segment_id: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    lessons = {l["id"]: l for l in load_all_lessons()}
    if lesson_id not in lessons:
        raise ValueError(f"Unknown lesson_id: {lesson_id}")
    lesson = lessons[lesson_id]
    segs = lesson["segments"]
    if not segs:
        raise ValueError(f"Lesson {lesson_id} has no segments")
    if segment_id:
        for s in segs:
            if s["id"] == segment_id:
                return lesson, s
    return lesson, segs[0]
