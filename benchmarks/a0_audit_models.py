"""A0 Read-only audit: query live Gemini ListModels, gemini-2.5-flash modelVersion, Groq /models, Ollama /api/tags.
NEVER prints or logs API keys or prompt content.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import httpx
from app.config import settings
from app.ai.key_pool import get_provider_keys, MODEL_CATALOG


def audit_gemini() -> dict:
    keys = get_provider_keys("gemini")
    out: dict = {"key_count": len(keys), "per_key_models": [], "gemini_25_flash_probe": None, "gemini_25_pro_probe": None}
    for idx, key in enumerate(keys, start=1):
        try:
            r = httpx.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": key, "pageSize": 200},
                timeout=20.0,
            )
            if r.status_code != 200:
                out["per_key_models"].append({"key_index": f"{idx}/{len(keys)}", "status": r.status_code, "error": r.text[:250]})
                continue
            models = r.json().get("models", [])
            gen_models = []
            for m in models:
                methods = m.get("supportedGenerationMethods", [])
                if "generateContent" in methods:
                    gen_models.append({
                        "name": m.get("name", "").replace("models/", ""),
                        "displayName": m.get("displayName"),
                        "inputTokenLimit": m.get("inputTokenLimit"),
                        "outputTokenLimit": m.get("outputTokenLimit"),
                        "supportedGenerationMethods": methods,
                        "thinking": m.get("thinking"),
                    })
            out["per_key_models"].append({"key_index": f"{idx}/{len(keys)}", "status": 200, "count": len(gen_models), "models": gen_models})
        except Exception as exc:
            out["per_key_models"].append({"key_index": f"{idx}/{len(keys)}", "error": f"{type(exc).__name__}: {str(exc)[:200]}"})

    if keys:
        for probe_model, field in [("gemini-2.5-flash", "gemini_25_flash_probe"), ("gemini-2.5-pro", "gemini_25_pro_probe")]:
            for idx, key in enumerate(keys, start=1):
                try:
                    r = httpx.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{probe_model}:generateContent",
                        params={"key": key},
                        json={"contents": [{"parts": [{"text": "Reply with OK"}]}], "generationConfig": {"maxOutputTokens": 16}},
                        timeout=25.0,
                    )
                    if r.status_code == 200:
                        data = r.json()
                        cand = (data.get("candidates") or [{}])[0]
                        out[field] = {
                            "key_index": f"{idx}/{len(keys)}",
                            "status": 200,
                            "requested_model": probe_model,
                            "modelVersion": data.get("modelVersion"),
                            "finishReason": cand.get("finishReason"),
                            "usageMetadata": data.get("usageMetadata"),
                        }
                        break
                    else:
                        err_body = r.text[:300]
                        out[field] = {
                            "key_index": f"{idx}/{len(keys)}",
                            "status": r.status_code,
                            "requested_model": probe_model,
                            "error": err_body,
                        }
                        if r.status_code != 429:
                            break
                except Exception as exc:
                    out[field] = {"key_index": f"{idx}/{len(keys)}", "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
                    break
    return out


def audit_groq() -> dict:
    keys = get_provider_keys("groq")
    out: dict = {"key_count": len(keys), "models": [], "status": None}
    if not keys:
        return out
    for idx, key in enumerate(keys, start=1):
        try:
            r = httpx.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {key}"},
                timeout=20.0,
            )
            out["status"] = r.status_code
            out["key_index"] = f"{idx}/{len(keys)}"
            if r.status_code == 200:
                out["models"] = [
                    {
                        "id": m.get("id"),
                        "owned_by": m.get("owned_by"),
                        "context_window": m.get("context_window"),
                        "max_completion_tokens": m.get("max_completion_tokens"),
                        "active": m.get("active", True),
                    }
                    for m in r.json().get("data", [])
                ]
                break
            else:
                out["error"] = r.text[:250]
        except Exception as exc:
            out["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    return out


def audit_ollama() -> dict:
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    out: dict = {"base_url": base, "models": [], "status": None}
    try:
        r = httpx.get(f"{base}/api/tags", timeout=10.0)
        out["status"] = r.status_code
        if r.status_code == 200:
            out["models"] = [
                {
                    "name": m.get("name"),
                    "size_mb": round((m.get("size") or 0) / (1024 * 1024), 1),
                    "parameter_size": (m.get("details") or {}).get("parameter_size"),
                    "family": (m.get("details") or {}).get("family"),
                }
                for m in r.json().get("models", [])
            ]
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    return out


def main() -> None:
    gemini = audit_gemini()
    groq = audit_groq()
    ollama = audit_ollama()

    # Check which static menu models are unavailable
    avail_gemini = set()
    for entry in gemini.get("per_key_models", []):
        for m in entry.get("models", []):
            avail_gemini.add(m["name"])
    avail_groq = {m["id"] for m in groq.get("models", []) if m.get("active", True)}
    avail_ollama = {m["name"] for m in ollama.get("models", [])}

    menu_check = []
    for item in MODEL_CATALOG:
        prov = item["provider"]
        mid = item["model"]
        if prov == "gemini":
            ok = mid in avail_gemini
        elif prov == "groq":
            ok = mid in avail_groq
        elif prov == "ollama":
            ok = mid in avail_ollama or any(a.startswith(mid) for a in avail_ollama)
        else:
            ok = None
        menu_check.append({"provider": prov, "model": mid, "available_live": ok})

    result = {
        "gemini": gemini,
        "groq": groq,
        "ollama": ollama,
        "static_menu_availability": menu_check,
    }
    out_path = ROOT / "benchmarks" / "a0_models_audit.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved:", out_path)
    print("Gemini keys:", gemini["key_count"])
    print("Gemini 2.5 flash probe:", json.dumps(gemini["gemini_25_flash_probe"], ensure_ascii=False))
    print("Gemini 2.5 pro probe:", json.dumps(gemini["gemini_25_pro_probe"], ensure_ascii=False))
    print("Available Gemini count (union):", len(avail_gemini))
    print("Available Gemini sample:", sorted(avail_gemini)[:25])
    print("Groq models count:", len(avail_groq))
    print("Ollama models:", sorted(avail_ollama))
    print("Static menu check:", json.dumps(menu_check, ensure_ascii=False))


if __name__ == "__main__":
    main()
