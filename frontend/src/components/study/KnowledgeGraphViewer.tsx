"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Compass,
  GitBranch,
  Layers,
  Maximize2,
  MessageSquare,
  Search,
  Sparkles,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { ConceptMasteryItem, KGNode, KnowledgeGraphData } from "@/hooks/useAdaptive";

export type MasteryStatus = "mastered" | "learning" | "weak";

interface KnowledgeGraphViewerProps {
  graph: KnowledgeGraphData;
  chatId: string;
  weakConcepts?: { id: string; front: string; box: number }[];
  conceptMastery?: ConceptMasteryItem[];
  bktDisclaimer?: string;
}

const NODE_W = 196;
const NODE_H = 72;
const COL_GAP = 108;
const ROW_GAP = 114;
const CELL_W = NODE_W + COL_GAP; // 304px — khoảng trống cực thoáng tránh đè khung/mũi tên
const CELL_H = NODE_H + ROW_GAP; // 186px
const PAD_X = 96;
const PAD_Y = 86;

const GROUP_META: Record<string, { label: string; color: string; bg: string }> = {
  core: { label: "Cốt lõi", color: "#a78bfa", bg: "rgba(139, 92, 246, 0.20)" },
  concept: { label: "Khái niệm", color: "#38bdf8", bg: "rgba(56, 189, 248, 0.16)" },
  method: { label: "Phương pháp", color: "#34d399", bg: "rgba(52, 211, 153, 0.16)" },
  example: { label: "Ví dụ", color: "#fbbf24", bg: "rgba(251, 191, 36, 0.16)" },
};

const STATUS_META: Record<
  MasteryStatus,
  { label: string; color: string; bg: string; border: string }
> = {
  mastered: {
    label: "Đã nắm vững",
    color: "#4ade80",
    bg: "rgba(34, 197, 94, 0.16)",
    border: "rgba(74, 222, 128, 0.55)",
  },
  learning: {
    label: "Đang học",
    color: "#fbbf24",
    bg: "rgba(245, 158, 11, 0.16)",
    border: "rgba(251, 191, 36, 0.55)",
  },
  weak: {
    label: "Cần ôn",
    color: "#fb7185",
    bg: "rgba(244, 63, 94, 0.16)",
    border: "rgba(251, 113, 133, 0.55)",
  },
};

function normalizeVi(str: string): string {
  return (str || "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

function splitLabelLines(label: string, maxChars = 18): [string, string?] {
  const clean = (label || "").trim();
  if (clean.length <= maxChars) return [clean];
  const words = clean.split(/\s+/);
  let line1 = "";
  let line2 = "";
  for (const w of words) {
    if (!line1) {
      line1 = w;
    } else if ((line1 + " " + w).length <= maxChars) {
      line1 += " " + w;
    } else {
      line2 = line2 ? line2 + " " + w : w;
    }
  }
  if (!line2) return [clean.slice(0, maxChars - 1) + "…"];
  if (line2.length > maxChars) line2 = line2.slice(0, maxChars - 1) + "…";
  return [line1, line2];
}

/** Tính điểm giao chính xác từ tâm hình chữ nhật (NODE_W × NODE_H) theo hướng (dx, dy) để mũi tên chạm đúng viền thẻ. */
function rectBorderPoint(cx: number, cy: number, dx: number, dy: number, pad = 6): { x: number; y: number } {
  const hw = NODE_W / 2 + pad;
  const hh = NODE_H / 2 + pad;
  if (dx === 0 && dy === 0) return { x: cx, y: cy };
  const tx = dx !== 0 ? hw / Math.abs(dx) : Infinity;
  const ty = dy !== 0 ? hh / Math.abs(dy) : Infinity;
  const t = Math.min(tx, ty);
  return { x: cx + dx * t, y: cy + dy * t };
}

/** Tính bố cục phân tầng (topological layers) với kích thước canvas động — đảm bảo 100% không đè khung hay chữ. */
function computeLayeredLayout(
  nodes: KGNode[],
  edges: { source: string; target: string; relation: string }[]
): {
  positions: Record<string, { x: number; y: number; node: KGNode }>;
  width: number;
  height: number;
} {
  const positions: Record<string, { x: number; y: number; node: KGNode }> = {};
  if (!nodes.length) return { positions, width: 920, height: 520 };

  const inDeg: Record<string, number> = {};
  const adj: Record<string, string[]> = {};
  for (const n of nodes) {
    inDeg[n.id] = 0;
    adj[n.id] = [];
  }
  for (const e of edges) {
    if (adj[e.source] && inDeg[e.target] !== undefined && e.source !== e.target) {
      adj[e.source].push(e.target);
      inDeg[e.target] += 1;
    }
  }

  // BFS phân tầng từ các nút gốc (core hoặc inDegree == 0)
  const level: Record<string, number> = {};
  const queue: string[] = [];
  for (const n of nodes) {
    if (inDeg[n.id] === 0 || n.group === "core") {
      if (level[n.id] === undefined) {
        level[n.id] = 0;
        queue.push(n.id);
      }
    }
  }
  if (!queue.length) {
    level[nodes[0].id] = 0;
    queue.push(nodes[0].id);
  }

  while (queue.length) {
    const cur = queue.shift()!;
    for (const nxt of adj[cur] || []) {
      if (level[nxt] === undefined) {
        level[nxt] = Math.min(4, (level[cur] ?? 0) + 1);
        queue.push(nxt);
      }
    }
  }
  for (const n of nodes) {
    if (level[n.id] === undefined) level[n.id] = 1;
  }

  // Tối đa 4 nút mỗi hàng khi nhiều kiến thức (>= 9 nút), 3 nút khi ít hơn để mở rộng ngang thoáng mắt
  const maxPerRow = nodes.length >= 9 ? 4 : 3;
  const buckets: KGNode[][] = [];
  const rawLevels = Array.from(new Set(Object.values(level))).sort((a, b) => a - b);
  for (const lv of rawLevels) {
    const groupNodes = nodes.filter((n) => level[n.id] === lv);
    for (let i = 0; i < groupNodes.length; i += maxPerRow) {
      buckets.push(groupNodes.slice(i, i + maxPerRow));
    }
  }

  const maxCols = Math.max(1, ...buckets.map((r) => r.length));
  const rowCount = buckets.length;
  const width = Math.max(1060, PAD_X * 2 + (maxCols - 1) * CELL_W + NODE_W);
  const height = Math.max(580, PAD_Y * 2 + (rowCount - 1) * CELL_H + NODE_H);

  const totalContentH = (rowCount - 1) * CELL_H + NODE_H;
  const startY = (height - totalContentH) / 2 + NODE_H / 2;

  buckets.forEach((row, rIdx) => {
    const y = startY + rIdx * CELL_H;
    const rowWidth = (row.length - 1) * CELL_W + NODE_W;
    const startX = (width - rowWidth) / 2 + NODE_W / 2;
    row.forEach((node, cIdx) => {
      positions[node.id] = { x: startX + cIdx * CELL_W, y, node };
    });
  });

  return { positions, width, height };
}

export function KnowledgeGraphViewer({
  graph,
  chatId,
  weakConcepts = [],
  conceptMastery = [],
  bktDisclaimer,
}: KnowledgeGraphViewerProps) {
  const storageKey = `moon-kg-status-${graph.id}`;

  // 1. Trạng thái nắm vững từng node (lưu localStorage để người học đánh dấu tiến độ ngay trên đồ thị)
  const [statuses, setStatuses] = useState<Record<string, MasteryStatus>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  // 2. Bộ lọc & tìm kiếm & chế độ làm nổi bật
  const [statusFilter, setStatusFilter] = useState<"all" | MasteryStatus>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [showPrereqs, setShowPrereqs] = useState(true);
  const [showRelated, setShowRelated] = useState(true);
  const [viewMode, setViewMode] = useState<"graph" | "list">("graph");
  const [showPlainGuide, setShowPlainGuide] = useState(true);

  // 3. Zoom & Pan + Kéo thả từng khung node + Mở rộng khung đồ thị khi nhiều khái niệm
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [expanded, setExpanded] = useState(graph.nodes.length >= 8);
  const [dragging, setDragging] = useState(false);
  const [draggingNodeId, setDraggingNodeId] = useState<string | null>(null);
  const [customPositions, setCustomPositions] = useState<Record<string, { x: number; y: number }>>({});
  const movedDuringDrag = useRef(false);
  const nodeMovedRef = useRef(false);
  const dragStart = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const nodeDragStart = useRef<{
    id: string;
    clientX: number;
    clientY: number;
    origX: number;
    origY: number;
  } | null>(null);

  // Ánh xạ dữ liệu BKT vào từng node theo tên khái niệm chuẩn hóa (nếu có)
  const bktByNodeId = useMemo(() => {
    const map: Record<string, ConceptMasteryItem> = {};
    if (!conceptMastery.length) return map;
    for (const n of graph.nodes) {
      const normLabel = normalizeVi(n.label);
      const exact = conceptMastery.find((c) => normalizeVi(c.concept) === normLabel);
      const fuzzy =
        exact ||
        conceptMastery.find((c) => {
          const nc = normalizeVi(c.concept);
          return nc.length >= 4 && (nc.includes(normLabel) || normLabel.includes(nc));
        });
      if (fuzzy) map[n.id] = fuzzy;
    }
    return map;
  }, [graph.nodes, conceptMastery]);

  // Khởi tạo trạng thái nắm vững (ưu tiên ước lượng BKT nếu đủ dữ liệu, tiếp đến saved localStorage, tiếp đến Flashcards yếu)
  useEffect(() => {
    let saved: Record<string, MasteryStatus> = {};
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) saved = JSON.parse(raw);
    } catch {
      saved = {};
    }
    const weakNorms = weakConcepts.map((w) => normalizeVi(w.front));
    const init: Record<string, MasteryStatus> = {};
    for (const n of graph.nodes) {
      const bkt = bktByNodeId[n.id];
      if (bkt && bkt.attempts > 0) {
        init[n.id] = bkt.p_known_estimate < 0.45 ? "weak" : bkt.p_known_estimate < 0.75 ? "learning" : "mastered";
      } else if (saved[n.id]) {
        init[n.id] = saved[n.id];
      } else {
        const normLabel = normalizeVi(n.label);
        const isWeak = weakNorms.some((w) => w && (w.includes(normLabel) || normLabel.includes(w)));
        init[n.id] = isWeak ? "weak" : "learning";
      }
    }
    setStatuses(init);
    setSelectedId(null);
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setCustomPositions({});
  }, [graph.id, graph.nodes, storageKey, weakConcepts, bktByNodeId]);

  const updateNodeStatus = (nodeId: string, next: MasteryStatus) => {
    setStatuses((prev) => {
      const updated = { ...prev, [nodeId]: next };
      try {
        localStorage.setItem(storageKey, JSON.stringify(updated));
      } catch {
        // ignore storage quota errors
      }
      return updated;
    });
  };

  const { positions: baseLayout, width: canvasW, height: canvasH } = useMemo(
    () => computeLayeredLayout(graph.nodes, graph.edges),
    [graph.nodes, graph.edges]
  );

  // Gộp vị trí mặc định với vị trí người dùng kéo thả thủ công để tránh đè chữ/khung
  const layout = useMemo(() => {
    const merged: Record<string, { x: number; y: number; node: KGNode }> = {};
    for (const [id, entry] of Object.entries(baseLayout)) {
      const custom = customPositions[id];
      merged[id] = custom ? { ...entry, x: custom.x, y: custom.y } : entry;
    }
    return merged;
  }, [baseLayout, customPositions]);

  // Xây dựng bản đồ tiên quyết (incoming) & liên quan (outgoing)
  const { prereqMap, relatedMap } = useMemo(() => {
    const pre: Record<string, { id: string; relation: string }[]> = {};
    const rel: Record<string, { id: string; relation: string }[]> = {};
    for (const n of graph.nodes) {
      pre[n.id] = [];
      rel[n.id] = [];
    }
    for (const e of graph.edges) {
      if (pre[e.target]) pre[e.target].push({ id: e.source, relation: e.relation });
      if (rel[e.source]) rel[e.source].push({ id: e.target, relation: e.relation });
    }
    return { prereqMap: pre, relatedMap: rel };
  }, [graph.nodes, graph.edges]);

  // Tính tập nút tiên quyết & nút liên quan cho nút đang chọn
  const { prereqIds, relatedIds } = useMemo(() => {
    const pSet = new Set<string>();
    const rSet = new Set<string>();
    if (!selectedId) return { prereqIds: pSet, relatedIds: rSet };

    // BFS ngược tìm toàn bộ tiên quyết
    const q = [selectedId];
    while (q.length) {
      const cur = q.shift()!;
      for (const item of prereqMap[cur] || []) {
        if (!pSet.has(item.id) && item.id !== selectedId) {
          pSet.add(item.id);
          q.push(item.id);
        }
      }
    }
    // Liên quan trực tiếp (outgoing + anh em cùng nguồn)
    for (const item of relatedMap[selectedId] || []) {
      if (item.id !== selectedId && !pSet.has(item.id)) {
        rSet.add(item.id);
      }
    }
    return { prereqIds: pSet, relatedIds: rSet };
  }, [selectedId, prereqMap, relatedMap]);

  // Tìm kiếm node
  const searchNorm = normalizeVi(searchQuery.trim());
  const matchedIds = useMemo(() => {
    if (!searchNorm) return new Set<string>();
    return new Set(
      graph.nodes
        .filter(
          (n) =>
            normalizeVi(n.label).includes(searchNorm) ||
            normalizeVi(n.summary || "").includes(searchNorm)
        )
        .map((n) => n.id)
    );
  }, [graph.nodes, searchNorm]);

  // Đếm theo trạng thái
  const statusCounts = useMemo(() => {
    const counts = { all: graph.nodes.length, mastered: 0, learning: 0, weak: 0 };
    for (const n of graph.nodes) {
      const st = statuses[n.id] ?? "learning";
      counts[st] += 1;
    }
    return counts;
  }, [graph.nodes, statuses]);

  // Đề xuất kiến thức nên học tiếp (Learning Recommendation)
  const recommendation = useMemo(() => {
    const candidates = graph.nodes.filter((n) => (statuses[n.id] ?? "learning") !== "mastered");
    if (!candidates.length) return null;

    const scored = candidates.map((n) => {
      const directPrereqs = prereqMap[n.id] || [];
      const unmet = directPrereqs.filter((p) => (statuses[p.id] ?? "learning") !== "mastered").length;
      const st = statuses[n.id] ?? "learning";
      // Ưu tiên: ít tiên quyết chưa học nhất → trạng thái weak → nhóm core/concept
      let score = 100 - unmet * 35;
      if (st === "weak") score += 20;
      if (n.group === "core") score += 12;
      else if (n.group === "concept") score += 6;
      const reason =
        unmet === 0
          ? st === "weak"
            ? "Đã đủ nền tảng · Khái niệm đang yếu cần củng cố ngay"
            : "Đã đủ kiến thức tiên quyết · Sẵn sàng học tiếp"
          : `Nên củng cố cùng ${unmet} kiến thức tiên quyết trước đó`;
      return { node: n, score, reason, unmet };
    });

    scored.sort((a, b) => b.score - a.score);
    return scored[0];
  }, [graph.nodes, statuses, prereqMap]);

  // Diễn giải đồ thị bằng ngôn ngữ tự nhiên (chủ đề trung tâm, nhóm theo vai trò & mạch liên kết chính)
  const plainNarrative = useMemo(() => {
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    const coreNodes = graph.nodes.filter((n) => n.group === "core");
    const pillarNodes = graph.nodes.filter((n) => n.group === "concept" || n.group === "method");
    const exampleNodes = graph.nodes.filter((n) => n.group === "example");
    const keyLinks = graph.edges
      .slice(0, 5)
      .map((e) => {
        const s = byId.get(e.source);
        const t = byId.get(e.target);
        if (!s || !t) return null;
        return { source: s.label, relation: e.relation || "liên quan tới", target: t.label, targetId: t.id };
      })
      .filter((x): x is { source: string; relation: string; target: string; targetId: string } => x !== null);
    return { coreNodes, pillarNodes, exampleNodes, keyLinks };
  }, [graph.nodes, graph.edges]);

  const selectedNode = useMemo(
    () => graph.nodes.find((n) => n.id === selectedId) ?? null,
    [graph.nodes, selectedId]
  );

  const focusOnNode = (nodeId: string) => {
    setSelectedId(nodeId);
    const pos = layout[nodeId];
    if (!pos) return;
    const nextZoom = Math.max(zoom, 1.12);
    setZoom(nextZoom);
    setPan({
      x: canvasW / 2 - pos.x * nextZoom,
      y: canvasH / 2 - pos.y * nextZoom,
    });
  };

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  // Gắn native wheel listener với { passive: false } để preventDefault() không bị cảnh báo passive event
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.12 : -0.12;
      setZoom((z) => Math.max(0.45, Math.min(2.2, Number((z + delta).toFixed(2)))));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [viewMode, graph.id]);

  const handleMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    if ((e.target as HTMLElement).closest("[data-kg-node]")) return;
    setDragging(true);
    movedDuringDrag.current = false;
    dragStart.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handleNodeMouseDown = (e: React.MouseEvent<SVGGElement>, nodeId: string) => {
    e.stopPropagation();
    const pos = layout[nodeId];
    if (!pos) return;
    setDraggingNodeId(nodeId);
    nodeMovedRef.current = false;
    nodeDragStart.current = {
      id: nodeId,
      clientX: e.clientX,
      clientY: e.clientY,
      origX: pos.x,
      origY: pos.y,
    };
  };

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    // 1. Kéo di chuyển từng khung node (quy đổi chính xác theo tỷ lệ viewBox & zoom)
    if (nodeDragStart.current) {
      const { id, clientX, clientY, origX, origY } = nodeDragStart.current;
      const rawDx = e.clientX - clientX;
      const rawDy = e.clientY - clientY;
      if (Math.hypot(rawDx, rawDy) > 4) nodeMovedRef.current = true;

      let scaleX = 1;
      let scaleY = 1;
      if (svgRef.current) {
        const rect = svgRef.current.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          // SVG preserveAspectRatio="xMidYMid meet" dùng hệ số scale đồng đều
          const fitScale = Math.min(rect.width / canvasW, rect.height / canvasH);
          if (fitScale > 0) {
            scaleX = 1 / fitScale;
            scaleY = 1 / fitScale;
          }
        }
      }
      const worldDx = (rawDx * scaleX) / zoom;
      const worldDy = (rawDy * scaleY) / zoom;
      setCustomPositions((prev) => ({
        ...prev,
        [id]: { x: origX + worldDx, y: origY + worldDy },
      }));
      return;
    }

    // 2. Kéo nền canvas để dịch chuyển góc nhìn (pan)
    if (!dragging || !dragStart.current) return;
    const dx = e.clientX - dragStart.current.x;
    const dy = e.clientY - dragStart.current.y;
    if (Math.hypot(dx, dy) > 4) movedDuringDrag.current = true;
    setPan({
      x: dragStart.current.panX + dx,
      y: dragStart.current.panY + dy,
    });
  };

  const handleMouseUp = () => {
    if (nodeDragStart.current) {
      setDraggingNodeId(null);
      nodeDragStart.current = null;
      return;
    }
    if (dragging && !movedDuringDrag.current) {
      // Nhấn vào vùng trống để bỏ chọn nút → hiện lại toàn bộ đồ thị
      setSelectedId(null);
    }
    setDragging(false);
    dragStart.current = null;
  };

  const isNodeVisibleByFilter = (nodeId: string) => {
    const st = statuses[nodeId] ?? "learning";
    const passStatus = statusFilter === "all" || st === statusFilter;
    const passSearch = !searchNorm || matchedIds.has(nodeId);
    return passStatus && passSearch;
  };

  return (
    <div className="space-y-4">
      {/* ─── Banner Learning Recommendation ─── */}
      {recommendation ? (
        <div
          className="rounded-2xl px-5 py-3.5 flex flex-wrap items-center justify-between gap-3"
          style={{
            background:
              "linear-gradient(135deg, rgba(109, 94, 252, 0.20), rgba(56, 189, 248, 0.12))",
            border: "1px solid rgba(167, 139, 250, 0.42)",
          }}
        >
          <div className="flex items-center gap-3 min-w-0">
            <span
              className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0"
              style={{ background: "rgba(109, 94, 252, 0.28)", color: "#e9d5ff" }}
            >
              <Compass size={18} />
            </span>
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: "#d8b4fe" }}>
                Đề xuất kiến thức nên học tiếp (Learning Recommendation)
              </p>
              <p className="text-sm font-bold truncate" style={{ color: "var(--text-primary)" }}>
                {recommendation.node.label}{" "}
                <span className="font-normal text-xs" style={{ color: "var(--text-secondary)" }}>
                  — {recommendation.reason}
                </span>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => focusOnNode(recommendation.node.id)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white transition hover:opacity-90 cursor-pointer flex-shrink-0"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            Tập trung nút này
            <ArrowRight size={13} />
          </button>
        </div>
      ) : (
        <div
          className="rounded-2xl px-5 py-3 flex items-center gap-2.5"
          style={{
            background: "rgba(34, 197, 94, 0.12)",
            border: "1px solid rgba(74, 222, 128, 0.35)",
          }}
        >
          <CheckCircle2 size={18} style={{ color: "#4ade80" }} />
          <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            Tuyệt vời! Bạn đã đánh dấu nắm vững toàn bộ {graph.nodes.length} khái niệm trong đồ thị này.
          </p>
        </div>
      )}

      {/* ─── Diễn giải nhanh Đồ thị bằng lời dễ hiểu ─── */}
      <div
        className="rounded-2xl px-4 sm:px-5 py-3.5 space-y-2.5"
        style={{
          background: "rgba(15, 23, 42, 0.72)",
          border: "1px solid rgba(148, 163, 184, 0.22)",
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-bold flex items-center gap-2" style={{ color: "#e0e7ff" }}>
            <Sparkles size={14} style={{ color: "#a78bfa" }} />
            Diễn giải nhanh Đồ thị Kiến thức ({graph.nodes.length} khái niệm · {graph.edges.length} liên kết)
          </p>
          <button
            type="button"
            onClick={() => setShowPlainGuide((v) => !v)}
            className="text-[11px] font-medium px-2 py-0.5 rounded-md cursor-pointer hover:bg-white/10"
            style={{ color: "var(--text-secondary)" }}
          >
            {showPlainGuide ? "Thu gọn" : "Xem diễn giải"}
          </button>
        </div>
        {showPlainGuide && (
          <div className="space-y-2 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              💡 <strong>Cách đọc:</strong> Xem từ trên xuống dưới theo chiều mũi tên (<strong>A → B</strong> nghĩa là nắm <em>A</em> trước rồi học <em>B</em>). Nhấn vào bất kỳ ô nào để xem giải thích chi tiết hoặc chuyển sang tab <strong>Danh sách</strong> để đọc dạng thẻ.
            </p>
            {plainNarrative.coreNodes.length > 0 && (
              <div>
                <span className="font-semibold" style={{ color: "#c4b5fd" }}>1. Chủ đề trung tâm: </span>
                {plainNarrative.coreNodes.map((n, i) => (
                  <span key={n.id}>
                    {i > 0 && " · "}
                    <button
                      type="button"
                      onClick={() => focusOnNode(n.id)}
                      className="font-semibold underline decoration-dotted cursor-pointer"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {n.label}
                    </button>
                    {n.summary ? ` — ${n.summary}` : ""}
                  </span>
                ))}
              </div>
            )}
            {plainNarrative.pillarNodes.length > 0 && (
              <div>
                <span className="font-semibold" style={{ color: "#38bdf8" }}>2. Các trụ cột chính cần nắm: </span>
                {plainNarrative.pillarNodes.slice(0, 6).map((n, i) => (
                  <span key={n.id}>
                    {i > 0 && " · "}
                    <button
                      type="button"
                      onClick={() => focusOnNode(n.id)}
                      className="font-medium underline decoration-dotted cursor-pointer"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {n.label}
                    </button>
                  </span>
                ))}
              </div>
            )}
            {plainNarrative.keyLinks.length > 0 && (
              <div>
                <span className="font-semibold" style={{ color: "#34d399" }}>3. Mạch liên kết chính: </span>
                <ul className="mt-1 space-y-0.5 pl-4 list-disc">
                  {plainNarrative.keyLinks.map((lk, idx) => (
                    <li key={idx}>
                      <strong style={{ color: "var(--text-primary)" }}>{lk.source}</strong>{" "}
                      <span style={{ color: "#fde68a" }}>→ {lk.relation} →</span>{" "}
                      <button
                        type="button"
                        onClick={() => focusOnNode(lk.targetId)}
                        className="font-semibold underline decoration-dotted cursor-pointer"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {lk.target}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {/* ─── Thanh công cụ: Search Node · Filter by Status · Highlight Toggles ─── */}
      <div className="card-night p-4 flex flex-wrap items-center justify-between gap-3">
        {/* Search Node */}
        <div
          className="flex items-center gap-2 px-3 py-2 rounded-xl flex-1 min-w-[210px] max-w-sm"
          style={{ background: "rgba(8, 8, 24, 0.7)", border: "1px solid var(--border-default)" }}
        >
          <Search size={14} style={{ color: "var(--text-muted)" }} />
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Tìm kiếm khái niệm..."
            className="flex-1 bg-transparent text-xs focus:outline-none"
            style={{ color: "var(--text-primary)" }}
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              className="p-0.5 rounded hover:bg-white/10 cursor-pointer"
              style={{ color: "var(--text-muted)" }}
            >
              <X size={13} />
            </button>
          )}
        </div>

        {/* Filter by Status */}
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { id: "all", label: `Tất cả (${statusCounts.all})`, color: "#c4b5fd" },
              { id: "mastered", label: `Đã vững (${statusCounts.mastered})`, color: "#4ade80" },
              { id: "learning", label: `Đang học (${statusCounts.learning})`, color: "#fbbf24" },
              { id: "weak", label: `Cần ôn (${statusCounts.weak})`, color: "#fb7185" },
            ] as const
          ).map((f) => {
            const active = statusFilter === f.id;
            return (
              <button
                key={f.id}
                type="button"
                onClick={() => setStatusFilter(f.id)}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer"
                style={
                  active
                    ? {
                        background: "rgba(109, 94, 252, 0.28)",
                        border: "1px solid rgba(167, 139, 250, 0.55)",
                        color: "var(--text-primary)",
                      }
                    : {
                        background: "rgba(8, 8, 24, 0.5)",
                        border: "1px solid var(--border-subtle)",
                        color: "var(--text-secondary)",
                      }
                }
              >
                <span className="w-2 h-2 rounded-full" style={{ background: f.color }} />
                {f.label}
              </button>
            );
          })}
        </div>

        {/* Highlight Prerequisites & Related toggles + View mode toggle */}
        <div className="flex flex-wrap items-center gap-1.5">
          <div
            className="inline-flex rounded-lg p-0.5 mr-1"
            style={{ background: "rgba(8, 8, 24, 0.7)", border: "1px solid var(--border-subtle)" }}
          >
            <button
              type="button"
              onClick={() => setViewMode("graph")}
              className="px-2.5 py-1 rounded-md text-xs font-semibold cursor-pointer"
              style={
                viewMode === "graph"
                  ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "#fff" }
                  : { color: "var(--text-secondary)" }
              }
            >
              Đồ thị
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              className="px-2.5 py-1 rounded-md text-xs font-semibold cursor-pointer"
              style={
                viewMode === "list"
                  ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "#fff" }
                  : { color: "var(--text-secondary)" }
              }
            >
              Danh sách
            </button>
          </div>
          <button
            type="button"
            onClick={() => setShowPrereqs((v) => !v)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer"
            style={
              showPrereqs
                ? {
                    background: "rgba(245, 158, 11, 0.18)",
                    border: "1px solid rgba(251, 191, 36, 0.5)",
                    color: "#fde68a",
                  }
                : {
                    background: "rgba(8, 8, 24, 0.5)",
                    border: "1px solid var(--border-subtle)",
                    color: "var(--text-muted)",
                  }
            }
            title="Làm nổi bật các kiến thức tiên quyết của nút đang chọn"
          >
            <Layers size={12} />
            Tiên quyết
          </button>
          <button
            type="button"
            onClick={() => setShowRelated((v) => !v)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer"
            style={
              showRelated
                ? {
                    background: "rgba(56, 189, 248, 0.18)",
                    border: "1px solid rgba(56, 189, 248, 0.5)",
                    color: "#bae6fd",
                  }
                : {
                    background: "rgba(8, 8, 24, 0.5)",
                    border: "1px solid var(--border-subtle)",
                    color: "var(--text-muted)",
                  }
            }
            title="Làm nổi bật các kiến thức liên quan / mở rộng của nút đang chọn"
          >
            <GitBranch size={12} />
            Liên quan
          </button>
        </div>
      </div>

      {/* Kết quả tìm kiếm nhanh (nhấn để căn giữa ngay tới nút đó) */}
      {searchNorm && (
        <div className="flex flex-wrap items-center gap-2 px-1">
          <span className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
            Tìm thấy {matchedIds.size} khái niệm:
          </span>
          {graph.nodes
            .filter((n) => matchedIds.has(n.id))
            .map((n) => (
              <button
                key={n.id}
                type="button"
                onClick={() => focusOnNode(n.id)}
                className="px-2.5 py-1 rounded-full text-xs font-semibold transition hover:opacity-90 cursor-pointer"
                style={{
                  background: "rgba(56, 189, 248, 0.18)",
                  border: "1px solid rgba(56, 189, 248, 0.45)",
                  color: "#e0f2fe",
                }}
              >
                {n.label}
              </button>
            ))}
        </div>
      )}

      {/* ─── Bố cục chính: Danh sách gọn cho mobile hoặc Đồ thị SVG ─── */}
      {viewMode === "list" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {graph.nodes
            .filter((n) => isNodeVisibleByFilter(n.id))
            .map((n) => {
              const st = statuses[n.id] ?? "learning";
              const stMeta = STATUS_META[st];
              const gMeta = GROUP_META[n.group] ?? GROUP_META.concept;
              const prereqs = prereqMap[n.id] || [];
              const rels = relatedMap[n.id] || [];
              return (
                <div key={n.id} className="card-night p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-sm font-bold" style={{ color: "var(--text-primary)" }}>
                        {n.label}
                      </p>
                      <div className="flex flex-wrap items-center gap-1.5 mt-1">
                        <span
                          className="text-[10px] font-semibold px-2 py-0.5 rounded-full"
                          style={{ background: gMeta.bg, color: gMeta.color }}
                        >
                          {gMeta.label}
                        </span>
                        <span
                          className="text-[10px] font-semibold px-2 py-0.5 rounded-full"
                          style={{ background: stMeta.bg, color: stMeta.color, border: `1px solid ${stMeta.border}` }}
                        >
                          {stMeta.label}
                        </span>
                      </div>
                    </div>
                    <Link
                      href={`/chat/${chatId}?prompt=${encodeURIComponent(`Giải thích chi tiết khái niệm "${n.label}" và cho ví dụ minh họa dễ hiểu.`)}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold flex-shrink-0"
                      style={{ background: "rgba(109,94,252,0.18)", color: "#c4b5fd" }}
                    >
                      <MessageSquare size={12} /> Hỏi AI
                    </Link>
                  </div>
                  {n.summary && (
                    <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {n.summary}
                    </p>
                  )}
                  {(prereqs.length > 0 || rels.length > 0) && (
                    <div className="text-[11px] space-y-1 pt-1" style={{ color: "var(--text-muted)" }}>
                      {prereqs.length > 0 && (
                        <p>
                          <strong style={{ color: "#fde68a" }}>Tiên quyết:</strong>{" "}
                          {prereqs
                            .map((p) => graph.nodes.find((x) => x.id === p.id)?.label)
                            .filter(Boolean)
                            .join(", ")}
                        </p>
                      )}
                      {rels.length > 0 && (
                        <p>
                          <strong style={{ color: "#bae6fd" }}>Liên quan:</strong>{" "}
                          {rels
                            .map((r) => graph.nodes.find((x) => x.id === r.id)?.label)
                            .filter(Boolean)
                            .join(", ")}
                        </p>
                      )}
                    </div>
                  )}
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {(["weak", "learning", "mastered"] as MasteryStatus[]).map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => updateNodeStatus(n.id, s)}
                        className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold cursor-pointer"
                        style={
                          st === s
                            ? {
                                background: STATUS_META[s].bg,
                                color: STATUS_META[s].color,
                                border: `1px solid ${STATUS_META[s].border}`,
                              }
                            : {
                                background: "rgba(8,8,24,0.5)",
                                color: "var(--text-muted)",
                                border: "1px solid var(--border-subtle)",
                              }
                        }
                      >
                        {STATUS_META[s].label}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
        </div>
      ) : (
      <div className={expanded ? "space-y-5" : "grid grid-cols-1 xl:grid-cols-3 gap-5"}>
        {/* Canvas Đồ thị */}
        <div
          className={`${expanded ? "w-full" : "xl:col-span-2"} card-night relative overflow-hidden flex flex-col`}
          style={{ minHeight: Math.min(820, Math.max(560, Math.round(canvasH * 0.82))) }}
        >
          {/* Tiêu đề đồ thị */}
          <div
            className="flex items-center justify-between gap-3 px-5 py-3 flex-shrink-0"
            style={{ borderBottom: "1px solid var(--border-subtle)" }}
          >
            <div className="min-w-0">
              <p className="text-sm font-bold truncate" style={{ color: "var(--text-primary)" }}>
                {graph.title}
              </p>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                {selectedNode
                  ? `Đang lọc mũi tên liên quan tới "${selectedNode.label}" · Nhấn vùng trống để hiện tất cả`
                  : `${graph.nodes.length} khái niệm · ${graph.edges.length} liên kết · Nhấn 1 khung để chỉ hiện mũi tên liên quan`}
              </p>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0">
              {Object.keys(customPositions).length > 0 && (
                <button
                  type="button"
                  onClick={() => setCustomPositions({})}
                  className="px-2.5 py-1 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                  style={{ color: "#fde68a", border: "1px solid rgba(251, 191, 36, 0.4)" }}
                  title="Đưa tất cả các khung về vị trí ban đầu"
                >
                  Đặt lại vị trí
                </button>
              )}
              {selectedId && (
                <button
                  type="button"
                  onClick={() => setSelectedId(null)}
                  className="px-2.5 py-1 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                  style={{ color: "#c4b5fd", border: "1px solid var(--border-default)" }}
                >
                  Hiện tất cả mũi tên
                </button>
              )}
              <button
                type="button"
                onClick={() => setExpanded((v) => !v)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                style={{ color: "var(--text-primary)", border: "1px solid var(--border-default)" }}
                title="Mở rộng hoặc thu gọn chiều rộng đồ thị"
              >
                <Maximize2 size={12} />
                {expanded ? "Thu gọn" : "Mở rộng"}
              </button>
            </div>
          </div>

          {/* Vùng vẽ SVG có nền lưới chấm, chiều cao giãn tự động theo số lượng khái niệm */}
          <div
            className="relative flex-1 select-none touch-none"
            style={{
              backgroundColor: "#09091d",
              backgroundImage:
                "radial-gradient(rgba(167, 139, 250, 0.18) 1px, transparent 1px)",
              backgroundSize: "22px 22px",
            }}
          >
            <svg
              ref={svgRef}
              viewBox={`0 0 ${canvasW} ${canvasH}`}
              className={`w-full ${dragging || draggingNodeId ? "cursor-grabbing" : "cursor-grab"}`}
              style={{ height: Math.min(780, Math.max(540, Math.round(canvasH * 0.85))) }}
              onMouseDown={handleMouseDown}
              onMouseMove={handleMouseMove}
              onMouseUp={handleMouseUp}
              onMouseLeave={handleMouseUp}
            >
              <defs>
                <marker id="arrow-default" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="rgba(167, 139, 250, 0.55)" />
                </marker>
                <marker id="arrow-prereq" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#fbbf24" />
                </marker>
                <marker id="arrow-related" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
                </marker>
                <filter id="glow-selected" x="-30%" y="-30%" width="160%" height="160%">
                  <feGaussianBlur stdDeviation="5" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
                <clipPath id="kg-node-text-clip">
                  <rect x={10} y={4} width={NODE_W - 18} height={NODE_H - 8} rx={6} />
                </clipPath>
              </defs>

              <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
                {/* ─── Các cạnh (Edges): khi đã chọn 1 khung, CHỈ hiện mũi tên liên quan đến khung đó & uốn vòng tránh đè hộp ─── */}
                {graph.edges.map((e, i) => {
                  const s = layout[e.source];
                  const t = layout[e.target];
                  if (!s || !t) return null;

                  const isPrereqEdge =
                    showPrereqs &&
                    selectedId != null &&
                    (e.target === selectedId || (prereqIds.has(e.target) && prereqIds.has(e.source)));
                  const isRelatedEdge =
                    showRelated && selectedId != null && e.source === selectedId;
                  const isHoverEdge = hoveredId === e.source || hoveredId === e.target;

                  // Khi người dùng đã ấn chọn 1 khung: ẨN HOÀN TOÀN mọi mũi tên không liên quan!
                  if (selectedId != null && !isPrereqEdge && !isRelatedEdge) {
                    return null;
                  }

                  const bothVisible =
                    isNodeVisibleByFilter(e.source) && isNodeVisibleByFilter(e.target);

                  // Tính hướng & đường cong tránh đè vào khung nằm giữa
                  const rawDx = t.x - s.x;
                  const rawDy = t.y - s.y;
                  const dist = Math.hypot(rawDx, rawDy) || 1;
                  const sameRowSkip = Math.abs(rawDy) < 12 && Math.abs(rawDx) > CELL_W * 1.15;
                  const sameColSkip = Math.abs(rawDx) < 30 && Math.abs(rawDy) > CELL_H * 1.15;

                  let cx = (s.x + t.x) / 2;
                  let cy = (s.y + t.y) / 2;
                  if (sameRowSkip) {
                    // Vòng cung hẳn lên trên hàng để không đè vào khung ở giữa
                    cy = s.y - NODE_H / 2 - 58;
                  } else if (sameColSkip) {
                    // Vòng cung ra lề trái/phải để không đè vào khung tầng giữa
                    const side = s.x <= canvasW / 2 ? -1 : 1;
                    cx = s.x + side * (NODE_W / 2 + 64);
                  } else {
                    const curve = Math.abs(rawDy) < 12 ? -34 : Math.min(28, dist * 0.08);
                    cx = cx - (rawDy / dist) * curve;
                    cy = cy + (rawDx / dist) * curve;
                  }

                  // Điểm bắt đầu/kết thúc trên đúng mép hình chữ nhật theo hướng tiếp tuyến (s -> ctrl, ctrl -> t)
                  const pStart = rectBorderPoint(s.x, s.y, cx - s.x, cy - s.y, 4);
                  const pEnd = rectBorderPoint(t.x, t.y, cx - t.x, cy - t.y, 9);
                  const sx = pStart.x;
                  const sy = pStart.y;
                  const tx = pEnd.x;
                  const ty = pEnd.y;

                  const isPrereqTypeEdge =
                    !e.relation ||
                    /tiên quyết|nền tảng|dẫn tới|cần|prereq|builds|cơ sở|trước/i.test(e.relation);

                  let stroke = "rgba(167, 139, 250, 0.38)";
                  let strokeWidth = 1.6;
                  let marker: string | undefined = isPrereqTypeEdge ? "url(#arrow-default)" : undefined;
                  let opacity = bothVisible ? 0.88 : 0.14;

                  if (isPrereqEdge) {
                    stroke = "#fbbf24";
                    strokeWidth = 2.6;
                    marker = "url(#arrow-prereq)";
                    opacity = 1;
                  } else if (isRelatedEdge) {
                    stroke = "#38bdf8";
                    strokeWidth = 2.6;
                    marker = isPrereqTypeEdge ? "url(#arrow-related)" : undefined;
                    opacity = 1;
                  } else if (isHoverEdge) {
                    stroke = "#c4b5fd";
                    strokeWidth = 2.2;
                    opacity = 1;
                  }

                  // Chỉ hiện nhãn quan hệ khi đã chọn nút hoặc rê chuột; so le vị trí u=0.42/0.58 để chữ không đè nhau
                  const showEdgeLabel = isPrereqEdge || isRelatedEdge || isHoverEdge;
                  const u = i % 2 === 0 ? 0.44 : 0.56;
                  const inv = 1 - u;
                  const lx = inv * inv * sx + 2 * inv * u * cx + u * u * tx;
                  const ly = inv * inv * sy + 2 * inv * u * cy + u * u * ty;

                  return (
                    <g key={i} style={{ opacity, transition: "opacity 180ms ease" }}>
                      <path
                        d={`M ${sx} ${sy} Q ${cx} ${cy} ${tx} ${ty}`}
                        fill="none"
                        stroke={stroke}
                        strokeWidth={strokeWidth}
                        markerEnd={marker}
                      />
                      {showEdgeLabel && e.relation && (
                        <g transform={`translate(${lx}, ${ly})`}>
                          <rect
                            x={-Math.min(54, e.relation.length * 3.4 + 9)}
                            y={-10}
                            width={Math.min(108, e.relation.length * 6.8 + 18)}
                            height={20}
                            rx={10}
                            fill="#0c0c24"
                            stroke={stroke}
                            strokeWidth={1}
                          />
                          <text
                            y={3}
                            textAnchor="middle"
                            fontSize="9.5"
                            fontWeight="600"
                            fill="#f7f5ff"
                          >
                            {e.relation.length > 15 ? e.relation.slice(0, 14) + "…" : e.relation}
                          </text>
                        </g>
                      )}
                    </g>
                  );
                })}

                {/* ─── Các nút (Nodes) dạng thẻ bo góc rõ chữ, dễ đọc ─── */}
                {Object.values(layout).map(({ x, y, node }) => {
                  const st = statuses[node.id] ?? "learning";
                  const stMeta = STATUS_META[st];
                  const grpMeta = GROUP_META[node.group] ?? GROUP_META.concept;

                  const isSel = selectedId === node.id;
                  const isPrereq = showPrereqs && prereqIds.has(node.id);
                  const isRelated = showRelated && relatedIds.has(node.id);
                  const isRec = recommendation?.node.id === node.id;
                  const isMatch = searchNorm ? matchedIds.has(node.id) : false;
                  const visible = isNodeVisibleByFilter(node.id);

                  let borderCol = stMeta.border;
                  let borderW = 1.6;
                  if (isSel) {
                    borderCol = "#c084fc";
                    borderW = 3;
                  } else if (isPrereq) {
                    borderCol = "#fbbf24";
                    borderW = 2.6;
                  } else if (isRelated) {
                    borderCol = "#38bdf8";
                    borderW = 2.6;
                  } else if (isMatch) {
                    borderCol = "#38bdf8";
                    borderW = 2.6;
                  }

                  const dimmed =
                    !visible ||
                    (selectedId &&
                      (showPrereqs || showRelated) &&
                      !isSel &&
                      !isPrereq &&
                      !isRelated &&
                      !isMatch);

                  const [line1, line2] = splitLabelLines(node.label, 21);

                  return (
                    <g
                      key={node.id}
                      data-kg-node="true"
                      transform={`translate(${x - NODE_W / 2}, ${y - NODE_H / 2})`}
                      onMouseDown={(e) => handleNodeMouseDown(e, node.id)}
                      onClick={() => {
                        if (nodeMovedRef.current) {
                          nodeMovedRef.current = false;
                          return;
                        }
                        setSelectedId(node.id);
                      }}
                      onDoubleClick={() => focusOnNode(node.id)}
                      onMouseEnter={() => setHoveredId(node.id)}
                      onMouseLeave={() => setHoveredId(null)}
                      style={{
                        cursor: draggingNodeId === node.id ? "grabbing" : "grab",
                        opacity: dimmed ? 0.25 : 1,
                        transition: draggingNodeId === node.id ? "none" : "opacity 180ms ease",
                      }}
                      filter={isSel ? "url(#glow-selected)" : undefined}
                    >
                      {/* Thẻ nền nút */}
                      <rect
                        width={NODE_W}
                        height={NODE_H}
                        rx={14}
                        fill={isSel ? "#211c52" : "#121230"}
                        stroke={borderCol}
                        strokeWidth={borderW}
                      />

                      {/* Thanh màu trạng thái bên trái thẻ */}
                      <rect
                        x={0}
                        y={12}
                        width={5}
                        height={NODE_H - 24}
                        rx={2.5}
                        fill={stMeta.color}
                      />

                      {/* Nhãn nhóm + chữ khái niệm cắt gọn trong clipPath để không bao giờ tràn viền */}
                      <g clipPath="url(#kg-node-text-clip)">
                        <text
                          x={14}
                          y={19}
                          fontSize="9.5"
                          fontWeight="700"
                          fill={grpMeta.color}
                        >
                          {grpMeta.label.toUpperCase()}
                        </text>

                        {isRec && (
                          <text
                            x={NODE_W - 10}
                            y={19}
                            textAnchor="end"
                            fontSize="9.5"
                            fontWeight="700"
                            fill="#f0abfc"
                          >
                            ★ Nên học
                          </text>
                        )}
                        {!isRec && isPrereq && (
                          <text
                            x={NODE_W - 10}
                            y={19}
                            textAnchor="end"
                            fontSize="9.5"
                            fontWeight="700"
                            fill="#fbbf24"
                          >
                            Tiên quyết
                          </text>
                        )}
                        {!isRec && isRelated && (
                          <text
                            x={NODE_W - 10}
                            y={19}
                            textAnchor="end"
                            fontSize="9.5"
                            fontWeight="700"
                            fill="#38bdf8"
                          >
                            Liên quan
                          </text>
                        )}

                        <text
                          x={14}
                          y={line2 ? 40 : 46}
                          fontSize="12"
                          fontWeight="700"
                          fill="#f7f5ff"
                        >
                          {line1}
                        </text>
                        {line2 && (
                          <text
                            x={14}
                            y={57}
                            fontSize="11.5"
                            fontWeight="600"
                            fill="#d6d2f0"
                          >
                            {line2}
                          </text>
                        )}
                      </g>
                    </g>
                  );
                })}
              </g>
            </svg>

            {/* Chú thích màu (Legend) góc dưới trái */}
            <div
              className="absolute bottom-3 left-3 flex flex-wrap items-center gap-3 px-3 py-1.5 rounded-xl text-[11px]"
              style={{
                background: "rgba(13, 13, 38, 0.88)",
                border: "1px solid var(--border-default)",
                backdropFilter: "blur(8px)",
                color: "var(--text-secondary)",
              }}
            >
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" /> Đã vững
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-400" /> Đang học / Tiên quyết
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-400" /> Cần ôn
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-sky-400" /> Liên quan
              </span>
            </div>

            {/* Điều khiển Zoom & Pan góc dưới phải */}
            <div
              className="absolute bottom-3 right-3 flex items-center gap-1 p-1 rounded-xl"
              style={{
                background: "rgba(13, 13, 38, 0.9)",
                border: "1px solid var(--border-default)",
                backdropFilter: "blur(8px)",
              }}
            >
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(0.45, Number((z - 0.15).toFixed(2))))}
                title="Thu nhỏ"
                className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
                style={{ color: "var(--text-primary)" }}
              >
                <ZoomOut size={15} />
              </button>
              <span className="text-xs font-semibold px-1.5 min-w-[44px] text-center" style={{ color: "var(--text-secondary)" }}>
                {Math.round(zoom * 100)}%
              </span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(2.2, Number((z + 0.15).toFixed(2))))}
                title="Phóng to"
                className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
                style={{ color: "var(--text-primary)" }}
              >
                <ZoomIn size={15} />
              </button>
              <button
                type="button"
                onClick={resetView}
                title="Đặt lại góc nhìn"
                className="p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
                style={{ color: "#c4b5fd" }}
              >
                <Maximize2 size={14} />
              </button>
            </div>
          </div>
        </div>

        {/* ─── Panel Chi tiết khái niệm (Node Details) ─── */}
        <div className="card-night p-5 flex flex-col justify-between gap-4">
          {selectedNode ? (
            <>
              <div className="space-y-4">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className="px-2.5 py-0.5 rounded-full text-[11px] font-bold"
                      style={{
                        background: (GROUP_META[selectedNode.group] ?? GROUP_META.concept).bg,
                        color: (GROUP_META[selectedNode.group] ?? GROUP_META.concept).color,
                      }}
                    >
                      {(GROUP_META[selectedNode.group] ?? GROUP_META.concept).label}
                    </span>
                    <button
                      type="button"
                      onClick={() => focusOnNode(selectedNode.id)}
                      className="text-[11px] font-semibold hover:underline cursor-pointer"
                      style={{ color: "#c4b5fd" }}
                    >
                      Căn giữa nút
                    </button>
                  </div>

                  <h3 className="text-lg font-bold leading-snug" style={{ color: "var(--text-primary)" }}>
                    {selectedNode.label}
                  </h3>
                  <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                    {selectedNode.summary || "Chưa có mô tả chi tiết cho khái niệm này."}
                  </p>
                  {bktByNodeId[selectedNode.id] && (
                    <div
                      className="p-2.5 rounded-xl text-xs space-y-1"
                      style={{
                        background: "rgba(139, 92, 246, 0.12)",
                        border: "1px solid rgba(139, 92, 246, 0.28)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold" style={{ color: "#c4b5fd" }}>
                          Ước lượng BKT: {bktByNodeId[selectedNode.id].mastery_label}
                        </span>
                        <span className="font-bold" style={{ color: "var(--text-primary)" }}>
                          ~{Math.round(bktByNodeId[selectedNode.id].p_known_estimate * 100)}% ({bktByNodeId[selectedNode.id].attempts} lần)
                        </span>
                      </div>
                      <p className="text-[11px] leading-snug" style={{ color: "#cbd5e1" }}>
                        {bktDisclaimer ||
                          "Giá trị ước lượng từ tham số khởi đầu BKT, chưa hiệu chỉnh theo dữ liệu thật."}
                      </p>
                    </div>
                  )}
                </div>

                {/* Chỉnh mức độ nắm vững của khái niệm */}
                <div className="space-y-2">
                  <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                    Mức độ nắm vững của bạn
                  </p>
                  <div className="grid grid-cols-3 gap-1.5">
                    {(["weak", "learning", "mastered"] as MasteryStatus[]).map((st) => {
                      const meta = STATUS_META[st];
                      const active = (statuses[selectedNode.id] ?? "learning") === st;
                      return (
                        <button
                          key={st}
                          type="button"
                          onClick={() => updateNodeStatus(selectedNode.id, st)}
                          className="px-2 py-2 rounded-xl text-xs font-semibold transition cursor-pointer"
                          style={
                            active
                              ? {
                                  background: meta.bg,
                                  border: `1.5px solid ${meta.border}`,
                                  color: meta.color,
                                }
                              : {
                                  background: "rgba(8, 8, 24, 0.55)",
                                  border: "1px solid var(--border-subtle)",
                                  color: "var(--text-secondary)",
                                }
                          }
                        >
                          {meta.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Kiến thức tiên quyết (Prerequisites) */}
                <div className="space-y-2">
                  <p
                    className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider"
                    style={{ color: "#fde68a" }}
                  >
                    <Layers size={12} />
                    Kiến thức tiên quyết ({(prereqMap[selectedNode.id] || []).length})
                  </p>
                  {(prereqMap[selectedNode.id] || []).length === 0 ? (
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                      Đây là khái niệm nền tảng, không yêu cầu kiến thức tiên quyết trước đó.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {(prereqMap[selectedNode.id] || []).map((item) => {
                        const target = graph.nodes.find((n) => n.id === item.id);
                        if (!target) return null;
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => focusOnNode(target.id)}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium hover:opacity-90 cursor-pointer"
                            style={{
                              background: "rgba(245, 158, 11, 0.14)",
                              border: "1px solid rgba(251, 191, 36, 0.4)",
                              color: "#fef3c7",
                            }}
                          >
                            <span>{target.label}</span>
                            {item.relation && (
                              <span className="text-[10px] opacity-75">({item.relation})</span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Kiến thức liên quan / mở rộng (Related Concepts) */}
                <div className="space-y-2">
                  <p
                    className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider"
                    style={{ color: "#bae6fd" }}
                  >
                    <GitBranch size={12} />
                    Kiến thức liên quan ({(relatedMap[selectedNode.id] || []).length})
                  </p>
                  {(relatedMap[selectedNode.id] || []).length === 0 ? (
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                      Chưa có khái niệm mở rộng đi ra từ nút này.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {(relatedMap[selectedNode.id] || []).map((item) => {
                        const target = graph.nodes.find((n) => n.id === item.id);
                        if (!target) return null;
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => focusOnNode(target.id)}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium hover:opacity-90 cursor-pointer"
                            style={{
                              background: "rgba(56, 189, 248, 0.14)",
                              border: "1px solid rgba(56, 189, 248, 0.4)",
                              color: "#e0f2fe",
                            }}
                          >
                            <span>{target.label}</span>
                            {item.relation && (
                              <span className="text-[10px] opacity-75">({item.relation})</span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* Hành động học nhanh */}
              <div
                className="pt-3 flex items-center gap-2"
                style={{ borderTop: "1px solid var(--border-subtle)" }}
              >
                <Link
                  href={`/chat/${chatId}?prompt=${encodeURIComponent(
                    `Hãy giảng chi tiết từng bước về khái niệm "${selectedNode.label}" trong tài liệu, kèm công thức LaTeX và ví dụ minh họa.`
                  )}`}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold text-white transition hover:opacity-90"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <MessageSquare size={13} />
                  Hỏi Moon AI
                </Link>
                <Link
                  href={`/chat/${chatId}/quiz`}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold transition hover:bg-white/10"
                  style={{ color: "var(--text-primary)", border: "1px solid var(--border-default)" }}
                >
                  <Sparkles size={13} style={{ color: "#c4b5fd" }} />
                  Luyện Quiz
                </Link>
              </div>
            </>
          ) : (
            <div className="my-auto text-center space-y-2 py-8">
              <Compass size={28} className="mx-auto" style={{ color: "#c4b5fd" }} />
              <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                Chọn một khái niệm trên đồ thị
              </p>
              <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                Nhấn vào bất kỳ thẻ khái niệm nào để xem chi tiết, kiến thức tiên quyết, liên quan và cập nhật mức độ nắm vững.
              </p>
            </div>
          )}
        </div>
      </div>
      )}
    </div>
  );
}
