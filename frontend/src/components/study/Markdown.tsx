"use client";

import dynamic from "next/dynamic";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

const MindmapCanvas = dynamic(
  () => import("@/components/study/MindmapCanvas").then((m) => m.MindmapCanvas),
  {
    ssr: false,
    loading: () => (
      <div className="h-48 rounded-xl animate-pulse my-2" style={{ background: "rgba(255,255,255,0.05)" }} />
    ),
  }
);

function safeUrlTransform(url: string): string {
  const trimmed = (url || "").trim();
  const low = trimmed.toLowerCase();
  if (low.startsWith("javascript:") || low.startsWith("vbscript:") || low.startsWith("data:text/html")) {
    return "";
  }
  return trimmed;
}

const BARE_LATEX_ENV_RE =
  /\\begin\{(equation|align|aligned|gather|multline|split|cases|pmatrix|bmatrix|vmatrix|matrix)(\*?)\}[\s\S]*?\\end\{\1\2\}/g;

const INLINE_SPACED_MATH_RE = /(?<!\\)(?<!\$)\$(?!\$)([ \t]+)([^$\n]+?)([ \t]+)\$(?!\$)/g;
const INLINE_DISPLAY_MATH_RE = /(?<!\n)\$\$([^\n$]+?)\$\$(?!\n)/g;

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
        )
        // 3b. Block math $$...$$ nằm chung 1 dòng với chữ -> tách dòng riêng cho remark-math
        .replace(INLINE_DISPLAY_MATH_RE, (_, expr: string) => `\n\n$$\n${expr.trim()}\n$$\n\n`)
        // 3c. Inline math có khoảng trắng sát dấu $ (vd: "$ \frac{a}{b} $") -> "$\frac{a}{b}$" (bỏ qua giá tiền $100)
        .replace(INLINE_SPACED_MATH_RE, (full, _sp1: string, body: string) => {
          const trimmed = body.trim();
          if (!trimmed || /^\d+(?:[.,]\d+)?$/.test(trimmed)) return full;
          return `$${trimmed}$`;
        });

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
        rehypePlugins={[[rehypeKatex, { strict: false, throwOnError: false, trust: false }]]}
        urlTransform={safeUrlTransform}
        components={{
          a({ href, children, ...props }) {
            const isExternal = typeof href === "string" && /^https?:\/\//i.test(href);
            return (
              <a
                href={href}
                {...(isExternal ? { target: "_blank", rel: "noopener noreferrer" } : {})}
                {...props}
              >
                {children}
              </a>
            );
          },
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
