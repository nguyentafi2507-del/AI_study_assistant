"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

/**
 * Chuẩn hóa các dấu phân cách LaTeX phổ biến từ LLM về dạng remark-math hiểu chắc chắn:
 *   \[ ... \]  -->  $$ ... $$
 *   \( ... \)  -->  $ ... $
 * Giữ nguyên nội dung bên trong code block ```...``` để không làm hỏng code.
 */
function normalizeMath(raw: string): string {
  if (!raw) return "";
  const segments = raw.split(/(```[\s\S]*?```)/g);
  return segments
    .map((seg, i) => {
      if (i % 2 === 1) return seg; // bên trong fenced code block
      return seg
        .replace(/\\\[([\s\S]*?)\\\]/g, (_, expr: string) => `\n$$\n${expr.trim()}\n$$\n`)
        .replace(/\\\(([\s\S]*?)\\\)/g, (_, expr: string) => `$${expr.trim()}$`);
    })
    .join("");
}

interface MarkdownProps {
  content: string;
  className?: string;
}

/** Bộ render Markdown dùng chung hỗ trợ GFM (bảng, checklist) và công thức toán LaTeX chuẩn KaTeX. */
export function Markdown({ content, className = "" }: MarkdownProps) {
  const normalized = normalizeMath(content);
  return (
    <div className={`prose-chat ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { strict: false, throwOnError: false }]]}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
}
