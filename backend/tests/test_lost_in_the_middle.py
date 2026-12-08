"""Unit tests cho Giai đoạn 1: Lost in the Middle (`reorder_lost_in_the_middle`)."""

import pytest

from app.ai.retrieval import reorder_lost_in_the_middle


@pytest.mark.parametrize(
    "inp,expected",
    [
        ([], []),
        ([1], [1]),
        ([1, 2], [1, 2]),
        ([1, 2, 3], [1, 3, 2]),
        ([1, 2, 3, 4], [1, 3, 4, 2]),
        ([1, 2, 3, 4, 5], [1, 3, 5, 4, 2]),
        ([1, 2, 3, 4, 5, 6], [1, 3, 5, 6, 4, 2]),
        ([1, 2, 3, 4, 5, 6, 7, 8], [1, 3, 5, 7, 8, 6, 4, 2]),
    ],
)
def test_reorder_lost_in_the_middle_exact_order(inp, expected):
    original_copy = list(inp)
    result = reorder_lost_in_the_middle(inp)
    assert result == expected
    # Không làm thay đổi danh sách gốc (pure function)
    assert inp == original_copy
    # Giữ nguyên tập phần tử, không trùng lặp, không mất phần tử
    assert len(result) == len(inp)
    assert set(result) == set(inp)


def test_reorder_preserves_dicts_and_keeps_rank1_first_rank2_last():
    ranked = [
        {"document_id": "d1", "chunk_index": i, "score": round(1.0 - i * 0.1, 2)}
        for i in range(6)
    ]
    reordered = reorder_lost_in_the_middle(ranked)

    # Danh sách gốc (dùng cho SourceOut) không bị đổi thứ tự hay điểm số
    assert [x["chunk_index"] for x in ranked] == [0, 1, 2, 3, 4, 5]
    assert [x["score"] for x in ranked] == [1.0, 0.9, 0.8, 0.7, 0.6, 0.5]

    # Prompt order: hạng 1 ở đầu (0), hạng 2 ở cuối (1), yếu nhất ở giữa (4, 5)
    assert reordered[0]["chunk_index"] == 0
    assert reordered[-1]["chunk_index"] == 1
    assert [x["chunk_index"] for x in reordered] == [0, 2, 4, 5, 3, 1]
