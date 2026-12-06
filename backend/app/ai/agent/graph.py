"""LangGraph Study Agent — bộ não điều phối đa bước (ReAct / Tool-Calling Graph).

Kiến trúc đồ thị LangGraph:
    START ──► agent (LLM + bound tools)
                │
                ├── có tool_calls ──► tools (ToolNode) ──► quay lại agent
                └── không có tool_calls ──► END

Hỗ trợ cả chạy trực tiếp (`run_study_agent`) và streaming SSE chi tiết từng bước
(`stream_study_agent` qua `astream_events(..., version="v2")`).
"""

from __future__ import annotations

import logging
from typing import Annotated, Any, AsyncIterator, Dict, List, Optional, Sequence, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from app.ai.agent.tools import AgentContext, TOOL_LABELS, build_study_tools
from app.ai.factory import build_chat_model
from app.ai.stream_utils import ThinkStripper

logger = logging.getLogger("app.ai.agent.graph")

MAX_HISTORY_MESSAGES = 10
MAX_RECURSION_LIMIT = 14  # Tối đa ~6 vòng gọi tool liên tiếp, tránh lặp vô hạn

AGENT_SYSTEM_PROMPT = """Bạn là **AI Study Agent** — gia sư và trợ lý học tập thông minh, trả lời hoàn toàn bằng tiếng Việt rõ ràng, dễ hiểu, có cấu trúc Markdown đẹp mắt.

Bạn có trong tay bộ công cụ để chủ động hành động thay cho người học:
1. `list_documents`: Xem danh sách tài liệu đã tải lên trong cuộc trò chuyện.
2. `search_documents`: Tra cứu nội dung chính xác trong tài liệu (RAG).
3. `create_quiz`: Tạo và lưu một bài trắc nghiệm mới từ tài liệu.
4. `create_flashcards`: Tạo và lưu bộ thẻ ghi nhớ (kèm mẹo mnemonic) từ tài liệu.
5. `summarize_documents`: Tóm tắt tài liệu (brief, detailed, bullet_points, executive, mindmap).
6. `create_learning_path`: Xây dựng lộ trình học (Roadmap) 4-8 chặng theo mục tiêu.
7. `get_learning_progress`: Kiểm tra streak, điểm quiz trung bình, số thẻ đến hạn ôn và tiến độ roadmap.
8. `export_study_file`: Xuất và tạo nút tải file PDF, Word (.docx), Excel (.xlsx), CSV (.csv) hoặc Anki (.apkg) cho Quiz, Flashcards, Lộ trình học hoặc Bản tóm tắt.

Nguyên tắc làm việc của Agent:
- **Hỏi đáp về nội dung tài liệu**: LUÔN gọi `search_documents` trước khi trả lời. Nếu tài liệu không đề cập, hãy nói rõ là tài liệu không có thông tin đó, tuyệt đối không bịa.
- **Yêu cầu nhiều hành động cùng lúc** (ví dụ: *"tóm tắt tài liệu rồi tạo 5 câu quiz"* hoặc *"xem tiến độ rồi gợi ý ôn tập"*): Chủ động gọi lần lượt các công cụ cần thiết rồi tổng hợp câu trả lời gọn gàng cho người học.
- **Khi đã tạo Quiz / Flashcard / Lộ trình thành công**: Tóm tắt ngắn gọn những gì vừa tạo (tên, số câu/thẻ/chặng) và nhắc người học bấm vào thẻ hành động ngay bên dưới để mở.
- **Chào hỏi / câu hỏi chung không cần tài liệu**: Trả lời tự nhiên, thân thiện và ngắn gọn mà không cần gọi tool thừa.
- Trình bày súc tích, tập trung giúp người học hiểu sâu và ghi nhớ lâu."""


class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


def _extract_text(content: Any) -> str:
    """Trích xuất chuỗi văn bản thuần từ nội dung message/chunk (hỗ trợ cả str và list blocks của Gemini)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "".join(parts)
    return ""


def _build_initial_messages(
    user_message: str,
    history: Optional[List[Dict[str, str]]] = None,
    focus_note: str = "",
) -> List[BaseMessage]:
    msgs: List[BaseMessage] = []
    if history:
        for item in history[-MAX_HISTORY_MESSAGES:]:
            role = (item.get("role") or "").lower()
            text = (item.get("content") or "").strip()
            if not text:
                continue
            if role == "user":
                msgs.append(HumanMessage(content=text))
            elif role == "assistant":
                msgs.append(AIMessage(content=text))

    final_user_text = f"{focus_note}\n{user_message}".strip() if focus_note else user_message
    msgs.append(HumanMessage(content=final_user_text))
    return msgs


def build_study_agent_graph(ctx: AgentContext, provider_name: Optional[str] = None):
    """Dựng và compile LangGraph StateGraph cho phiên học hiện tại."""
    tools = build_study_tools(ctx)
    llm = build_chat_model(provider_name)
    llm_with_tools = llm.bind_tools(tools)

    system_msg = SystemMessage(content=AGENT_SYSTEM_PROMPT)

    async def agent_node(state: AgentState) -> Dict[str, List[BaseMessage]]:
        response = await llm_with_tools.ainvoke([system_msg, *state["messages"]])
        return {"messages": [response]}

    tool_node = ToolNode(tools)

    workflow = StateGraph(AgentState)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tool_node)

    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", tools_condition)
    workflow.add_edge("tools", "agent")

    return workflow.compile()


async def run_study_agent(
    ctx: AgentContext,
    user_message: str,
    history: Optional[List[Dict[str, str]]] = None,
    focus_note: str = "",
    provider_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Chạy Study Agent một lần và trả về kết quả hoàn chỉnh (non-streaming)."""
    graph = build_study_agent_graph(ctx, provider_name=provider_name)
    initial_messages = _build_initial_messages(user_message, history=history, focus_note=focus_note)

    result = await graph.ainvoke(
        {"messages": initial_messages},
        config={"recursion_limit": MAX_RECURSION_LIMIT},
    )

    final_text = ""
    tool_steps: List[Dict[str, str]] = []
    for msg in result.get("messages", []):
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                name = tc.get("name", "")
                tool_steps.append(
                    {"tool": name, "label": TOOL_LABELS.get(name, name), "status": "done"}
                )
    if result.get("messages"):
        stripper = ThinkStripper()
        raw_text = _extract_text(result["messages"][-1].content)
        final_text = stripper.feed(raw_text) + stripper.flush()

    return {
        "response": final_text.strip(),
        "raw_sources": ctx.collected_sources,
        "artifacts": ctx.created_artifacts,
        "tool_steps": tool_steps,
    }


async def stream_study_agent(
    ctx: AgentContext,
    user_message: str,
    history: Optional[List[Dict[str, str]]] = None,
    focus_note: str = "",
    provider_name: Optional[str] = None,
) -> AsyncIterator[Dict[str, Any]]:
    """Chạy Study Agent dạng stream sự kiện (dùng cho SSE).

    Các sự kiện yield ra:
      - {"type": "tool_start", "tool": str, "label": str}
      - {"type": "tool_end",   "tool": str, "label": str}
      - {"type": "sources_raw", "items": list[dict]}  (để router chuẩn hóa thành SourceOut)
      - {"type": "artifacts",  "artifacts": list[dict]}
      - {"type": "token",      "text": str}
    """
    graph = build_study_agent_graph(ctx, provider_name=provider_name)
    initial_messages = _build_initial_messages(user_message, history=history, focus_note=focus_note)

    stripper = ThinkStripper()
    emitted_sources_count = 0
    emitted_artifacts_count = 0

    async for event in graph.astream_events(
        {"messages": initial_messages},
        config={"recursion_limit": MAX_RECURSION_LIMIT},
        version="v2",
    ):
        kind = event.get("event")
        metadata = event.get("metadata") or {}

        if kind == "on_tool_start":
            tool_name = event.get("name") or ""
            yield {
                "type": "tool_start",
                "tool": tool_name,
                "label": TOOL_LABELS.get(tool_name, tool_name),
            }

        elif kind == "on_tool_end":
            tool_name = event.get("name") or ""
            yield {
                "type": "tool_end",
                "tool": tool_name,
                "label": TOOL_LABELS.get(tool_name, tool_name),
            }

            if len(ctx.collected_sources) > emitted_sources_count:
                emitted_sources_count = len(ctx.collected_sources)
                yield {"type": "sources_raw", "items": list(ctx.collected_sources)}

            if len(ctx.created_artifacts) > emitted_artifacts_count:
                emitted_artifacts_count = len(ctx.created_artifacts)
                yield {"type": "artifacts", "artifacts": list(ctx.created_artifacts)}

        elif kind == "on_chat_model_stream" and metadata.get("langgraph_node") == "agent":
            chunk = (event.get("data") or {}).get("chunk")
            if chunk is None:
                continue
            # Bỏ qua chunk đang gọi tool (không có nội dung trả lời cho user)
            if getattr(chunk, "tool_call_chunks", None):
                continue
            raw_piece = _extract_text(getattr(chunk, "content", ""))
            if not raw_piece:
                continue
            clean_piece = stripper.feed(raw_piece)
            if clean_piece:
                yield {"type": "token", "text": clean_piece}

    tail = stripper.flush()
    if tail:
        yield {"type": "token", "text": tail}
