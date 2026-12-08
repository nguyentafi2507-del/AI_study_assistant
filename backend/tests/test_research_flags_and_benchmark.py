"""Tests cho Giai đoạn 0: hệ thống cờ cấu hình nghiên cứu & bộ benchmark baseline."""

import json
import sys
from pathlib import Path

import pytest

from app.config import Settings, settings

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BENCHMARKS_DIR = ROOT_DIR / "benchmarks"
if str(BENCHMARKS_DIR) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS_DIR))

import run_benchmark as bench  # noqa: E402


def test_research_feature_flags_default_off():
    """Mọi feature flag phải mặc định TẮT (giữ nguyên hành vi hiện tại)."""
    fresh = Settings(_env_file=None)
    assert fresh.RAG_CONTEXT_REORDER is False
    assert fresh.RAG_CONTEXT_TOP_K == 8
    assert fresh.BKT_ENABLED is False
    assert fresh.RERANKER_MODE == "rule"
    assert fresh.SELF_RAG_RELEVANCE_GRADING is False
    assert fresh.SELF_RAG_GROUNDING_CHECK is False

    # Instance global cũng có đủ thuộc tính
    assert hasattr(settings, "RAG_CONTEXT_REORDER")
    assert hasattr(settings, "RAG_CONTEXT_TOP_K")
    assert hasattr(settings, "BKT_ENABLED")
    assert hasattr(settings, "RERANKER_MODE")
    assert hasattr(settings, "SELF_RAG_RELEVANCE_GRADING")
    assert hasattr(settings, "SELF_RAG_GROUNDING_CHECK")


def test_benchmark_dataset_integrity():
    dataset_path = BENCHMARKS_DIR / "dataset.json"
    assert dataset_path.exists()
    data = json.loads(dataset_path.read_text(encoding="utf-8"))

    workspaces = data["workspaces"]
    questions = data["questions"]
    total_chunks = sum(len(doc["chunks"]) for ws in workspaces for doc in ws["documents"])
    assert len(workspaces) == 3
    assert 150 <= total_chunks <= 300
    assert 30 <= len(questions) <= 50

    answerable = [q for q in questions if q["answerable"]]
    unanswerable = [q for q in questions if not q["answerable"]]
    latex_qs = [q for q in questions if q.get("has_latex")]
    assert len(answerable) >= 24
    assert len(unanswerable) >= 4
    assert len(latex_qs) >= 10

    # Kiểm tra mỗi câu answerable trỏ tới đúng workspace + document + page có thật
    ws_doc_pages = {}
    for ws in workspaces:
        pages_by_doc = {}
        for doc in ws["documents"]:
            pages_by_doc[doc["key"]] = {ch["page"] for ch in doc["chunks"]}
        ws_doc_pages[ws["id"]] = pages_by_doc

    for q in answerable:
        pages_by_doc = ws_doc_pages[q["workspace_id"]]
        assert q["expected_document_key"] in pages_by_doc
        assert q["expected_page"] in pages_by_doc[q["expected_document_key"]]


@pytest.mark.asyncio
async def test_benchmark_runner_and_baseline_file():
    baseline_path = BENCHMARKS_DIR / "baseline.json"
    assert baseline_path.exists()
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    assert baseline["flags"]["RAG_CONTEXT_REORDER"] is False
    assert baseline["flags"]["BKT_ENABLED"] is False
    assert baseline["flags"]["RERANKER_MODE"] == "rule"
    assert baseline["flags"]["SELF_RAG_RELEVANCE_GRADING"] is False
    assert baseline["flags"]["SELF_RAG_GROUNDING_CHECK"] is False

    res = await bench.run_benchmark(
        dataset_path=BENCHMARKS_DIR / "dataset.json",
        flag_overrides={"RAG_CONTEXT_TOP_K": 5},
        live=False,
    )
    assert res["flags"]["RAG_CONTEXT_TOP_K"] == 5
    m = res["metrics"]
    for key in (
        "hit_at_k",
        "recall_at_k",
        "mrr",
        "answer_accuracy",
        "grounding_rate",
        "unanswerable_abstention_rate",
        "retrieval_p50_ms",
        "retrieval_p95_ms",
        "generation_p50_ms",
        "generation_p95_ms",
        "avg_llm_calls_per_turn",
    ):
        assert key in m
    md = bench.format_markdown_report(res, baseline=baseline)
    assert "So với Baseline" in md
