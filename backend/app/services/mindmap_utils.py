# app/services/mindmap_utils.py
# Chuyển dàn ý do LLM sinh ra thành mã Mermaid mindmap hợp lệ.
# Cho LLM viết dàn ý thụt lề đơn giản rồi để code dựng cú pháp Mermaid (ổn định hơn nhờ LLM viết thẳng Mermaid).

import re

MAX_DEPTH = 4  # 0 = gốc, tối đa 4 cấp con
MAX_NODES = 60
MAX_LABEL = 60

_BAD_CHARS = re.compile(r"[\(\)\[\]\{\}\"`;<>]")
_BULLET = re.compile(r"^(?:[-*•–]+|\d+[.)])\s+")
_ROOT_WRAPPED = re.compile(r"^root\s*\(\((.*)\)\)\s*$", re.IGNORECASE)


def _clean_label(text: str) -> str:
    text = text.strip()
    m = _ROOT_WRAPPED.match(text)
    if m:
        text = m.group(1)
    text = _BULLET.sub("", text)
    text = text.replace("**", "").replace("__", "").replace("::", " ")
    text = _BAD_CHARS.sub("", text)
    text = " ".join(text.split())
    return text[:MAX_LABEL].strip()


def to_mermaid_mindmap(raw: str) -> str:
    """Nhận văn bản LLM (dàn ý thụt lề, có thể kèm ```mermaid, dòng 'mindmap', 'root((...))').
    Trả về mã Mermaid mindmap đã làm sạch. Ném ValueError nếu không có nội dung dùng được."""
    lines = [ln.expandtabs(2).rstrip() for ln in (raw or "").splitlines()]
    lines = [ln for ln in lines if ln.strip() and not ln.strip().startswith("```")]
    if lines and lines[0].strip().lower() == "mindmap":
        lines = lines[1:]

    nodes = []  # (indent, label)
    for ln in lines:
        label = _clean_label(ln)
        if label:
            nodes.append((len(ln) - len(ln.lstrip(" ")), label))
    if not nodes:
        raise ValueError("Sơ đồ rỗng")

    root_indent, root_label = nodes[0]
    out = ["mindmap", f"  root(({root_label}))"]

    stack = [root_indent]  # thụt lề của các nút tổ tiên đang mở
    count = 1
    for indent, label in nodes[1:]:
        if count >= MAX_NODES:
            break
        indent = max(indent, root_indent + 1)  # mọi nút sau gốc đều là con của gốc
        while len(stack) > 1 and indent <= stack[-1]:
            stack.pop()
        depth = len(stack)
        if depth > MAX_DEPTH:
            continue  # quá sâu: bỏ qua (cả nhánh con của nó cũng bị bỏ)
        stack.append(indent)
        out.append("  " * (depth + 1) + label)
        count += 1

    if len(out) < 3:
        raise ValueError("Sơ đồ không có nhánh nào")
    return "\n".join(out)