import json
import re
import logging
from typing import AsyncIterator, List, Dict, Any

import ollama

from app.config import settings
from app.ai.base_provider import BaseLLMProvider
from app.ai.stream_utils import ThinkStripper

logger = logging.getLogger(__name__)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _clean(text: str) -> str:
    """Bỏ khối <think>...</think> của các model có chế độ suy luận (qwen3, deepseek-r1...)."""
    text = _THINK_RE.sub("", text or "")
    # Model bị cắt giữa chừng: có <think> mở mà không có thẻ đóng
    idx = text.lower().find("<think>")
    if idx != -1:
        text = text[:idx]
    return text.strip()


def _extract_json(content: str) -> Dict[str, Any]:
    """Parse JSON, chịu được markdown fence hoặc chữ thừa quanh JSON."""
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\})", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
    raise ValueError(f"Ollama trả về JSON không hợp lệ: {content[:500]}")


class OllamaProvider(BaseLLMProvider):
    """Implement BaseLLMProvider cho Ollama (chạy LLM local)."""

    def __init__(self, model_name: str | None = None):
        self.client = ollama.AsyncClient(host=settings.OLLAMA_BASE_URL)
        self.llm_model = model_name or settings.OLLAMA_LLM_MODEL
        self.embedding_model = settings.OLLAMA_EMBEDDING_MODEL
        self.last_usage: Dict[str, Any] = {"prompt_eval_count": None, "eval_count": None}

    def _record_usage(self, response: Any) -> None:
        try:
            pec = response.get("prompt_eval_count") if isinstance(response, dict) else getattr(response, "prompt_eval_count", None)
            ec = response.get("eval_count") if isinstance(response, dict) else getattr(response, "eval_count", None)
            done_reason = response.get("done_reason") if isinstance(response, dict) else getattr(response, "done_reason", None)
            actual_model = response.get("model") if isinstance(response, dict) else getattr(response, "model", None)
            if pec is not None or ec is not None:
                self.last_usage = {
                    "prompt_eval_count": int(pec) if pec is not None else None,
                    "eval_count": int(ec) if ec is not None else None,
                }
            from app.ai.model_capabilities import LLMCallMeta, is_truncated_finish_reason, log_llm_call_meta

            meta = LLMCallMeta(
                provider="ollama",
                requested_model=self.llm_model,
                actual_model=str(actual_model) if actual_model else self.llm_model,
                finish_reason=str(done_reason) if done_reason else None,
                input_tokens=int(pec) if pec is not None else None,
                output_tokens=int(ec) if ec is not None else None,
                truncated=is_truncated_finish_reason(done_reason),
            )
            self.last_meta = log_llm_call_meta(meta)
        except Exception:
            pass

    async def _chat(self, **kwargs):
        """Gọi chat với think=False; nếu thư viện ollama cũ không hỗ trợ thì gọi lại không có."""
        try:
            return await self.client.chat(think=False, **kwargs)
        except TypeError:
            return await self.client.chat(**kwargs)

    def _build_options(self, kwargs: Dict[str, Any]) -> Dict[str, Any] | None:
        opts = dict(kwargs) if kwargs else {}
        if settings.OLLAMA_NUM_CTX and int(settings.OLLAMA_NUM_CTX) > 0 and "num_ctx" not in opts:
            opts["num_ctx"] = int(settings.OLLAMA_NUM_CTX)
        return opts or None

    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        self.last_usage = {"prompt_eval_count": None, "eval_count": None}
        response = await self._chat(
            model=self.llm_model,
            messages=messages,
            options=self._build_options(kwargs),
        )
        self._record_usage(response)
        return _clean(response["message"]["content"])

    async def stream(self, prompt: str, system_prompt: str = None, **kwargs) -> AsyncIterator[str]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        self.last_usage = {"prompt_eval_count": None, "eval_count": None}
        response = await self._chat(
            model=self.llm_model,
            messages=messages,
            options=self._build_options(kwargs),
            stream=True,
        )

        stripper = ThinkStripper()  # phòng khi model vẫn in khối <think>
        async for part in response:
            self._record_usage(part)
            piece = stripper.feed(part["message"]["content"] or "")
            if piece:
                yield piece
        tail = stripper.flush()
        if tail:
            yield tail

    async def embed(self, text: str) -> List[float]:
        response = await self.client.embeddings(
            model=self.embedding_model,
            prompt=text,
        )
        return response["embedding"]

    async def generate_structured(
        self, prompt: str, schema: Dict[str, Any], system_prompt: str = None, **kwargs
    ) -> Dict[str, Any]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        schema_instruction = (
            "\n\nYÊU CẦU QUAN TRỌNG: Bạn chỉ được phép trả về duy nhất 1 chuỗi JSON hợp lệ. "
            "Không kèm theo lời dẫn, không giải thích. Định dạng JSON phải tuân thủ schema sau:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        messages.append({"role": "user", "content": prompt + schema_instruction})

        self.last_usage = {"prompt_eval_count": None, "eval_count": None}
        response = await self._chat(
            model=self.llm_model,
            messages=messages,
            format="json",
            options=self._build_options(kwargs),
        )
        self._record_usage(response)
        return _extract_json(_clean(response["message"]["content"]))