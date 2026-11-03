import json
import re
from typing import List, Dict, Any
import ollama
from app.config import settings
from app.ai.base_provider import BaseLLMProvider

class OllamaProvider(BaseLLMProvider):
    """Implement BaseLLMProvider cho Ollama (chạy LLM local)."""
    
    def __init__(self):
        self.client = ollama.AsyncClient(host=settings.OLLAMA_BASE_URL)
        self.llm_model = settings.OLLAMA_LLM_MODEL
        self.embedding_model = settings.OLLAMA_EMBEDDING_MODEL

    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        
        response = await self.client.chat(
            model=self.llm_model,
            messages=messages,
            options=kwargs
        )
        return response['message']['content']

    async def embed(self, text: str) -> List[float]:
        response = await self.client.embeddings(
            model=self.embedding_model,
            prompt=text
        )
        return response['embedding']

    async def generate_structured(self, prompt: str, schema: Dict[str, Any], system_prompt: str = None, **kwargs) -> Dict[str, Any]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        # Hướng dẫn chi tiết định dạng JSON mong muốn trong prompt
        schema_instruction = (
            f"\n\nYÊU CẦU QUAN TRỌNG: Bạn chỉ được phép trả về duy nhất 1 chuỗi JSON hợp lệ. "
            f"Không kèm theo lời dẫn, không giải thích. Định dạng JSON phải tuân thủ schema sau:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        messages.append({"role": "user", "content": prompt + schema_instruction})
        
        response = await self.client.chat(
            model=self.llm_model,
            messages=messages,
            format="json",
            options=kwargs
        )
        content = response['message']['content']
        
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # Fallback nếu JSON bị lẫn markdown ticks
            match = re.search(r"(\{.*\})", content, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(1))
                except json.JSONDecodeError:
                    pass
            raise ValueError(f"Ollama trả về JSON không hợp lệ: {content}")
