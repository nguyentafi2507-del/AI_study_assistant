"""A5.6 Live Smoke Test cho các model Gemini khả dụng:
(i) plain text, (ii) streaming, (iii) structured JSON, (iv) 2-step tool calling (thought_signature).
Chạy tuần tự, tự lùi khi gặp 429, tuyệt đối không log API key.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from app.ai.factory import build_chat_model
from app.ai.key_pool import get_provider_keys, is_rate_limit_error
from app.ai.model_capabilities import extract_langchain_call_meta, is_model_unavailable_error


@tool
def search_documents_smoke(query: str) -> str:
    """Tra cứu tài liệu thử nghiệm."""
    return "Kết quả tài liệu: Công thức Q-Learning là Q(s,a) <- (1-alpha)*Q(s,a) + alpha*(r + gamma*max Q(s',a'))."


async def run_one_model(model_name: str, api_key: str) -> dict:
    res: dict = {"model": model_name, "checks": {}}
    llm = build_chat_model("gemini", temperature=0.0, model_name=model_name, api_key=api_key, max_output_tokens=256)

    # (i) plain text
    try:
        r1 = await llm.ainvoke([HumanMessage(content="Trả lời đúng 1 từ: OK")])
        meta = extract_langchain_call_meta(r1, provider="gemini", requested_model=model_name)
        res["checks"]["plain_text"] = {
            "pass": bool(str(r1.content).strip()),
            "actual_model": meta.actual_model,
            "finish_reason": meta.finish_reason,
            "input_tokens": meta.input_tokens,
            "output_tokens": meta.output_tokens,
        }
    except Exception as exc:
        res["checks"]["plain_text"] = {"pass": False, "error": f"{type(exc).__name__}: {str(exc)[:180]}", "unavailable": is_model_unavailable_error(exc)}
        return res

    await asyncio.sleep(1.0)

    # (ii) streaming
    try:
        chunks = 0
        text = ""
        async for ch in llm.astream([HumanMessage(content="Đếm 1, 2, 3.")]):
            chunks += 1
            if isinstance(ch.content, list):
                text += "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in ch.content)
            elif ch.content:
                text += str(ch.content)
        res["checks"]["streaming"] = {"pass": chunks > 0 and bool(text.strip()), "chunks": chunks}
    except Exception as exc:
        res["checks"]["streaming"] = {"pass": False, "error": f"{type(exc).__name__}: {str(exc)[:180]}"}

    await asyncio.sleep(1.0)

    # (iii) structured JSON
    try:
        r3 = await llm.ainvoke([HumanMessage(content='Trả về duy nhất JSON hợp lệ: {"topic": "RL", "score": 10}')])
        txt = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in r3.content) if isinstance(r3.content, list) else str(r3.content)
        cleaned = txt.strip().strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        parsed = json.loads(cleaned)
        res["checks"]["structured_json"] = {"pass": isinstance(parsed, dict) and "topic" in parsed, "keys": list(parsed.keys()) if isinstance(parsed, dict) else []}
    except Exception as exc:
        res["checks"]["structured_json"] = {"pass": False, "error": f"{type(exc).__name__}: {str(exc)[:180]}"}

    await asyncio.sleep(1.0)

    # (iv) 2-step tool calling (giữ nguyên AIMessage + thought_signature)
    try:
        llm_tools = llm.bind_tools([search_documents_smoke])
        msgs = [HumanMessage(content="Hãy dùng công cụ search_documents_smoke để tìm công thức Q-Learning rồi trả lời ngắn gọn.")]
        step1 = await llm_tools.ainvoke(msgs)
        tcalls = getattr(step1, "tool_calls", None) or []
        if not tcalls:
            res["checks"]["tool_2step"] = {"pass": False, "error": "Model did not emit tool_calls"}
        else:
            tc = tcalls[0]
            tool_out = search_documents_smoke.invoke(tc["args"])
            msgs.append(step1)  # giữ nguyên AIMessage kèm thought_signature!
            msgs.append(ToolMessage(content=str(tool_out), tool_call_id=tc["id"]))
            step2 = await llm_tools.ainvoke(msgs)
            txt2 = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in step2.content) if isinstance(step2.content, list) else str(step2.content)
            res["checks"]["tool_2step"] = {"pass": bool(txt2.strip()), "tool_called": tc["name"], "answer_len": len(txt2.strip())}
    except Exception as exc:
        res["checks"]["tool_2step"] = {"pass": False, "error": f"{type(exc).__name__}: {str(exc)[:220]}"}

    return res


async def main() -> None:
    keys = get_provider_keys("gemini")
    if not keys:
        print("NO GEMINI KEYS")
        return
    # Chọn các model đại diện từ A0 ListModels thật (bao gồm cả 2.5-flash & 2.5-pro để kiểm chứng)
    models = [
        "gemini-3.8-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    ]
    results = []
    for idx, m in enumerate(models):
        key = keys[idx % len(keys)]
        t0 = time.perf_counter()
        r = await run_one_model(m, key)
        r["elapsed_s"] = round(time.perf_counter() - t0, 2)
        results.append(r)
        print(m, "->", {k: v.get("pass") for k, v in r["checks"].items()}, f"({r['elapsed_s']}s)")
        await asyncio.sleep(1.5)

    out = ROOT / "benchmarks" / "a5_gemini_smoke_test.json"
    out.write_text(json.dumps({"results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved:", out)


if __name__ == "__main__":
    asyncio.run(main())
