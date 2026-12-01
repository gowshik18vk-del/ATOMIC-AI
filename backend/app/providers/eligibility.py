import re

from app.schemas.models import AvailabilityStatus, FreeEligibilityStatus, NormalizedModel

_VENDOR_PREFIX_RE = re.compile(r"^[A-Za-z0-9 ._-]{2,28}:\s*")
_FREE_SUFFIX_RE = re.compile(r"(\s*\(free\)\s*|:free\b|\s*\[free\]\s*)", re.IGNORECASE)
_TOKEN_ALIAS = {
    "lfm3": "LFM3",
    "ernie": "ERNIE",
    "vl": "VL",
    "xs": "XS",
    "e4b": "E4B",
    "a55b": "A55B",
    "a52b": "A52B",
    "a12b": "A12B",
    "a3b": "A3B",
    "a4b": "A4B",
    "1t": "1T",
    "550b": "550B",
    "120b": "120B",
    "70b": "70B",
    "32b": "32B",
    "31b": "31B",
    "30b": "30B",
    "27b": "27B",
    "26b": "26B",
    "20b": "20B",
    "15b": "15B",
    "8b": "8B",
    "4b": "4B",
    "1.7b": "1.7B",
    "minimax": "MiniMax",
    "gpt": "GPT",
    "oss": "OSS",
    "glm": "GLM",
}


def clean_model_name(raw_name: str, model_id: str = "") -> str:
    """Return a clean model display name with no provider/vendor prefix or ':free' clutter."""
    candidate = (raw_name or "").strip()
    if candidate:
        candidate = _VENDOR_PREFIX_RE.sub("", candidate).strip()
        candidate = _FREE_SUFFIX_RE.sub("", candidate).strip()
        if "/" not in candidate and len(candidate) >= 2:
            return candidate

    slug = (model_id or candidate).strip()
    slug = _FREE_SUFFIX_RE.sub("", slug).strip()
    if "/" in slug:
        slug = slug.split("/", 1)[1]
    parts = [p for p in re.split(r"[-_]+", slug) if p]
    formatted: list[str] = []
    for part in parts:
        low = part.lower()
        if low in _TOKEN_ALIAS:
            formatted.append(_TOKEN_ALIAS[low])
        elif re.match(r"^\d+(\.\d+)?$", part):
            formatted.append(part)
        elif re.match(r"^v\d", low):
            formatted.append(low)
        else:
            formatted.append(part.capitalize())
    return " ".join(formatted) if formatted else (raw_name or model_id)


def canonical_model_key(model: NormalizedModel) -> str:
    """
    Generate a normalized deduplication key so identical underlying models across
    multiple providers (e.g., Nemotron 3 Ultra on OpenRouter vs NVIDIA) collapse to one entry.
    """
    slug = model.model_id.lower()
    if "/" in slug:
        slug = slug.split("/", 1)[1]
    slug = _FREE_SUFFIX_RE.sub("", slug)

    # Strip common parameter-count/quantization/variant suffixes for cross-provider matching
    slug = re.sub(r"-(instruct|preview|latest|reasoning|it)$", "", slug)
    slug = re.sub(r"-(550b-a55b|120b-a12b|30b-a3b|70b|32b|31b|27b|26b|20b|8b|4b)$", "", slug)
    slug = re.sub(r"-(instruct|preview|latest|reasoning|it)$", "", slug)
    slug_norm = re.sub(r"[^a-z0-9]", "", slug)

    name_norm = re.sub(
        r"(550b|a55b|120b|a12b|30b|a3b|instruct|preview|latest|reasoning|\bit\b)",
        "",
        model.model_name.lower(),
    )
    name_norm = re.sub(r"[^a-z0-9]", "", name_norm)
    return name_norm or slug_norm


def is_model_strictly_free(model: NormalizedModel) -> bool:
    """
    Strict zero-cost gate used by the catalogue filter, cost guard, and Auto selector.
    """
    if model.eligibility_status != FreeEligibilityStatus.VERIFIED_FREE:
        return False
    if not model.free_tier_eligible:
        return False
    if model.input_price is not None and model.input_price > 0.0:
        return False
    if model.output_price is not None and model.output_price > 0.0:
        return False
    return True


def filter_verified_free_models(models: list[NormalizedModel]) -> list[NormalizedModel]:
    """Exclude all PAID and UNKNOWN models from user-facing catalogues."""
    return [m for m in models if is_model_strictly_free(m)]


def deduplicate_models(models: list[NormalizedModel]) -> list[NormalizedModel]:
    """Keep at most one working free instance per unique underlying model."""
    provider_priority = {
        "atomic-media": 6,
        "gemini": 5,
        "groq": 4,
        "nvidia": 3,
        "cerebras": 2,
        "replicate": 2,
        "openrouter": 1,
    }
    chosen: dict[str, NormalizedModel] = {}

    for m in models:
        if m.availability_status not in (AvailabilityStatus.AVAILABLE, AvailabilityStatus.RATE_LIMITED):
            continue
        key = canonical_model_key(m)
        existing = chosen.get(key)
        if existing is None:
            chosen[key] = m
            continue

        # Prefer direct provider, larger context, or cleaner name
        m_score = (
            provider_priority.get(m.provider_id, 0),
            m.context_length or 0,
            -len(m.model_name),
        )
        e_score = (
            provider_priority.get(existing.provider_id, 0),
            existing.context_length or 0,
            -len(existing.model_name),
        )
        if m_score > e_score:
            chosen[key] = m

    deduped = list(chosen.values())
    model_ids = {m.model_id.lower() for m in deduped}
    has_concrete_flash = any(
        mid.startswith("gemini-") and "flash" in mid and "lite" not in mid and not mid.endswith("-latest")
        for mid in model_ids
    )
    has_concrete_flash_lite = any(
        mid.startswith("gemini-") and "flash-lite" in mid and not mid.endswith("-latest")
        for mid in model_ids
    )
    filtered = [
        m
        for m in deduped
        if not (
            (m.model_id.lower() == "gemini-flash-latest" and has_concrete_flash)
            or (m.model_id.lower() == "gemini-flash-lite-latest" and has_concrete_flash_lite)
        )
    ]
    return sorted(filtered, key=lambda m: m.model_name.lower())


def assign_model_credit_metadata(model: NormalizedModel) -> NormalizedModel:
    """Assign reasonable per-request credit cost, 2x coding tier, and task tag."""
    mid = model.model_id.lower()
    mname = model.model_name.lower()

    # ATOMIC AI is 100% free with 0 credits charged
    if model.model_name.strip().lower() == "atomic ai" or mid == "gemini-3-flash-preview":
        model.credit_multiplier = 0.0
        model.credit_cost = 0
        model.recommended_task = "flagship"
        return model

    if model.capabilities.video_generation:
        model.credit_multiplier = 1.0
        model.credit_cost = 1000
        model.recommended_task = "video_generation"
        return model

    if model.capabilities.image_generation:
        model.credit_multiplier = 1.0
        model.credit_cost = 500
        model.recommended_task = "image_generation"
        return model

    is_coding_or_flagship_2x = any(
        k in mid or k in mname
        for k in (
            "mistral-large",
            "nemotron-3-ultra",
            "nemotron-3.5-super",
            "nemotron-3.5-lightning",
            "nemotron-3-nano-omni",
            "gpt-oss-120b",
            "llama-3.3-70b",
        )
    )
    is_lite = any(k in mid or k in mname for k in ("flash-lite", "lfm-3", "bolt-e4b", "laguna"))

    if is_coding_or_flagship_2x:
        model.credit_multiplier = 2.0
        model.credit_cost = 120
    elif is_lite:
        model.credit_multiplier = 1.0
        model.credit_cost = 40
    else:
        model.credit_multiplier = 1.0
        model.credit_cost = 60

    if "mistral-large" in mid:
        model.recommended_task = "coding"
    elif "nemotron-3-ultra" in mid:
        model.recommended_task = "deep_research"
    elif "gemini-3.5-flash-lite" in mid or "gemini-3.1-flash-lite" in mid:
        model.recommended_task = "speed"
    else:
        model.recommended_task = None

    return model


def compute_effective_credits(model: NormalizedModel, reasoning_mode: str = "standard") -> int:
    """Calculate total credits for a turn based on model tier and Max/Ultra Max mode."""
    if (
        model.model_name.strip().lower() == "atomic ai"
        or model.model_id.lower() == "gemini-3-flash-preview"
        or model.credit_cost == 0
    ):
        return 0

    base = model.credit_cost if model.credit_cost is not None else 60
    mode_mult = {"standard": 1.0, "max": 1.5, "ultra_max": 2.0}.get(reasoning_mode, 1.0)
    return max(10, int(round(base * mode_mult)))
