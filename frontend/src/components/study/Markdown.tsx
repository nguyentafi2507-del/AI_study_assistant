"use client";

import type { ReactNode } from "react";

// ── Inline: **đậm**, *nghiêng*, `code` ──
function inline(text: string, keyPrefix: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g).filter(Boolean);
  return parts.map((p, i) => {
    const key = `${keyPrefix}-${i}`;
    if (p.startsWith("**") && p.endsWith("**") && p.length > 4) {
      return (
        <strong key={key} style={{ color: "var(--text-primary)", fontWeight: 700 }}>
          {p.slice(2, -2)}
        </strong>
      );
    }
    if (p.startsWith("`") && p.endsWith("`") && p.length > 2) {
      return (
        <code
          key={key}
          className="px-1.5 py-0.5 rounded text-[0.9em]"
          style={{ background: "var(--bg-elevated)", color: "#c4b5fd" }}
        >
          {p.slice(1, -1)}
        </code>
      );
    }
    if (p.startsWith("*") && p.endsWith("*") && p.length > 2) {
      return <em key={key}>{p.slice(1, -1)}</em>;
    }
    return <span key={key}>{p}</span>;
  });
}

const HEADING = /^(#{1,4})\s+(.*)$/;
const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

function splitRow(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}

function isSpecial(line: string): boolean {
  return (
    line.trim() === "" ||
    line.trim().startsWith("```") ||
    HEADING.test(line) ||
    BULLET.test(line) ||
    NUMBERED.test(line) ||
    TABLE_ROW.test(line)
  );
}

export function Markdown({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  let k = 0;

  while (i < lines.length) {
    const line = lines[i];
    const key = `b${k++}`;

    if (line.trim() === "") {
      i++;
      continue;
    }

    // Code block
    if (line.trim().startsWith("```")) {
      const code: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) code.push(lines[i++]);
      i++;
      out.push(
        <pre
          key={key}
          className="my-3 p-4 rounded-xl overflow-x-auto text-sm"
          style={{ background: "var(--bg-elevated)", color: "var(--text-primary)" }}
        >
          <code>{code.join("\n")}</code>
        </pre>
      );
      continue;
    }

    // Heading
    const h = line.match(HEADING);
    if (h) {
      const level = h[1].length;
      const size = level === 1 ? "text-2xl" : level === 2 ? "text-xl" : "text-lg";
      out.push(
        <h3
          key={key}
          className={`${size} font-bold mt-7 mb-3 pb-2`}
          style={{
            color: "var(--text-primary)",
            borderBottom: level <= 2 ? "1px solid var(--border-default)" : "none",
          }}
        >
          {inline(h[2], key)}
        </h3>
      );
      i++;
      continue;
    }

    // Table
    if (TABLE_ROW.test(line) && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1])) {
      const header = splitRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && TABLE_ROW.test(lines[i])) rows.push(splitRow(lines[i++]));
      out.push(
        <div key={key} className="my-4 overflow-x-auto rounded-xl" style={{ border: "1px solid var(--border-default)" }}>
          <table className="w-full text-sm">
            <thead style={{ background: "var(--bg-elevated)" }}>
              <tr>
                {header.map((c, ci) => (
                  <th key={ci} className="text-left px-3 py-2 font-semibold" style={{ color: "var(--text-primary)" }}>
                    {inline(c, `${key}h${ci}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, ri) => (
                <tr key={ri} style={{ borderTop: "1px solid var(--border-default)" }}>
                  {r.map((c, ci) => (
                    <td key={ci} className="px-3 py-2" style={{ color: "var(--text-secondary)" }}>
                      {inline(c, `${key}r${ri}c${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // List (bullet hoặc đánh số)
    const isBullet = BULLET.test(line);
    const isNumbered = NUMBERED.test(line);
    if (isBullet || isNumbered) {
      const re = isBullet ? BULLET : NUMBERED;
      const items: string[] = [];
      while (i < lines.length && re.test(lines[i])) {
        items.push(lines[i].match(re)![1]);
        i++;
      }
      const Tag = isBullet ? "ul" : "ol";
      out.push(
        <Tag
          key={key}
          className={`my-3 pl-6 space-y-1.5 ${isBullet ? "list-disc" : "list-decimal"}`}
          style={{ color: "var(--text-secondary)" }}
        >
          {items.map((it, ii) => (
            <li key={ii} className="leading-relaxed pl-1">
              {inline(it, `${key}i${ii}`)}
            </li>
          ))}
        </Tag>
      );
      continue;
    }

    // Đoạn văn
    const para: string[] = [];
    while (i < lines.length && !isSpecial(lines[i])) para.push(lines[i++]);
    if (para.length === 0) {
      i++;
      continue;
    }
    out.push(
      <p key={key} className="my-3 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
        {inline(para.join(" "), key)}
      </p>
    );
  }

  return <div className="text-[15px]">{out}</div>;
}