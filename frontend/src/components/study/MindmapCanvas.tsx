"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Download, Maximize2, Minimize2, RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";

interface TreeNode {
  id: number;
  label: string;
  lines: string[];
  parent: number;
  depth: number;
  children: number[];
  y: number;
  colorIdx: number;
}

const BRANCH_COLORS = ["#818cf8", "#38bdf8", "#34d399", "#fbbf24", "#f472b6", "#a78bfa", "#2dd4bf"];
const BRANCH_FILLS = [
  "rgba(99,102,241,0.18)",
  "rgba(14,165,233,0.18)",
  "rgba(16,185,129,0.18)",
  "rgba(245,158,11,0.18)",
  "rgba(236,72,153,0.18)",
  "rgba(139,92,246,0.18)",
  "rgba(20,184,166,0.18)",
];

function wrapLabel(label: string, maxChars = 24): string[] {
  const words = label.split(/\s+/).filter(Boolean);
  if (!words.length || label.length <= maxChars) return [label];
  const l1: string[] = [];
  const l2: string[] = [];
  for (const w of words) {
    const curLen = l1.join(" ").length;
    if (!l2.length && (curLen + (l1.length ? 1 : 0) + w.length <= maxChars || !l1.length)) {
      l1.push(w);
    } else {
      l2.push(w);
    }
  }
  const out = [l1.join(" ")];
  if (l2.length) {
    let second = l2.join(" ");
    if (second.length > maxChars + 4) second = second.slice(0, maxChars + 1).trimEnd() + "…";
    out.push(second);
  }
  return out;
}

function parseMindmap(code: string) {
  const rawLines = code
    .split(/\r?\n/)
    .filter((ln) => ln.trim() && !ln.trim().startsWith("```"));

  const nodes: TreeNode[] = [];
  const stack: Array<{ indent: number; id: number }> = [];

  for (const ln of rawLines) {
    const trimmed = ln.trim();
    if (trimmed.toLowerCase() === "mindmap") continue;
    const indent = ln.length - ln.trimStart().length;
    const label = trimmed.replace(/^(?:root)?[\(\[\{]+|[\)\]\}]+$/g, "").trim();
    if (!label) continue;

    while (stack.length && stack[stack.length - 1].indent >= indent) {
      stack.pop();
    }
    const parent = stack.length ? stack[stack.length - 1].id : -1;
    const depth = stack.length;
    const id = nodes.length;
    nodes.push({
      id,
      label: label.slice(0, 64),
      lines: wrapLabel(label.slice(0, 64), 24),
      parent,
      depth,
      children: [],
      y: 0,
      colorIdx: 0,
    });
    if (parent >= 0) nodes[parent].children.push(id);
    stack.push({ indent, id });
  }

  if (!nodes.length) return null;

  const rowH = 54;
  const boxW = 212;
  const boxH = 42;
  const colStep = 260;
  const padX = 28;
  const padY = 28;
  let yCursor = 0;

  const assignY = (idx: number): number => {
    const children = nodes[idx].children;
    if (!children.length) {
      const y = yCursor;
      yCursor += rowH;
      nodes[idx].y = y;
      return y;
    }
    const ys = children.map(assignY);
    const y = ys.reduce((a, b) => a + b, 0) / ys.length;
    nodes[idx].y = y;
    return y;
  };

  nodes.filter((n) => n.parent === -1).forEach((r) => assignY(r.id));

  for (const n of nodes) {
    if (n.depth === 0) n.colorIdx = -1;
    else if (n.depth === 1) {
      const sibs = n.parent >= 0 ? nodes[n.parent].children : [n.id];
      n.colorIdx = sibs.indexOf(n.id) % BRANCH_COLORS.length;
    } else {
      n.colorIdx = nodes[n.parent]?.colorIdx ?? 0;
    }
  }

  const maxDepth = Math.max(...nodes.map((n) => n.depth), 0);
  const width = padX * 2 + maxDepth * colStep + boxW;
  const height = Math.max(rowH, yCursor) + padY * 2;

  return { nodes, width, height, boxW, boxH, colStep, padX, padY };
}

export function MindmapCanvas({ code }: { code: string }) {
  const layout = useMemo(() => parseMindmap(code), [code]);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, px: 0, py: 0 });
  const svgRef = useRef<SVGSVGElement | null>(null);

  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  if (!layout) {
    return (
      <pre className="p-3 rounded-xl text-xs overflow-x-auto" style={{ background: "rgba(0,0,0,0.3)" }}>
        {code}
      </pre>
    );
  }

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const downloadSvg = () => {
    if (!svgRef.current) return;
    const serializer = new XMLSerializer();
    const source = serializer.serializeToString(svgRef.current);
    const blob = new Blob([source], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "so-do-tu-duy.svg";
    a.click();
    URL.revokeObjectURL(url);
  };

  const onMouseDown = (e: React.MouseEvent) => {
    setDragging(true);
    dragStart.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
  };
  const onMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return;
    setPan({
      x: dragStart.current.px + (e.clientX - dragStart.current.x),
      y: dragStart.current.py + (e.clientY - dragStart.current.y),
    });
  };
  const onMouseUp = () => setDragging(false);

  const renderSvg = () => (
    <svg
      ref={svgRef}
      xmlns="http://www.w3.org/2000/svg"
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      className="select-none"
      style={{
        width: `${layout.width}px`,
        height: `${layout.height}px`,
        maxWidth: "none",
        transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
        transformOrigin: "top left",
        transition: dragging ? "none" : "transform 120ms ease-out",
      }}
    >
      {layout.nodes.map((n) => {
        if (n.parent < 0) return null;
        const p = layout.nodes[n.parent];
        const x0 = layout.padX + p.depth * layout.colStep + layout.boxW;
        const y0 = layout.padY + p.y + layout.boxH / 2;
        const x1 = layout.padX + n.depth * layout.colStep;
        const y1 = layout.padY + n.y + layout.boxH / 2;
        const cx = (x0 + x1) / 2;
        const stroke = BRANCH_COLORS[n.colorIdx % BRANCH_COLORS.length];
        return (
          <path
            key={`edge-${n.id}`}
            d={`M ${x0} ${y0} C ${cx} ${y0}, ${cx} ${y1}, ${x1} ${y1}`}
            fill="none"
            stroke={stroke}
            strokeWidth={2}
            strokeOpacity={0.78}
          />
        );
      })}

      {layout.nodes.map((n) => {
        const x = layout.padX + n.depth * layout.colStep;
        const y = layout.padY + n.y;
        const isRoot = n.depth === 0;
        const isBranch = n.depth === 1;
        const ci = Math.max(0, n.colorIdx) % BRANCH_COLORS.length;
        const fill = isRoot ? "#4f46e5" : isBranch ? BRANCH_FILLS[ci] : "rgba(15, 23, 42, 0.85)";
        const stroke = isRoot ? "#a5b4fc" : BRANCH_COLORS[ci];
        const textColor = isRoot ? "#ffffff" : "#f1f5f9";
        return (
          <g key={`node-${n.id}`}>
            <rect
              x={x}
              y={y}
              width={layout.boxW}
              height={layout.boxH}
              rx={9}
              ry={9}
              fill={fill}
              stroke={stroke}
              strokeWidth={isRoot || isBranch ? 1.6 : 1.1}
            />
            {n.lines.length === 1 ? (
              <text
                x={x + layout.boxW / 2}
                y={y + layout.boxH / 2 + 4}
                textAnchor="middle"
                fontSize={isRoot ? 12 : isBranch ? 11 : 10}
                fontWeight={isRoot ? 700 : isBranch ? 600 : 400}
                fill={textColor}
              >
                {n.lines[0]}
              </text>
            ) : (
              <>
                <text
                  x={x + layout.boxW / 2}
                  y={y + layout.boxH / 2 - 2}
                  textAnchor="middle"
                  fontSize={isRoot ? 11.5 : 10}
                  fontWeight={isRoot ? 700 : isBranch ? 600 : 400}
                  fill={textColor}
                >
                  {n.lines[0]}
                </text>
                <text
                  x={x + layout.boxW / 2}
                  y={y + layout.boxH / 2 + 12}
                  textAnchor="middle"
                  fontSize={isRoot ? 11.5 : 10}
                  fontWeight={isRoot ? 700 : isBranch ? 600 : 400}
                  fill={textColor}
                >
                  {n.lines[1]}
                </text>
              </>
            )}
          </g>
        );
      })}
    </svg>
  );

  const toolbar = (
    <div
      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs"
      style={{ borderBottom: "1px solid var(--border-subtle)", background: "rgba(13,13,38,0.85)" }}
    >
      <span className="font-semibold" style={{ color: "#c4b5fd" }}>
        Sơ đồ tư duy · Kéo để di chuyển ({Math.round(zoom * 100)}%)
      </span>
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(0.45, +(z - 0.15).toFixed(2)))}
          title="Thu nhỏ"
          className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
          style={{ color: "var(--text-secondary)" }}
        >
          <ZoomOut size={14} />
        </button>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(2.2, +(z + 0.15).toFixed(2)))}
          title="Phóng to"
          className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
          style={{ color: "var(--text-secondary)" }}
        >
          <ZoomIn size={14} />
        </button>
        <button
          type="button"
          onClick={resetView}
          title="Đặt lại khung nhìn"
          className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
          style={{ color: "var(--text-secondary)" }}
        >
          <RotateCcw size={13} />
        </button>
        <button
          type="button"
          onClick={downloadSvg}
          title="Tải ảnh SVG sắc nét"
          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg hover:bg-white/10 transition cursor-pointer"
          style={{ color: "#93c5fd" }}
        >
          <Download size={13} />
          SVG
        </button>
        <button
          type="button"
          onClick={() => setFullscreen((v) => !v)}
          title={fullscreen ? "Thu gọn" : "Xem toàn màn hình"}
          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg hover:bg-white/10 transition cursor-pointer"
          style={{ color: "#c4b5fd" }}
        >
          {fullscreen ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
          {fullscreen ? "Thu gọn" : "Toàn màn hình"}
        </button>
        {fullscreen && (
          <button
            type="button"
            onClick={() => setFullscreen(false)}
            title="Đóng (Esc)"
            className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
            style={{ color: "var(--text-secondary)" }}
          >
            <X size={15} />
          </button>
        )}
      </div>
    </div>
  );

  const canvasBox = (heightClass: string) => (
    <div
      className={`w-full ${heightClass} overflow-auto ${dragging ? "cursor-grabbing" : "cursor-grab"}`}
      style={{ background: "rgba(8, 8, 26, 0.92)" }}
      onMouseDown={onMouseDown}
      onMouseMove={onMouseMove}
      onMouseUp={onMouseUp}
      onMouseLeave={onMouseUp}
    >
      <div className="p-3 min-w-max">{renderSvg()}</div>
    </div>
  );

  return (
    <>
      <div
        className="my-3 rounded-xl overflow-hidden"
        style={{ border: "1px solid rgba(160,140,255,0.32)" }}
      >
        {toolbar}
        {canvasBox("max-h-[420px]")}
      </div>

      {fullscreen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-3 md:p-6"
          style={{ background: "rgba(4, 3, 18, 0.88)", backdropFilter: "blur(6px)" }}
          onClick={() => setFullscreen(false)}
        >
          <div
            className="card-night w-[96vw] h-[92vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            {toolbar}
            {canvasBox("flex-1")}
          </div>
        </div>
      )}
    </>
  );
}
