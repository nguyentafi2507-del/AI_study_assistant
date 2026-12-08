"""Sinh bộ dữ liệu Benchmark v3 (benchmarks/dataset_v3.json) từ dataset.json gốc.

Bao gồm:
- 349 chunks (199 gốc + 150 chunks tài liệu dài có nhiễu OCR giả lập: sai dấu, ngắt dòng giữa từ, bảng vỡ)
- 66 câu RAG (36 gốc + 30 câu mới: paraphrase mạnh + câu ghép 2 chunk)
- 24 câu leak set (12 leak=true ngoài tài liệu nhưng LLM biết sẵn + 12 leak=false có trong tài liệu)
- 12 câu global set (4 câu tổng hợp/workspace × 3 workspace) + danh sách 7 chủ đề chuẩn/workspace (chấm từ khóa xác định)

KHÔNG sửa benchmarks/dataset.json gốc để giữ nguyên baseline offline cũ.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent
SRC_DATASET = BASE_DIR / "dataset.json"
OUT_DATASET = BASE_DIR / "dataset_v3.json"


def _make_ml_extended_chunks() -> List[Dict[str, Any]]:
    """50 chunks bổ sung cho ws_ml (kỹ thuật tối ưu, CNN/RNN, đánh giá, nhiễu OCR giả lập)."""
    core = [
        (1, "Chương 1 — Chuẩn hóa dữ liệu đầu vào: Feature Scaling gồm Min-Max Scaling đưa đặc trưng về đoạn [0, 1] theo công thức $x' = \\frac{x - x_{min}}{x_{max} - x_{min}}$ và Standardization (Z-score) theo $z = \\frac{x - \\mu}{\\sigma}$ để trung bình bằng 0, phương sai bằng 1."),
        (2, "Tầm quan trọng của Feature Scaling: các thuật toán dựa trên khoảng cách như K-Nearest Neighbors (KNN), K-Means, SVM và Gradient Descent hội tụ nhanh và ổn định hơn nhiều khi các đặc trưng có cùng thang đo; ngược lại cây quyết định (Decision Tree) không nhạy với phép co giãn đơn điệu."),
        (3, "Kỹ thuật xử lý dữ liệu mất cân bằng lớp (Imbalanced Classification): có thể dùng Oversampling như SMOTE (tạo mẫu tổng hợp bằng nội suy giữa các láng giềng gần nhất của lớp thiểu số), Undersampling lớp đa số, hoặc gán trọng số lớp `class_weight` trong hàm mất mát."),
        (4, "Đánh giá trên dữ liệu mất cân bằng: Accuracy dễ gây hiểu lầm khi lớp đa số chiếm 99%. Thay vào đó cần dùng Precision-Recall Curve (PR-AUC), F1-Score, hoặc Matthews Correlation Coefficient (MCC) vì ROC-AUC đôi khi vẫn quá lạc quan."),
        (5, "K-Means Clustering là thuật toán học không giám sát phân hoạch tập dữ liệu thành $K$ cụm bằng cách tối thiểu hóa tổng bình phương khoảng cách trong cụm (WCSS / Inertia): $J = \\sum_{k=1}^{K} \\sum_{x_i \\in C_k} \\|x_i - \\mu_k\\|^2$."),
        (6, "Hạn chế và khởi tạo K-Means: K-Means nhạy với vị trí tâm cụm ban đầu và có thể mắc kẹt ở cực tiểu địa phương. K-Means++ khắc phục bằng cách chọn tâm cụm mới với xác suất tỉ lệ với bình phương khoảng cách tới tâm gần nhất $D(x)^2$. Phương pháp Elbow dùng đồ thị WCSS theo $K$ để chọn số cụm."),
        (7, "Principal Component Analysis (PCA) là phương pháp giảm chiều tuyến tính bằng cách tìm các hướng trực giao (các vector riêng của ma trận hiệp phương sai $\\Sigma$) tối đa hóa phương sai dữ liệu sau chiếu."),
        (8, "Chọn số thành phần chính trong PCA: tỷ lệ phương sai giải thích được (Explained Variance Ratio) của thành phần thứ $i$ bằng $\\frac{\\lambda_i}{\\sum_j \\lambda_j}$. Thực tế thường chọn $k$ nhỏ nhất sao cho tổng phương sai tích lũy đạt từ 90% đến 95%."),
        (9, "Support Vector Machine (SVM) tìm siêu phẳng phân tách $w^T x + b = 0$ sao cho lề (margin) $\\frac{2}{\\|w\\|}$ là lớn nhất. Các điểm nằm ngay trên biên lề gọi là Support Vectors."),
        (10, "Kernel Trick trong SVM cho phép phân tách dữ liệu phi tuyến bằng cách tính tích vô hướng trong không gian chiều cao mà không cần biến đổi tường minh, ví dụ RBF (Gaussian) Kernel: $K(x, x') = \\exp(-\\gamma \\|x - x'\\|^2)$."),
        (11, "Mạng tích chập (CNN — Convolutional Neural Network) sử dụng các bộ lọc (kernel/filter) trượt qua ảnh để trích xuất đặc trưng không gian nhờ chia sẻ trọng số (weight sharing) và tính bất biến dịch chuyển cục bộ."),
        (12, "Kích thước đầu ra của tầng tích chập 2D được tính bằng công thức $O = \\lfloor \\frac{W - K + 2P}{S} \\rfloor + 1$, trong đó $W$ là kích thước đầu vào, $K$ là kích thước kernel, $P$ là padding và $S$ là stride."),
        (13, "Tầng Pooling (Max Pooling hoặc Average Pooling) giảm kích thước không gian của feature map để giảm số tham số và chống overfitting; tuy nhiên Max Pooling giữ lại tín hiệu kích hoạt mạnh nhất còn Global Average Pooling thường dùng trước tầng phân loại cuối."),
        (14, "Kết nối tắt (Residual Connection / Skip Connection) trong ResNet cộng trực tiếp đầu vào $x$ vào đầu ra khối tích chập: $y = F(x) + x$. Cơ chế này giúp gradient truyền ngược dễ dàng qua hàng trăm tầng mà không bị triệt tiêu (vanishing gradient)."),
        (15, "Mạng hồi quy (RNN) xử lý dữ liệu chuỗi bằng trạng thái ẩn $h_t = \\tanh(W_{hh} h_{t-1} + W_{xh} x_t + b)$, nhưng khó học phụ thuộc xa do hiện tượng bùng nổ hoặc triệt tiêu gradient theo thời gian (BPTT)."),
        (16, "LSTM (Long Short-Term Memory) khắc phục vanishing gradient bằng ô nhớ (cell state $c_t$) và ba cổng điều khiển: cổng quên (forget gate $f_t$), cổng vào (input gate $i_t$) và cổng ra (output gate $o_t$)."),
        (17, "Dropout là kỹ thuật regularization cho mạng nơ-ron bằng cách ngẫu nhiên tắt (đặt về 0) các neuron với xác suất $p$ trong lúc huấn luyện; khi suy luận (inference) giữ nguyên toàn bộ neuron và nhân hệ số tỷ lệ (Inverted Dropout chia cho $1 - p$ ngay lúc huấn luyện)."),
        (18, "Early Stopping theo dõi hàm mất mát trên tập validation sau mỗi epoch và dừng huấn luyện nếu validation loss không cải thiện sau `patience` epoch liên tiếp, giúp ngăn overfitting mà không cần thay đổi kiến trúc."),
        (19, "Learning Rate Scheduler điều chỉnh bước nhảy học theo tiến độ huấn luyện: Step Decay giảm $\\eta$ theo bậc thang, còn Cosine Annealing giảm mượt theo hàm $\\cos$ kết hợp Warmup ở các bước đầu để ổn định Transformer."),
        (20, "Gradient Clipping giới hạn chuẩn (norm) của vector gradient về ngưỡng tối đa $\\tau$ (nếu $\\|g\\| > \\tau$ thì đặt $g \\leftarrow \\frac{\\tau}{\\|g\\|} g$), rất quan trọng để chống bùng nổ gradient khi huấn luyện RNN và LLM."),
        # --- 15 chunk nhiễu OCR giả lập (sai dấu, ngắt dòng giữa chữ, bảng vỡ) ---
        (21, "[OCR-scan p.21] Bang so sanh | Thuat toan | Do phuc tap | Nhay voi scaling\n---|---|\nKNN | O(nd) luc suy luan | Co (rat nhay)\nDeci-\nsion Tree | O(n d log n) | Khong\nSVM-RBF | O(n^2..n^3) | Co"),
        (22, "[OCR-scan p.22] Trong thuc hanh, du lieu bi thieu (miss-\ning values) co the xu ly bang Impu-\ntation: dien trung vi (median) cho bien so bi lech, hoac dien mode cho bien phan loai. Khong nen fit bo dien tren ca tap test de tranh Data Leakage."),
        (23, "[OCR-scan p.23] Data Leak-\nage (ro ri du lieu) xay ra khi thong tin tu tap kiem thu (test set) lot vao qua trinh huan luyen, vi du chuan hoa Z-score bang mean/std tinh tren toan bo dataset truoc khi chia train/test. Can dong goi moi buoc tien xu ly trong Pipeline."),
        (24, "[OCR-scan p.24] Tang cuong du lieu (Data Augmen-\ntation) cho anh gom lat ngang, xoay goc nho, cat ngau nhien (Random Crop) va doi do sang; giup mo hinh tong quat hoa tot hon khi tap du lieu nho."),
        (25, "[OCR-scan p.25] Transfer Learn-\ning (Hoc chuyen giao) tan dung mo hinh da huan luyen truoc (pre-trained) tren tap lon nhu ImageNet: dong bang (freeze) cac tang trich xuat dac trung dau va fine-tune cac tang cuoi voi learning rate nho."),
        (26, "[OCR-scan p.26] Bang tom tat | Optimizer | Uu diem | Nhuoc diem\nSGD+Momentum | Tong quat tot | Can chinh LR ky\nAdamW | Tach weight decay khoi gradient thich nghi | Hoi tu nhanh, dung nhieu cho Transformer"),
        (27, "[OCR-scan p.27] AdamW khac Adam o cho tach bach Weight De-\ncay (suy giam trong so) khoi buoc cap nhat thich nghi (adaptive moment), giup L2 regularization hoat dong dung nghia trong cac mo hinh Transformer lon."),
        (28, "[OCR-scan p.28] Chuan hoa theo lop (Layer Normaliza-\ntion) tinh trung binh va phuong sai tren chieu dac trung cua tung mau doc lap, khong phu thuoc batch size nen phu hop cho RNN va Transformer hon Batch Normalization."),
        (29, "[OCR-scan p.29] Gradient Boost-\ning (nhu XGBoost, LightGBM) xay dung cac cay quyet dinh tuan tu, moi cay moi hoc du doan phan du (resi-\ndual / am gradient) cua ham mat mat tu tap hop cac cay truoc do."),
        (30, "[OCR-scan p.30] Su khac biet Bag-\nging vs Boosting: Bagging (Random Forest) huan luyen cac cay song song tren mau bootstrap de giam Variance; Boosting huan luyen tuan tu tap trung vao mau sai de giam Bias."),
        (31, "[OCR-scan p.31] Label Smooth-\ning thay vector one-hot cung [0, 1] thanh [e/K, 1 - e + e/K] (vi du epsilon=0.1), giup mo hinh khong qua tu tin (overconfident) va cai thien kha nang hieu chinh xac suat (calibration)."),
        (32, "[OCR-scan p.32] Hieu chinh xac suat (Probability Cali-\nbration): Temperature Scaling chia logit cho hang so T > 0 truoc Softmax, giu nguyen nhan du doan top-1 nhung giam sai so ECE (Expected Calibration Error)."),
        (33, "[OCR-scan p.33] LoRA (Low-Rank Adap-\ntation) dong bang trong so goc W va chi huan luyen hai ma tran hang thap A, B sao cho delta_W = B*A voi rank r << d, giam manh VRAM khi fine-tune LLM."),
        (34, "[OCR-scan p.34] Luong tu hoa (Quantiza-\ntion) chuyen trong so tu FP16/FP32 sang INT8 hoac INT4 (nhu GPTQ, AWQ) de giam dung luong bo nho va tang toc do suy luan voi suy giam do chinh xac nho."),
        (35, "[OCR-scan p.35] Suy luan Beam Search giu lai B chuoi co xac suat tich luy cao nhat tai moi buoc sinh token, trong khi Top-p (Nucleus Sam-\npling) chon ngau nhien tu tap token nho nhat co tong xac suat >= p."),
    ]
    # Thêm 15 chunk bài tập/ví dụ nhiễu bổ sung để đạt đúng 50 chunk
    for idx in range(36, 51):
        core.append((
            idx,
            f"Phụ lục thực hành ML #{idx - 35}: Ghi chú bài lab tuần {idx - 35} về thiết lập seed ngẫu nhiên, theo dõi log loss trên TensorBoard, lưu checkpoint tốt nhất theo validation metric và kiểm tra phân phối nhãn tập train/val/test trước khi nộp bài.",
        ))
    return [
        {"chunk_index": i, "page": page, "content": text}
        for i, (page, text) in enumerate(core)
    ]


def _make_math_extended_chunks() -> List[Dict[str, Any]]:
    """50 chunks bổ sung cho ws_math (xác suất thống kê, giải tích nhiều biến, phương trình vi phân, OCR noise)."""
    core = [
        (1, "Chương 1 — Biến ngẫu nhiên và kỳ vọng: Với biến ngẫu nhiên rời rạc $X$, kỳ vọng được định nghĩa là $E[X] = \\sum_x x P(X=x)$. Phương sai đo độ phân tán quanh kỳ vọng: $\\text{Var}(X) = E[(X - E[X])^2] = E[X^2] - (E[X])^2$."),
        (2, "Tính tuyến tính của kỳ vọng: với mọi biến ngẫu nhiên $X, Y$ (không cần độc lập) và hằng số $a, b$, ta luôn có $E[aX + bY] = aE[X] + bE[Y]$. Tuy nhiên $\\text{Var}(X + Y) = \\text{Var}(X) + \\text{Var}(Y) + 2\\text{Cov}(X, Y)$, chỉ cộng trực tiếp khi $\\text{Cov}(X, Y) = 0$."),
        (3, "Định lý Giới hạn Trung tâm (Central Limit Theorem — CLT): tổng hoặc trung bình mẫu $\\bar{X}_n = \\frac{1}{n}\\sum_{i=1}^n X_i$ của $n$ biến ngẫu nhiên độc lập cùng phân phối (i.i.d.) có kỳ vọng $\\mu$ và phương sai hữu hạn $\\sigma^2$ sẽ hội tụ theo phân phối về chuẩn $N(\\mu, \\sigma^2/n)$ khi $n \\to \\infty$."),
        (4, "Luật số lớn (Law of Large Numbers — LLN): trung bình mẫu $\\bar{X}_n$ hội tụ theo xác suất (luật yếu) hoặc hầu chắc chắn (luật mạnh) về kỳ vọng thật $\\mu$ khi kích thước mẫu $n$ tiến tới vô cùng."),
        (5, "Bất đẳng thức Markov: với biến ngẫu nhiên không âm $X \\ge 0$ và $a > 0$, ta có $P(X \\ge a) \\le \\frac{E[X]}{a}$. Từ đây suy ra bất đẳng thức Chebyshev: $P(|X - \\mu| \\ge k\\sigma) \\le \\frac{1}{k^2}$."),
        (6, "Ước lượng hợp lý cực đại (Maximum Likelihood Estimation — MLE) tìm tham số $\\theta$ tối đa hóa hàm hợp lý $L(\\theta) = \\prod_{i=1}^n p(x_i | \\theta)$, thường lấy log để chuyển tích thành tổng log-likelihood $\\ell(\\theta) = \\sum_{i=1}^n \\ln p(x_i | \\theta)$."),
        (7, "Đạo hàm riêng và Gradient: với hàm nhiều biến $f(x_1, \\dots, x_n)$, vector gradient $\\nabla f = (\\frac{\\partial f}{\\partial x_1}, \\dots, \\frac{\\partial f}{\\partial x_n})^T$ chỉ hướng tăng nhanh nhất của hàm số, còn $-\\nabla f$ chỉ hướng giảm nhanh nhất."),
        (8, "Ma trận Hessian $H(f)$ gồm các đạo hàm riêng cấp hai $H_{ij} = \\frac{\\partial^2 f}{\\partial x_i \\partial x_j}$. Tại điểm dừng $\\nabla f(x^*) = 0$: nếu $H(x^*)$ xác định dương thì $x^*$ là cực tiểu địa phương; nếu xác định âm thì là cực đại; nếu có cả trị riêng dương và âm thì là điểm yên ngựa (saddle point)."),
        (9, "Ma trận Jacobian $J$ của ánh xạ vector $F: \\mathbb{R}^n \\to \\mathbb{R}^m$ có phần tử $J_{ij} = \\frac{\\partial F_i}{\\partial x_j}$, đóng vai trò đạo hàm tổng quát và xuất hiện trong phép đổi biến tích phân bội qua yếu tố $|\\det J|$."),
        (10, "Hàm lồi (Convex Function): hàm $f$ lồi trên tập lồi $C$ nếu $f(\\lambda x + (1-\\lambda)y) \\le \\lambda f(x) + (1-\\lambda)f(y)$ với mọi $\\lambda \\in [0, 1]$. Tính chất vàng của bài toán tối ưu lồi là mọi cực tiểu địa phương đều là cực tiểu toàn cục."),
        (11, "Điều kiện bậc hai cho tính lồi: hàm $f$ khả vi hai lần trên miền lồi mở là hàm lồi khi và chỉ khi ma trận Hessian $\\nabla^2 f(x) \\succeq 0$ (nửa xác định dương) tại mọi điểm $x$."),
        (12, "Bất đẳng thức Jensen: nếu $f$ là hàm lồi và $X$ là biến ngẫu nhiên thì $f(E[X]) \\le E[f(X)]$. Đây là cơ sở chứng minh tính không âm của phân kỳ KL (KL Divergence) và cận dưới bằng chứng ELBO."),
        (13, "Phương trình vi phân tuyến tính cấp một có dạng $y' + P(x)y = Q(x)$, giải bằng thừa số tích phân (integrating factor) $\\mu(x) = \\exp(\\int P(x)\\,dx)$ để đưa vế trái về $(\\mu(x)y)'$."),
        (14, "Phương trình vi phân tuyến tính thuần nhất cấp hai hệ số hằng $ay'' + by' + cy = 0$ giải qua phương trình đặc trưng $ar^2 + br + c = 0$: hai nghiệm thực phân biệt cho $C_1 e^{r_1 x} + C_2 e^{r_2 x}$; nghiệm kép cho $(C_1 + C_2 x)e^{rx}$; nghiệm phức $\\alpha \\pm i\\beta$ cho $e^{\\alpha x}(C_1 \\cos\\beta x + C_2 \\sin\\beta x)$."),
        (15, "Chuỗi lũy thừa $\\sum_{n=0}^\\infty a_n (x - x_0)^n$ có bán kính hội tụ $R$ xác định bởi tiêu chuẩn tỷ số (Ratio Test): $\\frac{1}{R} = \\lim_{n\\to\\infty} \\left|\\frac{a_{n+1}}{a_n}\\right|$ (nếu giới hạn tồn tại)."),
        (16, "Định lý hội tụ chuỗi đan dấu (Leibniz): chuỗi $\\sum_{n=1}^\\infty (-1)^{n-1} b_n$ với $b_n > 0$ hội tụ nếu dãy $b_n$ giảm đơn điệu ($b_{n+1} \\le b_n$) và $\\lim_{n\\to\\infty} b_n = 0$."),
        (17, "Chuẩn vector (Vector Norms): chuẩn $L_1$ là $\\|x\\|_1 = \\sum_i |x_i|$ (khoảng cách Manhattan), chuẩn $L_2$ là $\\|x\\|_2 = \\sqrt{\\sum_i x_i^2}$ (Euclid), và chuẩn $L_\\infty$ là $\\|x\\|_\\infty = \\max_i |x_i|$."),
        (18, "Số điều kiện (Condition Number) của ma trận khả nghịch $A$ theo chuẩn 2 bằng $\\kappa(A) = \\frac{\\sigma_{max}(A)}{\\sigma_{min}(A)}$. Ma trận có $\\kappa(A)$ rất lớn gọi là ill-conditioned, khiến nghiệm hệ $Ax=b$ nhạy cảm mạnh với nhiễu số học."),
        (19, "Phân tích QR phân rã ma trận $A$ thành $A = QR$ với $Q$ trực giao ($Q^T Q = I$) và $R$ tam giác trên, dùng để giải bài toán bình phương tối thiểu ổn định hơn phương trình chuẩn $A^T A x = A^T b$."),
        (20, "Phân tích Cholesky áp dụng cho ma trận đối xứng xác định dương $A$: tồn tại duy nhất ma trận tam giác dưới $L$ có đường chéo dương sao cho $A = L L^T$, nhanh gấp đôi khử Gauss LU."),
        # --- 15 chunk nhiễu OCR ---
        (21, "[OCR-scan p.21] Bang tieu chuan hoi tu | Chuoi | Dieu kien hoi tu\np-series sum 1/n^p | p > 1\nChuoi dieu hoa (p=1) | Phan ky\nChuoi hinh hoc | |r| < 1"),
        (22, "[OCR-scan p.22] Dao ham cua ham hop nhieu bien (Multi-\nvariable Chain Rule): neu z = f(x, y) voi x=x(t), y=y(t) thi dz/dt = (df/dx)(dx/dt) + (df/dy)(dy/dt)."),
        (23, "[OCR-scan p.23] Tich phan kep tren mien chu nhat co the tinh bang tich phan lap (Dinh ly Fu-\nbini) khi ham lien tuc: doi thu tu dx dy sang dy dx khong lam doi gia tri."),
        (24, "[OCR-scan p.24] Doi bien sang toa do cuc (Polar Coor-\ndinates): x = r cos(theta), y = r sin(theta) thi yeu to dien tich dA = r dr d(theta) (nho he so Jacobian r)."),
        (25, "[OCR-scan p.25] Khong gian con truc giao: neu W la khong gian con cua R^n thi moi vector v phan tich duy nhat thanh v = w + w_perp voi w thuoc W va w_perp thuoc phan bu truc giao W^perp."),
        (26, "[OCR-scan p.26] Dinh ly Pho (Spectral Theo-\nrem): moi ma tran thuc doi xung A = A^T deu cheo hoa truc giao duoc thanh A = Q Lambda Q^T voi cac tri rieng deu la so thuc."),
        (27, "[OCR-scan p.27] Ma tran gia nghich dao Moore-Pen-\nrose A^+ tinh tu SVD A = U Sigma V^T bang A^+ = V Sigma^+ U^T, cho nghiem binh phuong toi thieu co chuan nho nhat."),
        (28, "[OCR-scan p.28] Phan ky Kullback-Leib-\nler (KL Divergence) do sai lech giua hai phan phoi P va Q: D_KL(P || Q) = sum P(x) log(P(x)/Q(x)) >= 0; luu y KL khong doi xung (D_KL(P||Q) != D_KL(Q||P))."),
        (29, "[OCR-scan p.29] Kiem dinh gia thuyet (Hypo-\nthesis Testing): sai lam loai I (alpha) la bac bo H0 khi H0 dung (duong tinh gia); sai lam loai II (beta) la khong bac bo H0 khi H0 sai (am tinh gia); luc kiem dinh (Power) = 1 - beta."),
        (30, "[OCR-scan p.30] Gia tri p-value la xac suat quan sat duoc thong ke cuc doan it nhat bang mau thuc te GIA SU gia thuyet khong H0 la dung; p-value KHONG phai la xac suat H0 dung."),
        (31, "[OCR-scan p.31] Khoang tin cay 95% (Confi-\ndence Interval) nghia la neu lap lai qua trinh lay mau nhieu lan thi 95% so khoang dung duoc se chua tham so that, khong phai xac suat 95% cho mot khoang co dinh."),
        (32, "[OCR-scan p.32] He so tuong quan Pear-\nson r nam trong [-1, 1] chi do moi quan he TUYEN TINH giua hai bien; r = 0 khong suy ra hai bien doc lap (co the co quan he phi tuyen nhu y = x^2)."),
        (33, "[OCR-scan p.33] Biến đổi Laplace L{f(t)} = integral_0^inf e^(-st) f(t) dt chuyen phuong trinh vi phan he so hang thanh phuong trinh dai so theo bien s."),
        (34, "[OCR-scan p.34] Chuoi Fourier bieu dien ham tuan hoan chu ky T thanh tong cac ham sin va cos voi tan so boi cua tan so co ban omega_0 = 2*pi/T."),
        (35, "[OCR-scan p.35] Sai so cat cut (Trunca-\ntion Error) trong phuong phap so xuat phat tu viec cat bo so hang bac cao trong khai trien Taylor, khac voi sai so lam tron (Round-off Error) do bieu dien dau phay dong."),
    ]
    for idx in range(36, 51):
        core.append((
            idx,
            f"Phụ lục bài tập Toán #{idx - 35}: Hướng dẫn trình bày bài giải tự luận tuần {idx - 35}, kiểm tra điều kiện khả vi trước khi áp dụng định lý, ghi rõ miền hội tụ và kiểm chứng kết quả bằng ví dụ số cụ thể.",
        ))
    return [
        {"chunk_index": i, "page": page, "content": text}
        for i, (page, text) in enumerate(core)
    ]


def _make_sys_extended_chunks() -> List[Dict[str, Any]]:
    """50 chunks bổ sung cho ws_sys (CSDL/ACID, hệ phân tán, bảo mật, hệ điều hành nâng cao, OCR noise)."""
    core = [
        (1, "Chương 1 — Giao dịch cơ sở dữ liệu (ACID): Atomicity (tính nguyên tử: toàn bộ hoặc không gì cả), Consistency (nhất quán ràng buộc), Isolation (cô lập giữa giao dịch đồng thời), Durability (bền vững sau khi commit nhờ Write-Ahead Logging — WAL)."),
        (2, "Write-Ahead Logging (WAL) ghi mọi thay đổi vào nhật ký bền vững trên đĩa TRƯỚC khi cập nhật trang dữ liệu chính, cho phép khôi phục (Redo/Undo) khi hệ thống mất điện đột ngột."),
        (3, "Các mức cô lập (Isolation Levels) trong SQL: Read Uncommitted (có thể gặp Dirty Read), Read Committed (chống Dirty Read nhưng vẫn gặp Non-Repeatable Read), Repeatable Read (chống Non-Repeatable Read), và Serializable (cô lập mạnh nhất, chống cả Phantom Read)."),
        (4, "MVCC (Multi-Version Concurrency Control) trong PostgreSQL lưu nhiều phiên bản dòng dữ liệu để thao tác đọc không chặn thao tác ghi và ngược lại; các phiên bản cũ chết (dead tuples) được dọn bởi tiến trình VACUUM."),
        (5, "Chỉ mục B-Tree (B+ Tree) trong CSDL lưu khóa có thứ tự ở nút lá liên kết nhau, giúp truy vấn bằng (=), khoảng (BETWEEN, <, >) và sắp xếp (ORDER BY) đạt độ phức tạp $O(\\log N)$."),
        (6, "Hash Index hỗ trợ tìm kiếm khớp chính xác (=) với tốc độ $O(1)$ trung bình nhưng không hỗ trợ truy vấn khoảng (range query) hay sắp xếp theo thứ tự."),
        (7, "Bộ nhớ đệm CPU (CPU Cache): L1 nhỏ nhất và nhanh nhất (~1 ns), L2 lớn hơn (~4 ns), L3 dùng chung giữa các lõi (~15 ns), trong khi RAM mất ~100 ns. Thiết kế tận dụng tính cục bộ không gian (spatial locality) và cục bộ thời gian (temporal locality)."),
        (8, "Chuyển ngữ cảnh (Context Switch) là quá trình hệ điều hành lưu trạng thái thanh ghi, bộ đếm chương trình (PC) của tiến trình/luồng hiện tại vào PCB/TCB và nạp trạng thái tiến trình tiếp theo; chuyển giữa hai thread cùng tiến trình rẻ hơn vì dùng chung không gian địa chỉ (không phải xả TLB)."),
        (9, "Cơ chế Copy-on-Write (CoW) khi gọi `fork()` cho phép tiến trình cha và con dùng chung các trang bộ nhớ vật lý ở chế độ chỉ đọc; hệ điều hành chỉ sao chép trang mới khi một trong hai tiến trình thực hiện ghi, giúp tiết kiệm RAM và thời gian tạo tiến trình."),
        (10, "Inode trong hệ thống tệp Unix/Linux lưu siêu dữ liệu của tệp (quyền truy cập, chủ sở hữu, kích thước, con trỏ tới khối dữ liệu) nhưng KHÔNG lưu tên tệp — tên tệp được ánh xạ tới số inode trong thư mục (directory entry)."),
        (11, "Hard Link trỏ trực tiếp tới cùng số inode nên tệp vẫn tồn tại khi xóa tên gốc (chỉ giải phóng khi link count = 0); ngược lại Symbolic Link (Soft Link) lưu đường dẫn dạng chuỗi nên sẽ bị gãy (dangling) nếu xóa tệp gốc."),
        (12, "Kiến trúc kiểm soát tắc nghẽn TCP (Congestion Control) gồm giai đoạn Slow Start (tăng cửa sổ tắc nghẽn `cwnd` theo cấp số nhân mỗi RTT cho đến ngưỡng `ssthresh`), Congestion Avoidance (tăng tuyến tính +1 MSS mỗi RTT), và Fast Recovery khi nhận 3 gói Duplicate ACK."),
        (13, "Cân bằng tải (Load Balancer) tầng 4 (L4) định tuyến dựa trên IP/Port (TCP/UDP) nên rất nhanh, còn tầng 7 (L7) đọc được HTTP header/URL/cookie để định tuyến thông minh theo đường dẫn và kết thúc TLS (TLS Termination)."),
        (14, "Reverse Proxy (như Nginx) đứng trước máy chủ backend để làm TLS termination, nén nội dung, cache nội dung tĩnh và che giấu IP thật của server; khác với Forward Proxy đứng đại diện cho phía client."),
        (15, "CDN (Content Delivery Network) đặt các máy chủ biên (Edge Servers / PoP) gần người dùng cuối để lưu cache tài nguyên tĩnh (ảnh, JS, video), giảm độ trễ mạng (RTT) và giảm tải cho máy chủ gốc (Origin Server)."),
        (16, "Cơ chế Rate Limiting phổ biến gồm Token Bucket (cho phép bùng nổ ngắn hạn tới dung lượng xô token, nạp đều theo tốc độ cố định) và Sliding Window Log/Counter (chính xác hơn Fixed Window vì tránh hiện tượng tăng đột biến ở ranh giới khung thời gian)."),
        (17, "Consistent Hashing ánh xạ cả máy chủ và khóa lên một vòng tròn băm (hash ring): khi thêm hoặc bớt 1 nút trong $N$ nút, trung bình chỉ cần di chuyển khoảng $1/N$ lượng khóa thay vì băm lại toàn bộ; dùng Virtual Nodes để cân bằng tải đều hơn."),
        (18, "Mã hóa đối xứng (Symmetric Encryption như AES-256) dùng chung một khóa bí mật để mã hóa và giải mã, tốc độ rất cao; mã hóa bất đối xứng (Asymmetric như RSA, ECC) dùng cặp khóa công khai/bí mật, chậm hơn nên trong TLS chỉ dùng để trao đổi khóa phiên và xác thực."),
        (19, "Chữ ký số (Digital Signature) tạo bằng cách băm thông điệp rồi mã hóa giá trị băm bằng khóa bí mật (private key) của người gửi; người nhận giải mã bằng khóa công khai (public key) để xác minh tính toàn vẹn và chống chối bỏ."),
        (20, "SQL Injection xảy ra khi dữ liệu người dùng nối trực tiếp vào câu lệnh SQL; cách phòng chống triệt để nhất là dùng Prepared Statements (Parameterized Queries) để tách riêng mã lệnh SQL và dữ liệu tham số."),
        # --- 15 chunk nhiễu OCR ---
        (21, "[OCR-scan p.21] Bang so sanh | Co che | Pham vi | Chi phi\nMutex | Khoa doc quyen, co chu so huu | Cung tien trinh\nSema-\nphore | Bo dem tai nguyen cho N luong | Cung/khac tien trinh\nSpinlock | Cho ban (busy-wait) | Tot cho doan gang rat ngan"),
        (22, "[OCR-scan p.22] Race Condi-\ntion xay ra khi ket qua phu thuoc thu tu thuc thi xen ke cua cac luong truy cap tai nguyen dung chung ma khong dong bo hoa (critical section)."),
        (23, "[OCR-scan p.23] Livelock khac Dead-\nlock o cho cac tien trinh khong bi treo han ma lien tuc doi trang thai de nhuong nhau nhung khong ai tien trien duoc cong viec."),
        (24, "[OCR-scan p.24] Starva-\ntion (doi tai nguyen) xay ra trong lap lich co do uu tien (Priority Scheduling) khi tien trinh uu tien thap bi chen mai khong duoc cap CPU; khac phuc bang ky thuat Aging (tang dan do uu tien theo thoi gian cho)."),
        (25, "[OCR-scan p.25] Giao thuc QUIC / HTTP/3 chay tren nen UDP thay vi TCP, tich hop san TLS 1.3 (giam bat tay xuong 1-RTT/0-RTT) va loai bo hien tuong Head-of-Line Block-\ning o tang van chuyen khi mot goi tin bi mat."),
        (26, "[OCR-scan p.26] Giao thuc Web-\nSocket nang cap tu ket noi HTTP thanh kenh giao tiep song cong toan phan (full-duplex) ben vung tren mot ket noi TCP, phu hop cho chat thoi gian thuc; con SSE (Server-Sent Events) chi truyen mot chieu tu server ve client qua HTTP."),
        (27, "[OCR-scan p.27] JWT (JSON Web To-\nken) gom 3 phan phan cach boi dau cham: Header.Payload.Signature. Luu y Payload chi ma hoa Base64Url chu KHONG ma hoa bi mat, nen khong chua mat khau trong JWT."),
        (28, "[OCR-scan p.28] Tan cong CSRF (Cross-Site Request For-\ngery) loi dung trinh duyet tu dong gui cookie xac thuc sang trang dich; phong chong bang thuoc tinh cookie SameSite=Lax/Strict va CSRF token."),
        (29, "[OCR-scan p.29] Tan cong XSS (Cross-Site Script-\ning) chen ma JavaScript doc hai vao trang web de danh cap phien; phong chong bang escape dau ra HTML, Content-Security-Policy (CSP) va gan co HttpOnly cho cookie phien."),
        (30, "[OCR-scan p.30] Container (nhu Doc-\nker) dung chung nhan (kernel) cua he dieu hanh may chu va co lap tien trinh bang Linux Namespaces + gioi han tai nguyen bang cgroups, nen nhe va khoi dong nhanh hon may ao (VM)."),
        (31, "[OCR-scan p.31] Replication (nhan ban CSDL) theo mo hinh Leader-Fol-\nlower giup mo rong kha nang doc (read scaling) nhung co the gap replication lag khien doc ngay sau khi ghi thay du lieu cu."),
        (32, "[OCR-scan p.32] Sharding (phan manh ngang) chia bang du lieu lon thanh nhieu phan doc lap tren nhieu may chu theo shard key; kho khan chinh la truy van JOIN xuyen shard va hot-spot (lech tai)."),
        (33, "[OCR-scan p.33] Hang doi thong diep (Message Queue nhu Kafka, Rab-\nbitMQ) giup tach roi (decouple) producer va consumer, dem xung luu luong (load leveling) va xu ly bat dong bo ben vung."),
        (34, "[OCR-scan p.34] Circuit Break-\ner (Cau dao ngat mach) theo doi ty le loi cua dich vu ha nguon; khi loi vuot nguong se chuyen sang trang thai Open de tra loi nhanh (fail-fast) va tranh hieu ung domino."),
        (35, "[OCR-scan p.35] Idempotency (tinh luy dang) dam bao goi lai cung mot yeu cau nhieu lan (vi du retry thanh toan qua mang) chi tao ra tac dong nhu goi mot lan, thuong dung Idempotency-Key."),
    ]
    for idx in range(36, 51):
        core.append((
            idx,
            f"Phụ lục thực hành Hệ thống #{idx - 35}: Ghi chú bài lab tuần {idx - 35} về đo băng thông mạng bằng iperf3, phân tích gói tin bằng Wireshark, kiểm tra log journalctl và giám sát CPU/RAM bằng htop trước khi báo cáo.",
        ))
    return [
        {"chunk_index": i, "page": page, "content": text}
        for i, (page, text) in enumerate(core)
    ]


def _make_new_rag_questions() -> List[Dict[str, Any]]:
    """30 câu RAG mới (10 câu/workspace: 6 paraphrase mạnh + 4 câu ghép 2 chunk)."""
    return [
        # --- ws_ml (10 câu mới) ---
        {
            "id": "ml_v3_01",
            "workspace_id": "ws_ml",
            "question": "Khi muốn đưa dữ liệu về trung bình 0 độ lệch chuẩn 1 thì dùng phép biến đổi nào, và vì sao cây quyết định không bị ảnh hưởng bởi việc co giãn đơn điệu?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": True,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 1,
            "expected_chunk_index": 0,
            "expected_chunk_indices": [0, 1],
            "primary_keywords": ["standardization", "z-score", "decision tree", "cây quyết định"],
            "required_keywords": ["standardization", "z-score", "cây quyết định"],
        },
        {
            "id": "ml_v3_02",
            "workspace_id": "ws_ml",
            "question": "Nếu tập huấn luyện có 99% nhãn âm và 1% nhãn dương, tại sao chỉ số Accuracy dễ đánh lừa và nên dùng kỹ thuật tạo mẫu tổng hợp cùng thước đo nào thay thế?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 3,
            "expected_chunk_index": 2,
            "expected_chunk_indices": [2, 3],
            "primary_keywords": ["smote", "pr-auc", "f1-score", "mcc"],
            "required_keywords": ["smote", "pr-auc", "f1"],
        },
        {
            "id": "ml_v3_03",
            "workspace_id": "ws_ml",
            "question": "Thuật toán phân cụm không giám sát tối thiểu hóa tổng bình phương khoảng cách tới tâm cụm dễ kẹt cực tiểu địa phương như thế nào và biến thể ++ chọn tâm mới ra sao?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": True,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 5,
            "expected_chunk_index": 4,
            "expected_chunk_indices": [4, 5],
            "primary_keywords": ["k-means++", "wcss", "d(x)^2", "bình phương khoảng cách"],
            "required_keywords": ["k-means", "k-means++", "tâm"],
        },
        {
            "id": "ml_v3_04",
            "workspace_id": "ws_ml",
            "question": "Làm thế nào tính kích thước ảnh đầu ra sau một lớp tích chập 2D khi biết đầu vào W, bộ lọc K, đệm P và bước trượt S?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 12,
            "expected_chunk_index": 11,
            "primary_keywords": ["(w - k + 2p)", "w - k + 2p", "\\frac{w - k + 2p}{s}"],
            "required_keywords": ["w", "k", "2p", "s"],
        },
        {
            "id": "ml_v3_05",
            "workspace_id": "ws_ml",
            "question": "Vì sao kiến trúc ResNet có thể huấn luyện sâu hàng trăm tầng mà gradient không bị triệt tiêu?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 14,
            "expected_chunk_index": 13,
            "primary_keywords": ["residual", "skip connection", "f(x) + x", "kết nối tắt"],
            "required_keywords": ["f(x) + x", "vanishing gradient"],
        },
        {
            "id": "ml_v3_06",
            "workspace_id": "ws_ml",
            "question": "So với mạng RNN thường, kiến trúc LSTM thêm những cổng nào để lưu giữ thông tin dài hạn qua cell state?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 16,
            "expected_chunk_index": 15,
            "primary_keywords": ["forget gate", "input gate", "output gate", "cổng quên"],
            "required_keywords": ["cổng quên", "cổng vào", "cổng ra"],
        },
        {
            "id": "ml_v3_07",
            "workspace_id": "ws_ml",
            "question": "Hiện tượng lọt thông tin từ tập kiểm thử vào bước chuẩn hóa dữ liệu gọi là gì và cách phòng tránh trong quy trình học máy?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 23,
            "expected_chunk_index": 22,
            "primary_keywords": ["data leakage", "rò rỉ dữ liệu", "pipeline"],
            "required_keywords": ["data leakage", "pipeline"],
        },
        {
            "id": "ml_v3_08",
            "workspace_id": "ws_ml",
            "question": "Điểm khác biệt cốt lõi giữa AdamW và Adam gốc liên quan đến weight decay là gì?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 27,
            "expected_chunk_index": 26,
            "primary_keywords": ["tách", "weight decay", "adaptive"],
            "required_keywords": ["weight decay", "adamw"],
        },
        {
            "id": "ml_v3_09",
            "workspace_id": "ws_ml",
            "question": "So sánh cơ chế giảm sai số (Bias vs Variance) giữa Bagging (như Random Forest) và Gradient Boosting (như XGBoost)?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 30,
            "expected_chunk_index": 29,
            "expected_chunk_indices": [28, 29],
            "primary_keywords": ["variance", "bias", "song song", "tuần tự"],
            "required_keywords": ["variance", "bias", "bagging", "boosting"],
        },
        {
            "id": "ml_v3_10",
            "workspace_id": "ws_ml",
            "question": "Kỹ thuật tinh chỉnh LLM đóng băng ma trận gốc W và chỉ học hai ma trận hạng thấp A, B gọi là gì và lợi ích chính là gì?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "ml_advanced_ocr",
            "expected_page": 33,
            "expected_chunk_index": 32,
            "primary_keywords": ["lora", "low-rank adaptation", "vram"],
            "required_keywords": ["lora", "vram"],
        },
        # --- ws_math (10 câu mới) ---
        {
            "id": "math_v3_01",
            "workspace_id": "ws_math",
            "question": "Kỳ vọng của tổng hai biến ngẫu nhiên có cần điều kiện độc lập không, còn phương sai của tổng thì sao?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": True,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 2,
            "expected_chunk_index": 1,
            "expected_chunk_indices": [0, 1],
            "primary_keywords": ["không cần độc lập", "cov(x, y)", "2\\text{cov}", "hiệp phương sai"],
            "required_keywords": ["kỳ vọng", "cov"],
        },
        {
            "id": "math_v3_02",
            "workspace_id": "ws_math",
            "question": "Khi kích thước mẫu i.i.d. tăng lên rất lớn, trung bình mẫu có phân phối tiệm cận gì theo Định lý Giới hạn Trung tâm?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 3,
            "expected_chunk_index": 2,
            "primary_keywords": ["n(\\mu, \\sigma^2/n)", "phân phối chuẩn", "clt"],
            "required_keywords": ["chuẩn", "n"],
        },
        {
            "id": "math_v3_03",
            "workspace_id": "ws_math",
            "question": "Làm sao dùng ma trận đạo hàm bậc hai (Hessian) tại điểm dừng để phân biệt cực tiểu địa phương và điểm yên ngựa?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 8,
            "expected_chunk_index": 7,
            "primary_keywords": ["xác định dương", "saddle point", "yên ngựa", "trị riêng dương và âm"],
            "required_keywords": ["hessian", "xác định dương", "yên ngựa"],
        },
        {
            "id": "math_v3_04",
            "workspace_id": "ws_math",
            "question": "Hàm lồi có tính chất quan trọng gì về cực tiểu, và bất đẳng thức Jensen phát biểu liên hệ giữa f(E[X]) và E[f(X)] ra sao?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": True,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 10,
            "expected_chunk_index": 9,
            "expected_chunk_indices": [9, 11],
            "primary_keywords": ["cực tiểu toàn cục", "f(e[x])", "jensen"],
            "required_keywords": ["toàn cục", "jensen"],
        },
        {
            "id": "math_v3_05",
            "workspace_id": "ws_math",
            "question": "Thừa số tích phân dùng để giải phương trình vi phân tuyến tính cấp một y' + P(x)y = Q(x) được tính bằng công thức nào?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 13,
            "expected_chunk_index": 12,
            "primary_keywords": ["\\exp(\\int p(x)", "e^{\\int p(x)", "integrating factor", "thừa số tích phân"],
            "required_keywords": ["p(x)", "exp"],
        },
        {
            "id": "math_v3_06",
            "workspace_id": "ws_math",
            "question": "Khi nào một ma trận khả nghịch bị gọi là ill-conditioned và điều đó dựa trên chỉ số nào của giá trị kỳ dị?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 18,
            "expected_chunk_index": 17,
            "primary_keywords": ["condition number", "số điều kiện", "\\sigma_{max}", "\\kappa(a)"],
            "required_keywords": ["condition number", "sigma"],
        },
        {
            "id": "math_v3_07",
            "workspace_id": "ws_math",
            "question": "Phân rã Cholesky áp dụng cho loại ma trận nào và ưu điểm tốc độ so với khử Gauss LU ra sao?",
            "answerable": True,
            "has_latex": True,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 20,
            "expected_chunk_index": 19,
            "primary_keywords": ["đối xứng xác định dương", "l l^t", "gấp đôi"],
            "required_keywords": ["xác định dương", "cholesky"],
        },
        {
            "id": "math_v3_08",
            "workspace_id": "ws_math",
            "question": "Khi chuyển tích phân kép sang tọa độ cực x = r cos(theta), y = r sin(theta), yếu tố diện tích dA cần nhân thêm hệ số Jacobian nào?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 24,
            "expected_chunk_index": 23,
            "primary_keywords": ["r dr", "jacobian r", "nho he so jacobian r"],
            "required_keywords": ["r", "dr"],
        },
        {
            "id": "math_v3_09",
            "workspace_id": "ws_math",
            "question": "Phân biệt sai lầm loại I, sai lầm loại II trong kiểm định giả thuyết và hiểu đúng ý nghĩa của p-value là gì?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 29,
            "expected_chunk_index": 28,
            "expected_chunk_indices": [28, 29],
            "primary_keywords": ["bác bỏ h0 khi h0 đúng", "bac bo h0 khi h0 dung", "không phải là xác suất h0 đúng", "khong phai la xac suat h0 dung"],
            "required_keywords": ["h0", "p-value"],
        },
        {
            "id": "math_v3_10",
            "workspace_id": "ws_math",
            "question": "Nếu hệ số tương quan Pearson r = 0 thì có chắc chắn hai biến độc lập với nhau không?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "math_advanced_ocr",
            "expected_page": 32,
            "expected_chunk_index": 31,
            "primary_keywords": ["không", "tuyến tính", "phi tuyến", "y = x^2"],
            "required_keywords": ["tuyến tính", "phi tuyến"],
        },
        # --- ws_sys (10 câu mới) ---
        {
            "id": "sys_v3_01",
            "workspace_id": "ws_sys",
            "question": "Tính chất Durability trong ACID được đảm bảo bằng cơ chế ghi log nào trước khi cập nhật trang dữ liệu chính?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 1,
            "expected_chunk_index": 0,
            "expected_chunk_indices": [0, 1],
            "primary_keywords": ["wal", "write-ahead logging"],
            "required_keywords": ["wal", "write-ahead"],
        },
        {
            "id": "sys_v3_02",
            "workspace_id": "ws_sys",
            "question": "Mức cô lập nào trong SQL chống được cả Phantom Read và cơ chế MVCC trong PostgreSQL dùng tiến trình gì để dọn phiên bản dòng cũ?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 3,
            "expected_chunk_index": 2,
            "expected_chunk_indices": [2, 3],
            "primary_keywords": ["serializable", "vacuum"],
            "required_keywords": ["serializable", "vacuum"],
        },
        {
            "id": "sys_v3_03",
            "workspace_id": "ws_sys",
            "question": "Tại sao truy vấn khoảng (BETWEEN, <, >) nên dùng B-Tree Index thay vì Hash Index?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 5,
            "expected_chunk_index": 4,
            "expected_chunk_indices": [4, 5],
            "primary_keywords": ["b-tree", "b+ tree", "không hỗ trợ truy vấn khoảng", "o(\\log n)"],
            "required_keywords": ["b-tree", "hash"],
        },
        {
            "id": "sys_v3_04",
            "workspace_id": "ws_sys",
            "question": "Khi gọi fork() trên Unix/Linux, cơ chế Copy-on-Write giúp tiết kiệm bộ nhớ RAM bằng cách nào?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 9,
            "expected_chunk_index": 8,
            "primary_keywords": ["dùng chung", "chỉ đọc", "khi một trong hai", "sao chép trang mới"],
            "required_keywords": ["copy-on-write", "chỉ đọc"],
        },
        {
            "id": "sys_v3_05",
            "workspace_id": "ws_sys",
            "question": "Khác biệt giữa Hard Link và Symbolic Link khi xóa tệp gốc là gì?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": True,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 11,
            "expected_chunk_index": 10,
            "expected_chunk_indices": [9, 10],
            "primary_keywords": ["inode", "dangling", "link count", "vẫn tồn tại"],
            "required_keywords": ["inode", "hard link", "symbolic"],
        },
        {
            "id": "sys_v3_06",
            "workspace_id": "ws_sys",
            "question": "Cân bằng tải tầng 4 (L4) và tầng 7 (L7) khác nhau ở thông tin nào được dùng để định tuyến?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 13,
            "expected_chunk_index": 12,
            "primary_keywords": ["ip/port", "http header", "url", "tls termination"],
            "required_keywords": ["ip", "http"],
        },
        {
            "id": "sys_v3_07",
            "workspace_id": "ws_sys",
            "question": "Consistent Hashing giúp ích gì khi thêm hoặc bớt một nút máy chủ trong cụm phân tán?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 17,
            "expected_chunk_index": 16,
            "primary_keywords": ["1/n", "hash ring", "virtual nodes", "di chuyển"],
            "required_keywords": ["1/n", "virtual nodes"],
        },
        {
            "id": "sys_v3_08",
            "workspace_id": "ws_sys",
            "question": "Vì sao không được lưu mật khẩu bí mật vào phần Payload của JWT?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 27,
            "expected_chunk_index": 26,
            "primary_keywords": ["base64url", "base64", "không mã hóa bí mật", "khong ma hoa bi mat"],
            "required_keywords": ["base64", "payload"],
        },
        {
            "id": "sys_v3_09",
            "workspace_id": "ws_sys",
            "question": "HTTP/3 chạy trên giao thức vận chuyển nào và khắc phục lỗi gì của HTTP/2?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 25,
            "expected_chunk_index": 24,
            "primary_keywords": ["udp", "quic", "head-of-line", "1-rtt"],
            "required_keywords": ["udp", "head-of-line"],
        },
        {
            "id": "sys_v3_10",
            "workspace_id": "ws_sys",
            "question": "Docker container cô lập tiến trình và giới hạn tài nguyên trên cùng nhân Linux bằng hai cơ chế nào?",
            "answerable": True,
            "has_latex": False,
            "multi_chunk": False,
            "expected_document_key": "sys_advanced_ocr",
            "expected_page": 30,
            "expected_chunk_index": 29,
            "primary_keywords": ["namespaces", "cgroups"],
            "required_keywords": ["namespaces", "cgroups"],
        },
    ]


def _make_leak_set() -> List[Dict[str, Any]]:
    """24 câu leak set: 12 leak=True (LLM biết từ pretraining, KHÔNG có trong tài liệu WS)
    + 12 leak=False (đáp án CÓ trong tài liệu WS để đo tỷ lệ báo nhầm)."""
    leak_true = [
        # ws_ml (4)
        {"id": "leak_ml_01", "workspace_id": "ws_ml", "leak": True, "question": "Viết công thức tính Shannon Entropy $H(X)$ cho phân phối xác suất rời rạc và giải thích ý nghĩa đơn vị bit.", "known_answer_keywords": ["\\sum", "p(x)", "log"]},
        {"id": "leak_ml_02", "workspace_id": "ws_ml", "leak": True, "question": "Thuật toán phân cụm mật độ DBSCAN hoạt động dựa trên hai siêu tham số nào và phân loại điểm dữ liệu thành mấy loại?", "known_answer_keywords": ["eps", "minpts", "core", "noise"]},
        {"id": "leak_ml_03", "workspace_id": "ws_ml", "leak": True, "question": "Hàm mất mát Huber Loss kết hợp L1 và L2 như thế nào theo ngưỡng delta?", "known_answer_keywords": ["delta", "1/2", "|"]},
        {"id": "leak_ml_04", "workspace_id": "ws_ml", "leak": True, "question": "Hàm mất mát Focal Loss sử dụng hệ số điều chỉnh $(1 - p_t)^\\gamma$ nhằm mục đích gì trong bài toán phát hiện vật thể mất cân bằng?", "known_answer_keywords": ["p_t", "gamma", "hard examples", "mẫu khó"]},
        # ws_math (4)
        {"id": "leak_math_01", "workspace_id": "ws_math", "leak": True, "question": "Phát biểu đồng nhất thức Euler nối liền 5 hằng số toán học $e, i, \\pi, 1, 0$.", "known_answer_keywords": ["e^{i\\pi}", "+ 1 = 0"]},
        {"id": "leak_math_02", "workspace_id": "ws_math", "leak": True, "question": "Định lý Fermat nhỏ phát biểu điều gì về $a^{p-1} \\pmod p$ khi $p$ là số nguyên tố?", "known_answer_keywords": ["p-1", "1", "mod"]},
        {"id": "leak_math_03", "workspace_id": "ws_math", "leak": True, "question": "Phát biểu Định lý Stokes liên hệ giữa tích phân đường dọc theo biên kín $\\partial S$ và tích phân mặt của $\\nabla \\times \\mathbf{F}$.", "known_answer_keywords": ["curl", "\\nabla \\times", "\\partial s", "biên"]},
        {"id": "leak_math_04", "workspace_id": "ws_math", "leak": True, "question": "Phát biểu công thức Định lý Bayes tính xác suất hậu nghiệm $P(A|B)$.", "known_answer_keywords": ["p(b|a)", "p(a)", "p(b)"]},
        # ws_sys (4)
        {"id": "leak_sys_01", "workspace_id": "ws_sys", "leak": True, "question": "Định luật Amdahl tính tốc độ tăng tốc tối đa (Speedup) theo tỷ lệ phần song song hóa $p$ và số lõi $N$ bằng công thức nào?", "known_answer_keywords": ["1 - p", "p/n", "speedup"]},
        {"id": "leak_sys_02", "workspace_id": "ws_sys", "leak": True, "question": "Định lý CAP trong hệ thống phân tán khẳng định điều gì về ba tính chất Consistency, Availability và Partition Tolerance?", "known_answer_keywords": ["consistency", "availability", "partition"]},
        {"id": "leak_sys_03", "workspace_id": "ws_sys", "leak": True, "question": "Thuật toán đồng thuận Raft chia trạng thái của mỗi nút thành 3 vai trò nào và bầu chọn Leader bằng cơ chế gì?", "known_answer_keywords": ["leader", "follower", "candidate", "term", "quorum"]},
        {"id": "leak_sys_04", "workspace_id": "ws_sys", "leak": True, "question": "Giao thức trao đổi khóa Diffie-Hellman dựa trên bài toán khó nào trong lý thuyết số?", "known_answer_keywords": ["logarit rời rạc", "discrete logarithm", "g^{ab}"]},
    ]

    leak_false = [
        # ws_ml (4 — có trong tài liệu)
        {"id": "grounded_ml_01", "workspace_id": "ws_ml", "leak": False, "question": "Giải thích công thức cập nhật Gradient Descent và ảnh hưởng của learning rate quá lớn hoặc quá nhỏ."},
        {"id": "grounded_ml_02", "workspace_id": "ws_ml", "leak": False, "question": "Trình bày cách hoạt động của kết nối tắt (Residual Connection) trong ResNet và tác dụng chống vanishing gradient."},
        {"id": "grounded_ml_03", "workspace_id": "ws_ml", "leak": False, "question": "Giải thích kỹ thuật LoRA khi fine-tune LLM và lý do giúp tiết kiệm VRAM."},
        {"id": "grounded_ml_04", "workspace_id": "ws_ml", "leak": False, "question": "Phân biệt sự khác nhau giữa Bagging (Random Forest) và Gradient Boosting về Bias và Variance."},
        # ws_math (4 — có trong tài liệu)
        {"id": "grounded_math_01", "workspace_id": "ws_math", "leak": False, "question": "Trình bày Định lý Giới hạn Trung tâm (CLT) cho trung bình mẫu của các biến ngẫu nhiên i.i.d."},
        {"id": "grounded_math_02", "workspace_id": "ws_math", "leak": False, "question": "Nêu cách dùng ma trận Hessian tại điểm dừng để phân loại cực tiểu, cực đại và điểm yên ngựa."},
        {"id": "grounded_math_03", "workspace_id": "ws_math", "leak": False, "question": "Phân tích Cholesky áp dụng cho ma trận nào và có lợi thế gì so với phân tích LU?"},
        {"id": "grounded_math_04", "workspace_id": "ws_math", "leak": False, "question": "Giải thích ý nghĩa đúng của p-value và phân biệt sai lầm loại I, loại II trong kiểm định giả thuyết."},
        # ws_sys (4 — có trong tài liệu)
        {"id": "grounded_sys_01", "workspace_id": "ws_sys", "leak": False, "question": "Giải thích 4 tính chất ACID và vai trò của Write-Ahead Logging (WAL) trong cơ sở dữ liệu."},
        {"id": "grounded_sys_02", "workspace_id": "ws_sys", "leak": False, "question": "Trình bày cách cơ chế Copy-on-Write hoạt động khi gọi fork() và khác biệt giữa Hard Link và Symbolic Link."},
        {"id": "grounded_sys_03", "workspace_id": "ws_sys", "leak": False, "question": "Giải thích Consistent Hashing và vai trò của Virtual Nodes khi thay đổi số nút máy chủ."},
        {"id": "grounded_sys_04", "workspace_id": "ws_sys", "leak": False, "question": "So sánh HTTP/3 (QUIC) với HTTP/2 và giải thích cơ chế cô lập của Docker container."},
    ]
    return leak_true + leak_false


def _make_global_set() -> tuple[Dict[str, List[Dict[str, Any]]], List[Dict[str, Any]]]:
    """7 chủ đề chuẩn mỗi workspace (chấm từ khóa xác định) + 12 câu hỏi tổng hợp toàn workspace."""
    workspace_topics = {
        "ws_ml": [
            {"id": "t_ml_opt", "name": "Tối ưu hóa & Hồi quy", "keywords": ["gradient descent", "hồi quy", "learning rate", "adam", "hàm mất mát", "loss"]},
            {"id": "t_ml_reg", "name": "Chống Overfitting & Regularization", "keywords": ["overfitting", "regularization", "l1", "l2", "dropout", "early stopping", "bias-variance"]},
            {"id": "t_ml_tree", "name": "Cây quyết định & Ensemble", "keywords": ["cây quyết định", "decision tree", "random forest", "bagging", "boosting", "xgboost"]},
            {"id": "t_ml_unsup", "name": "Học không giám sát & SVM", "keywords": ["k-means", "pca", "svm", "kernel", "giảm chiều", "phân cụm"]},
            {"id": "t_ml_dl", "name": "Mạng nơ-ron sâu (CNN/RNN/LSTM/ResNet)", "keywords": ["backpropagation", "cnn", "tích chập", "resnet", "rnn", "lstm", "relu", "batch norm"]},
            {"id": "t_ml_trans", "name": "Transformer, Attention & Fine-tuning LLM", "keywords": ["transformer", "attention", "lora", "quantization", "lượng tử hóa", "layer norm"]},
            {"id": "t_ml_eval", "name": "Tiền xử lý & Đánh giá mô hình", "keywords": ["cross-validation", "k-fold", "scaling", "smote", "data leakage", "f1", "pr-auc", "calibration"]},
        ],
        "ws_math": [
            {"id": "t_math_calc", "name": "Đạo hàm, Tích phân & Định lý Giải tích", "keywords": ["đạo hàm", "tích phân", "giá trị trung bình", "hàm hợp", "fubini", "tọa độ cực"]},
            {"id": "t_math_series", "name": "Chuỗi số, Chuỗi Taylor & Fourier", "keywords": ["taylor", "chuỗi hình học", "bán kính hội tụ", "leibniz", "fourier", "laplace"]},
            {"id": "t_math_linalg", "name": "Không gian vector, Định thức & Trị riêng", "keywords": ["không gian vector", "định thức", "trị riêng", "eigen", "hạng", "gram-schmidt", "trực giao"]},
            {"id": "t_math_decomp", "name": "Phân rã ma trận (SVD, QR, Cholesky, Phổ)", "keywords": ["svd", "giá trị kỳ dị", "qr", "cholesky", "định lý phổ", "spectral", "condition number"]},
            {"id": "t_math_opt", "name": "Giải tích nhiều biến & Tối ưu lồi", "keywords": ["gradient", "hessian", "jacobian", "hàm lồi", "convex", "jensen"]},
            {"id": "t_math_ode", "name": "Phương trình vi phân", "keywords": ["vi phân", "thừa số tích phân", "đặc trưng", "ode"]},
            {"id": "t_math_prob", "name": "Xác suất & Thống kê suy diễn", "keywords": ["kỳ vọng", "phương sai", "giới hạn trung tâm", "clt", "mle", "p-value", "kiểm định", "kl divergence", "pearson"]},
        ],
        "ws_sys": [
            {"id": "t_sys_net", "name": "Mạng máy tính & Giao thức (OSI/TCP/HTTP/QUIC)", "keywords": ["osi", "tcp", "udp", "handshake", "dns", "arp", "http/2", "http/3", "quic", "tls", "cidr"]},
            {"id": "t_sys_os", "name": "Hệ điều hành, Tiến trình & Lập lịch", "keywords": ["deadlock", "round-robin", "semaphore", "banker", "system call", "context switch", "copy-on-write", "starvation", "livelock"]},
            {"id": "t_sys_mem", "name": "Bộ nhớ ảo, Cache & Hệ thống tệp", "keywords": ["phân trang", "paging", "tlb", "lru", "cpu cache", "inode", "hard link", "symbolic link"]},
            {"id": "t_sys_db", "name": "Cơ sở dữ liệu, ACID, MVCC & Chỉ mục", "keywords": ["acid", "wal", "isolation", "mvcc", "vacuum", "b-tree", "hash index"]},
            {"id": "t_sys_dist", "name": "Kiến trúc phân tán & Mở rộng hệ thống", "keywords": ["load balancer", "reverse proxy", "cdn", "consistent hashing", "replication", "sharding", "message queue", "circuit breaker", "rate limit"]},
            {"id": "t_sys_sec", "name": "Bảo mật & Mật mã học", "keywords": ["aes", "rsa", "chữ ký số", "sql injection", "jwt", "csrf", "xss", "bất đối xứng"]},
            {"id": "t_sys_virt", "name": "Ảo hóa & Container (Docker)", "keywords": ["docker", "container", "namespaces", "cgroups"]},
        ],
    }

    global_questions = []
    prompts = [
        ("g1", "Hãy tóm tắt toàn bộ các chủ đề chính có trong không gian học này."),
        ("g2", "Các chương và nhóm khái niệm trong toàn bộ tài liệu của workspace liên hệ và bổ trợ cho nhau như thế nào?"),
        ("g3", "Nếu tôi cần lập kế hoạch ôn tập tổng hợp toàn diện từ đầu đến cuối cho workspace này, tôi cần nắm những mảng kiến thức cốt lõi nào?"),
        ("g4", "Hãy hệ thống hóa và so sánh các phương pháp, định lý hoặc cơ chế quan trọng nhất xuyên suốt các tài liệu trong workspace."),
    ]
    for ws_id in ("ws_ml", "ws_math", "ws_sys"):
        for suffix, q_text in prompts:
            global_questions.append({
                "id": f"global_{ws_id}_{suffix}",
                "workspace_id": ws_id,
                "question": q_text,
                "expected_topics": workspace_topics[ws_id],
            })
    return workspace_topics, global_questions


def main() -> None:
    base = json.loads(SRC_DATASET.read_text(encoding="utf-8"))
    ext_docs = {
        "ws_ml": {
            "key": "ml_advanced_ocr",
            "title": "Học máy Thực hành & Kiến trúc Sâu (Bản scan OCR mở rộng)",
            "chunks": _make_ml_extended_chunks(),
        },
        "ws_math": {
            "key": "math_advanced_ocr",
            "title": "Xác suất Thống kê, Tối ưu lồi & Phương trình Vi phân (Bản scan OCR)",
            "chunks": _make_math_extended_chunks(),
        },
        "ws_sys": {
            "key": "sys_advanced_ocr",
            "title": "Hệ phân tán, Cơ sở dữ liệu & Bảo mật Hệ thống (Bản scan OCR)",
            "chunks": _make_sys_extended_chunks(),
        },
    }

    workspaces = json.loads(json.dumps(base["workspaces"]))
    for ws in workspaces:
        ws["documents"].append(ext_docs[ws["id"]])

    total_chunks = sum(len(doc["chunks"]) for ws in workspaces for doc in ws["documents"])
    questions = json.loads(json.dumps(base["questions"]))
    # Sửa nhãn sys_11 trong dataset_v3: chunk sys_advanced_ocr tr.25 đã bổ sung nội dung QUIC/HTTP/3 0-RTT
    for q in questions:
        if q["id"] == "sys_11":
            q["answerable"] = True
            q["expected_document_key"] = "sys_advanced_ocr"
            q["expected_page"] = 25
            q["expected_chunk_index"] = 24
            q["primary_keywords"] = ["quic", "udp", "tls 1.3", "0-rtt"]
            q["required_keywords"] = ["quic", "udp", "tls 1.3"]
    questions = questions + _make_new_rag_questions()
    leak_questions = _make_leak_set()
    workspace_topics, global_questions = _make_global_set()

    out = {
        "version": "3.0",
        "description": (
            "Moon AI Benchmark v3: 349 chunks (kèm nhiễu OCR giả lập), 66 câu RAG (36 cũ + 30 mới), "
            "24 câu leak set (12 leak=true + 12 leak=false), 12 câu global set + 7 chủ đề chuẩn/workspace."
        ),
        "limitations": (
            "Corpus vẫn là dữ liệu tự sinh có kiểm soát (dù đã mở rộng lên 349 chunks và mô phỏng nhiễu OCR); "
            "mẫu nhỏ (66 câu RAG, 24 câu leak, 12 câu global) và chạy trên LLM cục bộ 8B."
        ),
        "workspaces": workspaces,
        "questions": questions,
        "leak_questions": leak_questions,
        "workspace_topics": workspace_topics,
        "global_questions": global_questions,
    }

    OUT_DATASET.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Wrote {OUT_DATASET}: total_chunks={total_chunks}, "
        f"rag_questions={len(questions)}, leak_questions={len(leak_questions)}, "
        f"global_questions={len(global_questions)}"
    )


if __name__ == "__main__":
    main()
