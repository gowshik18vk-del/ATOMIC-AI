from dataclasses import dataclass
import json
import re
from typing import Any, Optional

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Artifact
from app.schemas.artifacts import ArtifactFile, ArtifactOut


@dataclass
class ArtifactIntent:
    project_type: str  # "website" | "game" | "application"
    is_modification: bool = False


@dataclass
class ImageIntent:
    prompt: str
    aspect_ratio: str = "1:1"
    dimensions: str = "1024 × 1024"


@dataclass
class VideoIntent:
    prompt: str


_IMAGE_NOUNS = (
    "image",
    "picture",
    "photo",
    "photograph",
    "illustration",
    "artwork",
    "logo",
    "poster",
    "wallpaper",
    "portrait",
    "sketch",
    "icon",
)

_IMAGE_VERBS = (
    "create",
    "generate",
    "make",
    "draw",
    "paint",
    "render",
    "design",
)

_VIDEO_NOUNS = (
    "video",
    "clip",
    "animation",
    "motion",
    "cinematic",
    "movie",
    "reel",
    "footage",
    "short",
)

_VIDEO_VERBS = (
    "create",
    "generate",
    "make",
    "produce",
    "animate",
    "render",
    "record",
)

_ASPECT_DIMENSIONS = {
    "1:1": "1024 × 1024",
    "16:9": "1344 × 768",
    "9:16": "768 × 1344",
    "4:3": "1152 × 896",
    "3:4": "896 × 1152",
}


def detect_image_intent(prompt: str) -> Optional[ImageIntent]:
    """Detect explicit image-creation requests and resolve target aspect ratio and dimensions."""
    raw = " ".join((prompt or "").strip().split())
    text = raw.lower()
    if not text:
        return None

    clean_prompt = raw
    is_explicit_tag = False
    if text.startswith("[image]"):
        clean_prompt = raw[7:].strip()
        text = clean_prompt.lower()
        is_explicit_tag = True
    elif text.startswith("image:"):
        clean_prompt = raw[6:].strip()
        text = clean_prompt.lower()
        is_explicit_tag = True

    if not is_explicit_tag:
        if any(text.startswith(prefix) for prefix in _NON_ARTIFACT_PREFIXES):
            return None

        has_verb = any(re.search(rf"\b{re.escape(v)}\b", text) for v in _IMAGE_VERBS)
        has_noun = any(re.search(rf"\b{re.escape(n)}s?\b", text) for n in _IMAGE_NOUNS)
        if not (has_verb and has_noun):
            return None

        # Do not steal explicit website/game builds unless the user specifically asks for an image/mockup
        if any(kw in text for kw in _GAME_KEYWORDS) and "image" not in text and "poster" not in text:
            return None

    aspect_ratio = "1:1"
    if "16:9" in text or "landscape" in text or "widescreen" in text or "wallpaper" in text:
        aspect_ratio = "16:9"
    elif "9:16" in text or "vertical" in text or "phone" in text or "story" in text:
        aspect_ratio = "9:16"
    elif "4:3" in text:
        aspect_ratio = "4:3"
    elif "3:4" in text or "portrait" in text:
        aspect_ratio = "3:4"

    return ImageIntent(
        prompt=clean_prompt or raw,
        aspect_ratio=aspect_ratio,
        dimensions=_ASPECT_DIMENSIONS[aspect_ratio],
    )


def detect_video_intent(prompt: str) -> Optional[VideoIntent]:
    """Detect explicit video-creation requests."""
    raw = " ".join((prompt or "").strip().split())
    text = raw.lower()
    if not text:
        return None

    if text.startswith("[video]"):
        clean_prompt = raw[7:].strip()
        return VideoIntent(prompt=clean_prompt or raw)
    if text.startswith("video:"):
        clean_prompt = raw[6:].strip()
        return VideoIntent(prompt=clean_prompt or raw)

    if any(text.startswith(prefix) for prefix in _NON_ARTIFACT_PREFIXES):
        return None

    has_verb = any(re.search(rf"\b{re.escape(v)}\b", text) for v in _VIDEO_VERBS)
    has_noun = any(re.search(rf"\b{re.escape(n)}s?\b", text) for n in _VIDEO_NOUNS)
    if not (has_verb and has_noun):
        return None

    if any(kw in text for kw in _GAME_KEYWORDS) and "video" not in text and "animation" not in text:
        return None

    return VideoIntent(prompt=raw)


_NON_ARTIFACT_PREFIXES = (
    "what is ",
    "what are ",
    "explain ",
    "how does ",
    "how do ",
    "why does ",
    "tell me about ",
    "define ",
    "compare ",
    "summarize ",
    "show me the source code",
    "show the source code",
    "show me the code",
)

_NON_WEB_LANGUAGES = (
    "python",
    "c++",
    "cpp",
    "java ",
    "rust",
    "golang",
    "go ",
    "sql ",
    "bash",
    "powershell",
    "c#",
    "ruby",
    "php",
    "kotlin",
    "swift",
)

_BUILD_VERBS = (
    "create",
    "build",
    "make",
    "design",
    "generate",
    "develop",
    "craft",
    "write",
    "code",
)

_GAME_KEYWORDS = (
    "game",
    "snake",
    "tetris",
    "pong",
    "tic tac toe",
    "tic-tac-toe",
    "racing",
    "flappy",
    "breakout",
    "chess",
    "puzzle",
    "minesweeper",
    "2048",
    "arcade",
    "platformer",
    "shooter",
    "memory match",
    "wordle",
    "quiz",
    "dino",
    "space invaders",
    "sudoku",
)

_APP_KEYWORDS = (
    "calculator",
    "todo",
    "to-do",
    "stopwatch",
    "timer",
    "pomodoro",
    "weather app",
    "notes app",
    "kanban",
    "drawing app",
    "paint app",
    "music player",
    "drum machine",
    "piano",
    "converter",
    "dashboard",
    "web app",
    "webapp",
    "mini app",
    "application",
    "expense tracker",
    "clock",
    "calendar app",
    "password generator",
    "markdown editor",
)

_WEBSITE_KEYWORDS = (
    "website",
    "web site",
    "webpage",
    "web page",
    "landing page",
    "portfolio",
    "homepage",
    "home page",
    "blog page",
    "storefront",
    "ecommerce",
    "e-commerce",
    "html page",
    "html site",
    "ui page",
)

_MODIFICATION_KEYWORDS = (
    "update",
    "change",
    "modify",
    "edit",
    "fix",
    "add ",
    "remove ",
    "improve",
    "redesign",
    "restyle",
    "make it",
    "make the",
    "turn it",
    "color",
    "theme",
    "score",
    "button",
    "faster",
    "slower",
    "darker",
    "lighter",
    "responsive",
)


def detect_artifact_intent(
    prompt: str,
    has_existing_artifact: bool = False,
    existing_project_type: str = "website",
) -> Optional[ArtifactIntent]:
    """Detect whether a user prompt requests building or updating an interactive website, game, or web app."""
    text = " ".join((prompt or "").strip().lower().split())
    if not text:
        return None

    # Explicit non-artifact educational / code-only requests
    if any(text.startswith(prefix) for prefix in _NON_ARTIFACT_PREFIXES):
        return None

    has_web_explicit = any(kw in text for kw in _WEBSITE_KEYWORDS + _APP_KEYWORDS + _GAME_KEYWORDS)
    if any(lang in text for lang in _NON_WEB_LANGUAGES) and not has_web_explicit:
        return None

    # Check if it's a direct build request
    has_build_verb = any(re.search(rf"\b{re.escape(v)}\b", text) for v in _BUILD_VERBS)

    if any(kw in text for kw in _GAME_KEYWORDS) and (has_build_verb or "playable" in text or "browser" in text):
        return ArtifactIntent(project_type="game", is_modification=has_existing_artifact)

    if any(kw in text for kw in _APP_KEYWORDS) and (has_build_verb or "interactive" in text or "working" in text):
        return ArtifactIntent(project_type="application", is_modification=has_existing_artifact)

    if any(kw in text for kw in _WEBSITE_KEYWORDS) and (has_build_verb or "interactive" in text or "modern" in text):
        return ArtifactIntent(project_type="website", is_modification=has_existing_artifact)

    # Follow-up modification inside a conversation that already has an artifact
    if has_existing_artifact and any(kw in text for kw in _MODIFICATION_KEYWORDS):
        if not text.startswith(("what", "why", "how", "explain", "show me the code")):
            return ArtifactIntent(project_type=existing_project_type or "website", is_modification=True)

    return None


def build_artifact_system_instruction(
    intent: ArtifactIntent,
    existing_artifact: Optional[Artifact] = None,
) -> str:
    """Build strict structured output instructions for generating a self-contained HTML artifact."""
    type_label = intent.project_type
    base = (
        f"Interactive Artifact Builder Mode ({type_label.upper()}):\n"
        f"The user wants a real, working, interactive {type_label} rendered directly in Atomic AI's live preview.\n"
        "You MUST NOT output raw HTML, CSS, JavaScript, or JSON code blocks in your conversational reply.\n"
        "Instead, respond with:\n"
        "1. A brief 1-2 sentence conversational summary for the user (no code).\n"
        "2. Immediately followed by an <atomic_artifact>...</atomic_artifact> block containing a single valid JSON object:\n"
        "<atomic_artifact>\n"
        "{\n"
        '  "assistant_message": "Short friendly message confirming the preview is ready.",\n'
        '  "title": "Concise Project Title",\n'
        '  "description": "One-sentence description of the project.",\n'
        f'  "project_type": "{type_label}",\n'
        '  "entry_file": "index.html",\n'
        '  "files": [\n'
        '    {\n'
        '      "path": "index.html",\n'
        '      "language": "html",\n'
        '      "content": "<!DOCTYPE html>..."\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "</atomic_artifact>\n\n"
        "Technical Requirements for index.html:\n"
        "- Must be a complete, self-contained HTML5 document with all CSS inside <style> and all JavaScript inside <script>.\n"
        "- Do NOT rely on external CDNs, external fonts, external scripts, or external APIs (they are blocked by the sandbox CSP).\n"
        "- Use in-memory JavaScript state instead of localStorage, sessionStorage, or document.cookie.\n"
        "- Prefer pure JavaScript logic (avoid eval() or new Function() for math/calculators; write a simple expression parser or operator state machine).\n"
        "- Never reference window.parent, window.top, or any API keys.\n"
        "- Ensure every button, form, navigation link, animation, and game control actually works cleanly on both desktop and mobile."
    )

    if intent.project_type == "game":
        base += (
            "\n\nGame Builder Requirements:\n"
            "- Build an immediately PLAYABLE browser game using HTML5 <canvas> (2D or pseudo-3D/raycast/perspective projection) or interactive DOM + requestAnimationFrame.\n"
            "- Include a clear Start / Play & Restart button, live score/level/health HUD, collision detection, and game-over/win state.\n"
            "- Support BOTH keyboard controls (Arrow keys / WASD / Spacebar) AND on-screen mouse/touch controls so it is playable anywhere.\n"
            "- Ensure the canvas auto-focuses or captures key presses cleanly inside an iframe (call window.focus() on click/start and preventDefault on Arrow/Space keys)."
        )
    elif intent.project_type == "website":
        base += (
            "\n\nWebsite Builder Requirements:\n"
            "- Build a complete, polished, responsive multi-section website with clean typography, real layout structure, interactive navigation/tabs/forms, and working client-side interactions.\n"
            "- Include realistic copy, structured sections (hero, features, content/pricing/cards, footer), and smooth interactive states."
        )

    if intent.is_modification and existing_artifact and existing_artifact.files:
        entry = next(
            (f for f in existing_artifact.files if f.get("path") == existing_artifact.entry_file),
            existing_artifact.files[0],
        )
        existing_html = str(entry.get("content", ""))[:24000]
        base += (
            f"\n\nExisting Artifact to Modify (Title: {existing_artifact.title}, Revision {existing_artifact.revision}):\n"
            f"Update and improve the following HTML based on the user's latest request while preserving working functionality:\n"
            f"```html\n{existing_html}\n```"
        )

    return base


def _normalize_html_document(html: str, title: str) -> str:
    stripped = html.strip()
    if not stripped:
        return ""
    lower = stripped.lower()
    if "<html" not in lower:
        return (
            "<!DOCTYPE html>\n"
            '<html lang="en">\n<head>\n'
            '<meta charset="UTF-8" />\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
            f"<title>{title}</title>\n"
            "</head>\n<body>\n"
            f"{stripped}\n"
            "</body>\n</html>"
        )
    if "<!doctype" not in lower:
        return "<!DOCTYPE html>\n" + stripped
    return stripped


def _default_assistant_message(project_type: str, title: str) -> str:
    if project_type == "game":
        return f"Your **{title}** game is ready. Play it below or open full screen."
    if project_type == "application":
        return f"Your **{title}** application is ready to use below."
    return f"Your **{title}** website is ready. Preview it below."


def parse_artifact_response(
    raw_text: str,
    default_project_type: str = "website",
    fallback_title: str = "Interactive Project",
) -> tuple[str, Optional[dict[str, Any]]]:
    """Parse structured <atomic_artifact> JSON or fallback HTML/JSON blocks from model output."""
    text = (raw_text or "").strip()
    if not text:
        return "", None

    # 1. Primary: <atomic_artifact>...</atomic_artifact> (or unclosed <atomic_artifact> if truncated)
    tag_match = re.search(r"<atomic_artifact>\s*(.*?)(?:</atomic_artifact>|$)", text, flags=re.DOTALL | re.IGNORECASE)
    if tag_match:
        pre_text = text[: tag_match.start()].strip()
        json_candidate = tag_match.group(1).strip()
        # Strip accidental markdown code fences inside <atomic_artifact>
        json_candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", json_candidate, flags=re.DOTALL).strip()
        parsed = _try_parse_artifact_json(json_candidate, default_project_type, fallback_title)
        if parsed:
            msg = parsed.pop("assistant_message", "") or pre_text or _default_assistant_message(
                parsed["project_type"], parsed["title"]
            )
            return _clean_conversational_message(msg, parsed["project_type"], parsed["title"]), parsed

    # 2. Fallback: ```json ... ``` containing "files"
    json_fence = re.search(r"```json\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if json_fence:
        parsed = _try_parse_artifact_json(json_fence.group(1).strip(), default_project_type, fallback_title)
        if parsed:
            pre_text = text[: json_fence.start()].strip()
            msg = parsed.pop("assistant_message", "") or pre_text or _default_assistant_message(
                parsed["project_type"], parsed["title"]
            )
            return _clean_conversational_message(msg, parsed["project_type"], parsed["title"]), parsed

    # 3. Fallback: raw ```html ... ``` block (plus optional ```css and ```js blocks)
    html_fence = re.search(r"```html?\s*(.*?)(?:```|$)", text, flags=re.DOTALL | re.IGNORECASE)
    if html_fence:
        html_code = html_fence.group(1).strip()
        if html_code:
            pre_text = text[: html_fence.start()].strip()
            post_text = text[html_fence.end() :].strip()
            title = _extract_html_title(html_code) or fallback_title
            files = [
                {
                    "path": "index.html",
                    "language": "html",
                    "content": _normalize_html_document(html_code, title),
                }
            ]
            css_fence = re.search(r"```css\s*(.*?)(?:```|$)", text, flags=re.DOTALL | re.IGNORECASE)
            if css_fence and css_fence.group(1).strip():
                files.append({"path": "styles.css", "language": "css", "content": css_fence.group(1).strip()})
            js_fence = re.search(r"```(?:js|javascript)\s*(.*?)(?:```|$)", text, flags=re.DOTALL | re.IGNORECASE)
            if js_fence and js_fence.group(1).strip():
                files.append({"path": "script.js", "language": "javascript", "content": js_fence.group(1).strip()})

            msg = pre_text or post_text or _default_assistant_message(default_project_type, title)
            return _clean_conversational_message(msg, default_project_type, title), {
                "title": title,
                "description": f"Interactive {default_project_type} generated by Atomic AI.",
                "project_type": default_project_type,
                "runtime_type": "html",
                "entry_file": "index.html",
                "files": files,
            }

    # 4. Fallback: raw <!DOCTYPE html> or <html> document in response (even if closing </html> was truncated)
    raw_html_match = re.search(r"(<!DOCTYPE\s+html.*|<html.*)", text, flags=re.DOTALL | re.IGNORECASE)
    if raw_html_match:
        html_code = raw_html_match.group(1).strip()
        # Strip trailing </atomic_artifact> or ``` if present
        html_code = re.sub(r"(?:</atomic_artifact>|```)\s*$", "", html_code, flags=re.IGNORECASE).strip()
        if "</html>" in html_code.lower():
            end_idx = html_code.lower().rfind("</html>") + len("</html>")
            html_code = html_code[:end_idx]
        title = _extract_html_title(html_code) or fallback_title
        pre_text = text[: raw_html_match.start()].strip()
        msg = pre_text or _default_assistant_message(default_project_type, title)
        return _clean_conversational_message(msg, default_project_type, title), {
            "title": title,
            "description": f"Interactive {default_project_type} generated by Atomic AI.",
            "project_type": default_project_type,
            "runtime_type": "html",
            "entry_file": "index.html",
            "files": [
                {
                    "path": "index.html",
                    "language": "html",
                    "content": _normalize_html_document(html_code, title),
                }
            ],
        }

    return text, None


def _try_parse_artifact_json(
    raw_json: str,
    default_project_type: str,
    fallback_title: str,
) -> Optional[dict[str, Any]]:
    data: Any = None
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        try:
            data = json.loads(raw_json, strict=False)
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None

    raw_files = data.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        return None

    title = str(data.get("title") or fallback_title).strip()[:255] or fallback_title
    project_type = str(data.get("project_type") or default_project_type).strip().lower()
    if project_type not in ("website", "game", "application"):
        project_type = default_project_type

    normalized_files: list[dict[str, str]] = []
    for f in raw_files:
        if not isinstance(f, dict):
            continue
        path = str(f.get("path") or "index.html").strip()[:255]
        content = str(f.get("content") or "")
        language = str(f.get("language") or _infer_language(path)).strip()[:32]
        if not content.strip():
            continue
        if path.endswith(".html") or language == "html":
            content = _normalize_html_document(content, title)
        normalized_files.append({"path": path, "language": language, "content": content})

    if not normalized_files:
        return None

    entry_file = str(data.get("entry_file") or normalized_files[0]["path"]).strip()
    if not any(f["path"] == entry_file for f in normalized_files):
        entry_file = normalized_files[0]["path"]

    return {
        "assistant_message": str(data.get("assistant_message") or "").strip(),
        "title": title,
        "description": str(data.get("description") or "").strip(),
        "project_type": project_type,
        "runtime_type": "html",
        "entry_file": entry_file,
        "files": normalized_files,
    }


def _infer_language(path: str) -> str:
    lower = path.lower()
    if lower.endswith(".html") or lower.endswith(".htm"):
        return "html"
    if lower.endswith(".css"):
        return "css"
    if lower.endswith(".js"):
        return "javascript"
    if lower.endswith(".json"):
        return "json"
    return "text"


def _extract_html_title(html: str) -> Optional[str]:
    m = re.search(r"<title>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    if m:
        cleaned = " ".join(m.group(1).strip().split())
        if cleaned:
            return cleaned[:120]
    return None


def _clean_conversational_message(msg: str, project_type: str, title: str) -> str:
    # Remove any stray code fences from the conversational message
    cleaned = re.sub(r"```[\s\S]*?```", "", msg).strip()
    cleaned = re.sub(r"<atomic_artifact>[\s\S]*?</atomic_artifact>", "", cleaned, flags=re.IGNORECASE).strip()
    if not cleaned:
        return _default_assistant_message(project_type, title)
    return cleaned


def get_latest_conversation_artifact(db: Session, conversation_id: str) -> Optional[Artifact]:
    return db.scalar(
        select(Artifact)
        .where(Artifact.conversation_id == conversation_id)
        .order_by(Artifact.created_at.desc())
        .limit(1)
    )


def save_artifact(
    db: Session,
    *,
    conversation_id: str,
    message_id: str,
    artifact_data: dict[str, Any],
    parent_artifact: Optional[Artifact] = None,
) -> Artifact:
    revision = (parent_artifact.revision + 1) if parent_artifact else 1
    validated_files = [ArtifactFile(**f).model_dump() for f in artifact_data["files"]]
    artifact = Artifact(
        conversation_id=conversation_id,
        message_id=message_id,
        title=artifact_data["title"],
        description=artifact_data.get("description", ""),
        project_type=artifact_data.get("project_type", "website"),
        runtime_type=artifact_data.get("runtime_type", "html"),
        entry_file=artifact_data.get("entry_file", "index.html"),
        files=validated_files,
        revision=revision,
        parent_artifact_id=parent_artifact.id if parent_artifact else None,
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def get_artifact_out(db: Session, artifact_id: str) -> ArtifactOut:
    artifact = db.get(Artifact, artifact_id)
    if not artifact:
        raise AppError(
            code="artifact_not_found",
            message="Artifact not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return ArtifactOut.model_validate(artifact)


def list_conversation_artifacts(db: Session, conversation_id: str) -> list[ArtifactOut]:
    rows = db.scalars(
        select(Artifact)
        .where(Artifact.conversation_id == conversation_id)
        .order_by(Artifact.created_at.asc())
    ).all()
    return [ArtifactOut.model_validate(a) for a in rows]
