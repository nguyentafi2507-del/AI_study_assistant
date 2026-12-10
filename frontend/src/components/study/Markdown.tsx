"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import { MindmapCanvas } from "@/components/study/MindmapCanvas";

const BARE_LATEX_ENV_RE =
  /\\begin\{(equation|align|gather|multline|split|cases|pmatrix|bmatrix|vmatrix|matrix)(\*?)\}[\s\S]*?\\end\{\1\2\}/g;

/**
 * Chuẩn hóa các dấu phân cách LaTeX phổ biến từ LLM về dạng remark-math + KaTeX hiểu chắc chắn:
 *   \[ ... \] / \\[ ... \\]  -->  $$ ... $$
 *   \( ... \) / \\( ... \\)  -->  $ ... $
 *   [ \n <latex> \n ]        -->  $$ ... $$ (khi LLM rớt dấu \)
 *   \begin{align}...\end{align} trần (chưa bọc $/$$) --> $$ ... $$
 * Giữ nguyên nội dung bên trong code block ```...``` và inline code `...`.
 */
export function normalizeMath(raw: string): string {
  if (!raw) return "";
  const segments = raw.split(/(```[\s\S]*?```|`[^`\n]+`)/g);
  return segments
    .map((seg, i) => {
      if (i % 2 === 1) return seg; // bên trong fenced code block hoặc inline code

      let out = seg
        // 1. Display math \[ ... \] và \\[ ... \\]
        .replace(/\\{1,2}\[([\s\S]*?)\\{1,2}\]/g, (_, expr: string) => `\n\n$$\n${expr.trim()}\n$$\n\n`)
        // 2. Inline math \( ... \) và \\( ... \\)
        .replace(/\\{1,2}\(([\s\S]*?)\\{1,2}\)/g, (_, expr: string) => `$${expr.trim()}$`)
        // 3. Khối display math xuống dòng bị rớt dấu \:  [\n  \frac{a}{b} \n]
        .replace(
          /(?:^|\n)[ \t]*\[[ \t]*\n([\s\S]*?\\[a-zA-Z]+[\s\S]*?)\n[ \t]*\][ \t]*(?=\n|$)/g,
          (_, expr: string) => `\n\n$$\n${expr.trim()}\n$$\n\n`
        );

      // 4. Bọc môi trường LaTeX trần (\begin{align}...\end{align}, \begin{cases}...) nếu chưa nằm trong $/$$
      const mathParts = out.split(/(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)/g);
      out = mathParts
        .map((part, idx) => {
          if (idx % 2 === 1) return part; // đã nằm trong $ hoặc $$
          return part.replace(BARE_LATEX_ENV_RE, (env) => `\n\n$$\n${env.trim()}\n$$\n\n`);
        })
        .join("");

      return out;
    })
    .join("");
}

interface MarkdownProps {
  content: string;
  className?: string;
  inline?: boolean;
}

/** Bộ render Markdown dùng chung hỗ trợ GFM (bảng, checklist) và công thức toán LaTeX chuẩn KaTeX. */
export function Markdown({ content, className = "", inline = false }: MarkdownProps) {
  const normalized = normalizeMath(content);
  const Wrapper = inline ? "span" : "div";
  return (
    <Wrapper className={`prose-chat ${inline ? "prose-chat-inline" : ""} ${className}`.trim()}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { strict: false, throwOnError: false }]]}
        components={{
          table({ children, ...props }) {
            return (
              <div className="overflow-x-auto max-w-full my-3">
                <table {...props}>{children}</table>
              </div>
            );
          },
          code({ className: codeClass, children, ...props }) {
            const rawCode = String(children ?? "").replace(/\n$/, "");
            const isMermaid = /language-mermaid/i.test(codeClass || "");
            if (isMermaid && rawCode.trim().toLowerCase().startsWith("mindmap")) {
              return <MindmapCanvas code={rawCode} />;
            }
            return (
              <code className={codeClass} {...props}>
                {children}
              </code>
            );
          },
        }}
      >
        {normalized}
      </ReactMarkdown>
    </Wrapper>
  );
}
