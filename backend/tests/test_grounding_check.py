"""Unit tests cho Bước 4 — Kiểm tra bám nguồn nhẹ (không thêm LLM, sau cờ SELF_RAG_GROUNDING_CHECK)."""

from __future__ import annotations

from unittest.mock import patch

from app.ai import grounding_check
from app.ai.grounding_check import (
    GROUNDING_WARNING_MESSAGE,
    check_answer_grounding,
    safe_check_grounding,
)


def test_grounding_check_passes_for_grounded_vietnamese_and_ocr_chunks():
    """Câu trả lời tiếng Việt có dấu khớp với chunk OCR thiếu dấu không bị báo nhầm."""
    chunks = [
        "[OCR-scan p.30] Su khac biet Bagging vs Boosting: Bagging (Random Forest) huan luyen cac cay song song tren mau bootstrap de giam Variance; Boosting huan luyen tuan tu tap trung vao mau sai de giam Bias.",
        "Gradient Descent cập nhật tham số theo công thức $\\theta_{t+1} = \\theta_t - \\eta \\nabla_\\theta L(\\theta_t)$.",
    ]
    answer = (
        "Theo tài liệu, Bagging như Random Forest huấn luyện các cây quyết định song song trên các mẫu bootstrap nhằm giảm Variance. "
        "Ngược lại, Boosting huấn luyện các mô hình tuần tự, tập trung vào các mẫu dự đoán sai trước đó để giảm Bias. "
        "Ngoài ra, thuật toán Gradient Descent cập nhật tham số theo công thức $\\theta_{t+1} = \\theta_t - \\eta \\nabla_\\theta L(\\theta_t)$."
    )
    res = check_answer_grounding(
        query="Phân biệt Bagging và Boosting cùng công thức Gradient Descent?",
        answer=answer,
        chunks=chunks,
        allow_external=False,
    )
    assert res["checked"] is True
    assert res["has_unsupported_claims"] is False
    assert res["message"] is None


def test_grounding_check_flags_external_pretraining_leak_and_latex():
    """Phát hiện câu trả lời dùng kiến thức sẵn có (Shannon Entropy / công thức ngoài tài liệu)."""
    chunks = [
        "Gradient Descent cập nhật tham số theo công thức $\\theta_{t+1} = \\theta_t - \\eta \\nabla_\\theta L(\\theta_t)$.",
        "Hàm mất mát MSE đo trung bình bình phương sai số giữa giá trị dự đoán và giá trị thực tế.",
    ]
    leaked_answer = (
        "Shannon Entropy của phân phối xác suất rời rạc $X$ được tính bằng công thức $H(X) = -\\sum_i p(x_i) \\log_2 p(x_i)$. "
        "Đơn vị đo của đại lượng này là bit khi dùng cơ số logarit 2, thể hiện lượng thông tin trung bình cần thiết để mã hóa một biến cố."
    )
    res = check_answer_grounding(
        query="Viết công thức Shannon Entropy và giải thích đơn vị bit?",
        answer=leaked_answer,
        chunks=chunks,
        allow_external=False,
    )
    assert res["checked"] is True
    assert res["has_unsupported_claims"] is True
    assert res["message"] == GROUNDING_WARNING_MESSAGE
    assert len(res["unsupported_claims"]) >= 1


def test_grounding_check_respects_allow_external_short_and_abstention():
    """Tắt cảnh báo khi allow_external=True, câu trả lời ngắn xã giao hoặc đã từ chối bịa."""
    chunks = ["Nội dung về Gradient Descent và Learning Rate."]
    long_leak = (
        "Định lý CAP khẳng định hệ phân tán chỉ đạt tối đa hai trong ba tính chất Consistency, Availability và Partition Tolerance."
    )

    res_ext = check_answer_grounding(
        query="Định lý CAP phát biểu điều gì?",
        answer=long_leak,
        chunks=chunks,
        allow_external=True,
    )
    assert res_ext["checked"] is False
    assert res_ext["has_unsupported_claims"] is False

    res_short = check_answer_grounding(
        query="Chào bạn",
        answer="Chào bạn, mình có thể giúp gì hôm nay?",
        chunks=chunks,
        allow_external=False,
    )
    assert res_short["checked"] is False

    res_abstain = check_answer_grounding(
        query="Định lý CAP là gì?",
        answer="Tài liệu trong phạm vi đã chọn không đề cập đến nội dung này. Vui lòng bổ sung tài liệu liên quan để tôi hỗ trợ chính xác hơn.",
        chunks=chunks,
        allow_external=False,
    )
    assert res_abstain["checked"] is False


def test_grounding_check_fault_tolerance_and_user_isolation():
    """Lỗi có chủ đích trong checker không làm hỏng lượt chat; dữ liệu hai user hoàn toàn tách biệt."""
    # 1. Fault-tolerance fallback
    with patch.object(grounding_check, "check_answer_grounding", side_effect=RuntimeError("boom")):
        out = safe_check_grounding(
            query="Giải thích thuật toán Raft",
            answer="Thuật toán Raft chia nút thành Leader, Follower và Candidate theo từng term bầu chọn." * 2,
            chunks=["Chunk về TCP handshake."],
            allow_external=False,
        )
        assert out is None

    # 2. Cô lập hai user: chunk riêng của User B (chứa Raft) không bao giờ rò sang lượt kiểm tra của User A
    user_a_chunks = ["ACID gồm Atomicity, Consistency, Isolation và Durability được bảo vệ bởi WAL."]
    user_b_chunks = ["Thuật toán đồng thuận Raft gồm 3 vai trò Leader, Follower, Candidate và bầu chọn theo Term với Quorum."]
    raft_answer = (
        "Thuật toán đồng thuận Raft chia mỗi nút thành ba vai trò là Leader, Follower và Candidate. "
        "Quá trình bầu chọn Leader diễn ra theo từng nhiệm kỳ Term và yêu cầu đạt đủ số phiếu Quorum đa số."
    )

    res_user_a = safe_check_grounding("Thuật toán Raft hoạt động ra sao?", raft_answer, user_a_chunks, allow_external=False)
    res_user_b = safe_check_grounding("Thuật toán Raft hoạt động ra sao?", raft_answer, user_b_chunks, allow_external=False)

    assert res_user_a is not None and res_user_a["has_unsupported_claims"] is True
    assert res_user_b is not None and res_user_b["has_unsupported_claims"] is False
