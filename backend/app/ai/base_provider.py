from abc import ABC, abstractmethod
from typing import AsyncIterator, List, Dict, Any


class BaseLLMProvider(ABC):
    """Interface trừu tượng định nghĩa các hành động giao tiếp với LLM."""

    @abstractmethod
    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        """Sinh văn bản từ prompt."""
        pass

    async def stream(self, prompt: str, system_prompt: str = None, **kwargs) -> AsyncIterator[str]:
        """Sinh văn bản dạng stream, trả về từng đoạn chữ ngay khi model sinh ra.
        Mặc định (provider chưa hỗ trợ stream): trả cả câu trả lời một lần."""
        yield await self.generate(prompt, system_prompt, **kwargs)

    @abstractmethod
    async def embed(self, text: str) -> List[float]:
        """Tạo vector embedding cho đoạn văn bản."""
        pass

    @abstractmethod
    async def generate_structured(self, prompt: str, schema: Dict[str, Any], system_prompt: str = None, **kwargs) -> Dict[str, Any]:
        """Sinh dữ liệu có cấu trúc (JSON) đảm bảo khớp với schema yêu cầu."""
        pass