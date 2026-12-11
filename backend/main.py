"""Local FastAPI backend bridging AgriGrow UI with AutoScientist Colab VLM & Adaption API."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT_DIR / ".adaption_state.json"
CONTACT_LOG = Path(__file__).resolve().parent / "contact_submissions.jsonl"

load_dotenv(ROOT_DIR / ".env")

app = FastAPI(title="AgriGrow AI Plant Doctor Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_http_client: httpx.AsyncClient | None = None
_diagnosis_cache: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
MAX_CACHE_ENTRIES = 64


def get_http_client() -> httpx.AsyncClient:
    """Reuse a persistent AsyncClient so TLS/TCP connections stay pooled across scans."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(timeout=95.0)
    return _http_client


def read_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def get_config() -> dict[str, str]:
    state = read_state()
    return {
        "adaption_key": os.environ.get("ADAPTION_API_KEY", "").strip(),
        "colab_url": os.environ.get("COLAB_MODEL_URL", "").strip().rstrip("/"),
        "knowledge_dataset_id": (
            os.environ.get("ADAPTION_KNOWLEDGE_DATASET_ID", "").strip()
            or str(state.get("knowledge_dataset_id", ""))
        ),
        "stack_slug": os.environ.get("ADAPTION_STACK_SLUG", "").strip(),
        "vision_model": os.environ.get("ADAPTION_VISION_MODEL", "gemma-4-31b-it").strip(),
        "chat_model": os.environ.get("ADAPTION_CHAT_MODEL", "gemma-4-31b-it").strip(),
        "autoscientist_run_id": str(state.get("autoscientist_run_id", "")),
    }


PLANT_SYSTEM_PROMPT = """You are an expert agricultural scientist and plant pathologist.
Analyze ONLY the provided image. Treat every request independently.

First validate the image:
- If no plant or leaf is visible, OR the image is too blurry/dark/overexposed to inspect symptoms, return problemName = "Unable to Analyze" and confidence = 0.

Return ONLY valid JSON (no markdown, no code fences) matching this exact shape:
{
  "problemName": string,
  "problemNameLocal": string,
  "confidence": number (0-100),
  "visibleSymptoms": string,
  "nutrientDeficiencies": string,
  "cause": string,
  "organicTreatment": string,
  "chemicalTreatment": string,
  "preventionTips": string[],
  "severity": "low" | "medium" | "high"
}

Rules:
- If image is not analyzable: problemName MUST be "Unable to Analyze", confidence MUST be 0.
- If healthy: problemName MUST be "Healthy Plant", confidence 70-95, nutrientDeficiencies = "None detected".
- Mention possible nutrient deficiencies (e.g. Nitrogen, Potassium, Magnesium, Iron, Zinc) when yellowing, interveinal chlorosis, or necrotic margins appear.
- Give practical organic treatments first, then safe chemical options with precautions."""


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Strip markdown fences or stray prose and parse the JSON diagnosis."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
    if cleaned.endswith("```"):
        cleaned = re.sub(r"```\s*$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def normalize_diagnosis(raw: dict[str, Any], model_source: str) -> dict[str, Any]:
    problem_name = str(raw.get("problemName") or "Unable to Analyze").strip()
    try:
        raw_conf = float(raw.get("confidence", 0))
        if 0 < raw_conf <= 1.0:
            raw_conf *= 100.0
        confidence = max(0, min(100, int(round(raw_conf))))
    except (TypeError, ValueError):
        confidence = 0

    sev = str(raw.get("severity") or "low").lower().strip()
    if sev not in {"low", "medium", "high"}:
        sev = "low"

    tips = raw.get("preventionTips")
    if isinstance(tips, list):
        prevention = [str(x) for x in tips[:8] if str(x).strip()]
    else:
        prevention = []

    if problem_name == "Unable to Analyze":
        confidence = 0
        if not raw.get("cause"):
            raw["cause"] = "The image is not clear enough to identify plant symptoms. Please retake the photo."

    return {
        "problemName": problem_name,
        "problemNameLocal": str(raw.get("problemNameLocal") or problem_name),
        "confidence": confidence,
        "visibleSymptoms": str(raw.get("visibleSymptoms") or ""),
        "nutrientDeficiencies": str(raw.get("nutrientDeficiencies") or "None obvious; verify with soil test if symptoms persist."),
        "cause": str(raw.get("cause") or ""),
        "organicTreatment": str(raw.get("organicTreatment") or ""),
        "chemicalTreatment": str(raw.get("chemicalTreatment") or ""),
        "preventionTips": prevention,
        "severity": sev,
        "modelSource": model_source,
    }


def extract_adaption_text(resp_json: dict[str, Any]) -> str:
    if isinstance(resp_json.get("output_text"), str) and resp_json["output_text"].strip():
        return resp_json["output_text"]
    chunks: list[str] = []
    for item in resp_json.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") in {"output_text", "text"} and part.get("text"):
                    chunks.append(part["text"])
    return "\n".join(chunks).strip()


class AnalyzePlantRequest(BaseModel):
    imageBase64: str
    language: str = "English"


class ChatMessage(BaseModel):
    role: str
    content: str


class AgriChatRequest(BaseModel):
    messages: list[ChatMessage]
    language: str = "English"


class ContactRequest(BaseModel):
    name: str
    email: str
    message: str


@app.get("/api/health")
def health() -> dict[str, Any]:
    cfg = get_config()
    return {
        "status": "ok",
        "colabConfigured": bool(cfg["colab_url"]),
        "adaptionConfigured": bool(cfg["adaption_key"]),
        "knowledgeDatasetId": cfg["knowledge_dataset_id"] or None,
        "autoscientistRunId": cfg["autoscientist_run_id"] or None,
    }


@app.post("/api/analyze-plant")
async def analyze_plant(payload: AnalyzePlantRequest) -> JSONResponse:
    if not payload.imageBase64 or not payload.imageBase64.startswith("data:image"):
        raise HTTPException(status_code=400, detail="Valid base64 image data URL is required.")

    cfg = get_config()
    target_lang = (payload.language or "English").strip()[:40] or "English"
    full_hash = hashlib.sha256(payload.imageBase64.encode("utf-8")).hexdigest()
    image_id = full_hash[:16]
    cache_key = (full_hash, target_lang, cfg["colab_url"])

    if cache_key in _diagnosis_cache:
        _diagnosis_cache.move_to_end(cache_key)
        return JSONResponse({"diagnosis": _diagnosis_cache[cache_key]})

    user_prompt = (
        f"Image ID: {image_id}\n"
        f"Analyze this plant leaf image.\n"
        f"LANGUAGE REQUIREMENT:\n"
        f'- "problemName" MUST stay in English (use "Healthy Plant" or "Unable to Analyze" when applicable).\n'
        f'- "problemNameLocal" is the problem name written in {target_lang}.\n'
        f'- Write visibleSymptoms, nutrientDeficiencies, cause, organicTreatment, chemicalTreatment, '
        f"and every item of preventionTips in simple, farmer-friendly {target_lang}."
    )

    raw_model_output: str | None = None
    model_source = "Unknown"

    has_adaption_rag = bool(cfg["adaption_key"])
    if has_adaption_rag:
        # Minimal VLM output (~22 tokens) minimizes 31B GPU decoding latency;
        # fast Adaption text model expands full treatments & localization in ~2-3s.
        vision_prompt = (
            f"Image ID: {image_id}\n"
            "Classify this plant leaf. Return ONLY compact JSON:\n"
            '{"problemName": string ("Healthy Plant" or "Unable to Analyze" or crop+disease), '
            '"confidence": integer (0-100), '
            '"severity": "low" | "medium" | "high"}'
        )
        vlm_max_tokens = 55
    else:
        vision_prompt = (
            f"Image ID: {image_id}\n"
            "Inspect this plant leaf image. Return ONLY compact JSON (no markdown) with:\n"
            '{"problemName": string ("Healthy Plant" or "Unable to Analyze" or exact crop+disease), '
            '"confidence": number (0-100), '
            '"visibleSymptoms": string (1 short sentence), '
            '"nutrientDeficiencies": string (1 short sentence), '
            '"severity": "low" | "medium" | "high"}'
        )
        vlm_max_tokens = 220

    http = get_http_client()
    if True:
        # 1. Primary path: User's AutoScientist-trained VLM served on Colab/Kaggle
        if cfg["colab_url"]:
            try:
                resp = await http.post(
                    f"{cfg['colab_url']}/v1/chat/completions",
                    json={
                        "model": "autoscientist-plant-doctor",
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": vision_prompt},
                                    {"type": "image_url", "image_url": {"url": payload.imageBase64}},
                                ],
                            },
                        ],
                        "temperature": 0.0,
                        "max_tokens": vlm_max_tokens,
                    },
                )
                if resp.is_success:
                    data = resp.json()
                    vlm_text = data["choices"][0]["message"]["content"]
                    vlm_json = extract_json_object(vlm_text)

                    # Enrich treatments + localize into target_lang using fast Adaption model (single-turn, ~2-3s)
                    if cfg["adaption_key"] and vlm_json.get("problemName") != "Unable to Analyze":
                        if isinstance(vlm_json.get("confidence"), (int, float)) and 0 < vlm_json["confidence"] <= 1.0:
                            vlm_json["confidence"] = round(vlm_json["confidence"] * 100)
                        enrich_prompt = (
                            f"Vision diagnosis from trained plant pathology VLM:\n{json.dumps(vlm_json)}\n\n"
                            f"Using that exact diagnosis, return ONLY valid JSON matching:\n"
                            '{"problemName": string (English), "problemNameLocal": string, '
                            '"confidence": number (0-100), "visibleSymptoms": string, "nutrientDeficiencies": string, '
                            '"cause": string, "organicTreatment": string, "chemicalTreatment": string, '
                            '"preventionTips": string[], "severity": "low"|"medium"|"high"}\n'
                            f"Write problemNameLocal and all descriptive/treatment fields in simple, farmer-friendly {target_lang}."
                        )
                        fast_enrich_model = os.environ.get("ADAPTION_ENRICH_MODEL", "gemma-4-26b-a4b-it").strip()
                        rag_body: dict[str, Any] = {
                            "model": fast_enrich_model,
                            "instructions": PLANT_SYSTEM_PROMPT,
                            "input": enrich_prompt,
                        }
                        rag_resp = await http.post(
                            "https://api.prod.adaptionlabs.ai/api/v1/responses",
                            headers={
                                "Authorization": f"Bearer {cfg['adaption_key']}",
                                "Content-Type": "application/json",
                            },
                            json=rag_body,
                        )
                        if not rag_resp.is_success and fast_enrich_model != cfg["chat_model"]:
                            rag_body["model"] = cfg["chat_model"]
                            rag_resp = await http.post(
                                "https://api.prod.adaptionlabs.ai/api/v1/responses",
                                headers={
                                    "Authorization": f"Bearer {cfg['adaption_key']}",
                                    "Content-Type": "application/json",
                                },
                                json=rag_body,
                            )
                        if rag_resp.is_success:
                            raw_model_output = extract_adaption_text(rag_resp.json())
                            model_source = "Powered by Adaption AutoScientist VLM"
                        else:
                            raw_model_output = json.dumps(vlm_json)
                            model_source = "Powered by Adaption AutoScientist VLM"
                    else:
                        raw_model_output = json.dumps(vlm_json)
                        model_source = "Powered by Adaption AutoScientist VLM"
                else:
                    print(f"[analyze-plant] Colab VLM HTTP {resp.status_code}: {resp.text[:200]}")
            except Exception as exc:
                print(f"[analyze-plant] Colab VLM unreachable ({type(exc).__name__}: {exc}), checking Adaption fallback")

        # 2. Fallback / hosted Adaption path: Adaption Responses API + Adaptive Data file_search
        if raw_model_output is None and cfg["adaption_key"]:
            model_name = f"stack:{cfg['stack_slug']}" if cfg["stack_slug"] else cfg["vision_model"]
            body: dict[str, Any] = {
                "model": model_name,
                "instructions": PLANT_SYSTEM_PROMPT,
                "input": [
                    {
                        "type": "message",
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": user_prompt},
                            {"type": "input_image", "image_url": payload.imageBase64},
                        ],
                    }
                ],
            }
            if cfg["knowledge_dataset_id"] and not cfg["stack_slug"]:
                body["tools"] = [{"type": "file_search", "dataset_ids": [cfg["knowledge_dataset_id"]]}]

            resp = await http.post(
                "https://api.prod.adaptionlabs.ai/api/v1/responses",
                headers={
                    "Authorization": f"Bearer {cfg['adaption_key']}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            if resp.status_code == 400 and "tools" in body:
                body.pop("tools", None)
                resp = await http.post(
                    "https://api.prod.adaptionlabs.ai/api/v1/responses",
                    headers={
                        "Authorization": f"Bearer {cfg['adaption_key']}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                )
            if not resp.is_success:
                raise HTTPException(
                    status_code=resp.status_code,
                    detail=f"Adaption API error ({resp.status_code}): {resp.text[:300]}",
                )
            raw_model_output = extract_adaption_text(resp.json())
            model_source = (
                f"Adaption Stack ({cfg['stack_slug']})"
                if cfg["stack_slug"]
                else f"Adaption Responses ({cfg['vision_model']})"
            )

    if raw_model_output is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "No model backend is configured. Set COLAB_MODEL_URL (from your AutoScientist Colab notebook) "
                "or ADAPTION_API_KEY in .env."
            ),
        )

    try:
        parsed = extract_json_object(raw_model_output)
        diagnosis = normalize_diagnosis(parsed, model_source)
    except Exception as exc:
        print(f"[analyze-plant] Failed to parse model JSON: {exc}\nRaw: {raw_model_output[:500]}")
        diagnosis = normalize_diagnosis(
            {
                "problemName": "Unable to Analyze",
                "confidence": 0,
                "cause": "Model response could not be parsed cleanly. Please retry with a clear close-up leaf photo.",
                "organicTreatment": "Retake photo in natural daylight focused on the affected leaf.",
                "chemicalTreatment": "Unable to recommend treatment without clear diagnosis.",
                "preventionTips": [
                    "Use natural daylight",
                    "Hold the camera steady",
                    "Focus on leaf lesions or discoloration",
                ],
                "severity": "low",
            },
            model_source,
        )

    if diagnosis.get("problemName") != "Unable to Analyze":
        _diagnosis_cache[cache_key] = diagnosis
        while len(_diagnosis_cache) > MAX_CACHE_ENTRIES:
            _diagnosis_cache.popitem(last=False)

    return JSONResponse({"diagnosis": diagnosis})


@app.post("/api/agri-chat")
async def agri_chat(payload: AgriChatRequest, request: Request) -> StreamingResponse:
    cfg = get_config()
    lang = (payload.language or "English").strip()[:40] or "English"
    clean_msgs = [
        {"role": m.role, "content": m.content[:4000]}
        for m in payload.messages[-20:]
        if m.role in {"user", "assistant"} and m.content.strip()
    ]
    if not clean_msgs:
        raise HTTPException(status_code=400, detail="Messages array must not be empty.")

    instructions = (
        "You are AgriGrow Plant Doctor Assistant, a helpful agricultural expert helping farmers. "
        "Answer agriculture-related questions (crops, plant diseases, nutrient deficiencies, soil, pests, "
        "fertilizers, irrigation, organic farming). Use simple, jargon-free wording, short paragraphs, and "
        "bullet points. Give safe organic remedies first, then chemical options with safety precautions. "
        f"Always reply in {lang}."
    )

    async def event_stream():
        # Primary chat path: Adaption Responses API (streaming SSE + optional file_search on Adaptive Data)
        if cfg["adaption_key"]:
            model_name = f"stack:{cfg['stack_slug']}" if cfg["stack_slug"] else cfg["chat_model"]
            body: dict[str, Any] = {
                "model": model_name,
                "instructions": instructions,
                "input": clean_msgs,
                "stream": True,
                "store": False,
            }
            if cfg["knowledge_dataset_id"] and not cfg["stack_slug"]:
                body["tools"] = [{"type": "file_search", "dataset_ids": [cfg["knowledge_dataset_id"]]}]

            async with httpx.AsyncClient(timeout=90.0) as http:
                attempts = [body]
                if "tools" in body:
                    fallback_body = dict(body)
                    fallback_body.pop("tools", None)
                    attempts.append(fallback_body)

                for idx, req_body in enumerate(attempts):
                    async with http.stream(
                        "POST",
                        "https://api.prod.adaptionlabs.ai/api/v1/responses",
                        headers={
                            "Authorization": f"Bearer {cfg['adaption_key']}",
                            "Content-Type": "application/json",
                        },
                        json=req_body,
                    ) as upstream:
                        if upstream.status_code == 400 and idx == 0 and len(attempts) > 1:
                            await upstream.aread()
                            continue
                        if not upstream.is_success:
                            err_txt = (await upstream.aread()).decode("utf-8", errors="ignore")
                            yield f"data: {json.dumps({'type': 'error', 'error': err_txt[:200]})}\n\n"
                            return
                        async for line in upstream.aiter_lines():
                            if await request.is_disconnected():
                                return
                            if line:
                                yield f"{line}\n"
                            else:
                                yield "\n"
                        return

        # Fallback chat path: Colab AutoScientist model
        if cfg["colab_url"]:
            async with httpx.AsyncClient(timeout=90.0) as http:
                resp = await http.post(
                    f"{cfg['colab_url']}/v1/chat/completions",
                    json={
                        "model": "autoscientist-plant-doctor",
                        "messages": [{"role": "system", "content": instructions}, *clean_msgs],
                        "temperature": 0.3,
                        "max_tokens": 700,
                    },
                )
                if resp.is_success:
                    text = resp.json()["choices"][0]["message"]["content"]
                    yield f"data: {json.dumps({'type': 'response.output_text.delta', 'delta': text})}\n\n"
                    yield "data: [DONE]\n\n"
                    return

        yield f"data: {json.dumps({'type': 'error', 'error': 'Configure ADAPTION_API_KEY or COLAB_MODEL_URL in .env'})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/api/contact")
async def submit_contact(payload: ContactRequest) -> dict[str, str]:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "name": payload.name.strip()[:120],
        "email": payload.email.strip()[:200],
        "message": payload.message.strip()[:2000],
    }
    with CONTACT_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return {"status": "received"}


DIST_DIR = ROOT_DIR / "dist"
if DIST_DIR.is_dir():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found")
        target = (DIST_DIR / full_path).resolve()
        if full_path and target.is_file() and str(target).startswith(str(DIST_DIR.resolve())):
            return FileResponse(target)
        return FileResponse(DIST_DIR / "index.html")
