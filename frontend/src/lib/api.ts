import axios from "axios";
import toast from "react-hot-toast";
import { authStorage } from "./auth";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 75000,
});

// Request interceptor — attach access token
api.interceptors.request.use(
  (config) => {
    const token = authStorage.getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    if (typeof FormData !== "undefined" && config.data instanceof FormData) {
      // Để trình duyệt tự gắn multipart/form-data kèm boundary chính xác
      delete config.headers["Content-Type"];
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor — handle 401, refresh token
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

// Các endpoint auth: lỗi 401 ở đây là sai thông tin, không phải token hết hạn
const AUTH_URLS = ["/auth/login", "/auth/register", "/auth/refresh"];
let lastWakeToastAt = 0;

api.interceptors.response.use(
  (response) => {
    toast.dismiss("server-waking");
    return response;
  },
  async (error) => {
    const originalRequest = error.config;
    const isAuthRequest = AUTH_URLS.some((u) => originalRequest?.url?.includes(u));

    if (error.response?.status === 401 && !originalRequest._retry && !isAuthRequest) {
      originalRequest._retry = true;
      const refreshToken = authStorage.getRefreshToken();

      if (refreshToken) {
        try {
          const { data } = await axios.post(`${API_URL}/auth/refresh`, {
            refresh_token: refreshToken,
          });
          authStorage.setTokens(data.access_token, data.refresh_token);
          originalRequest.headers.Authorization = `Bearer ${data.access_token}`;
          return api(originalRequest);
        } catch {
          authStorage.clearTokens();
          window.location.href = "/login";
        }
      } else {
        authStorage.clearTokens();
        window.location.href = "/login";
      }
    }

    // B3/B7: Xử lý server đang thức dậy trên Render Free (502/503/504/network/timeout) cho GET và Auth (login)
    const status = error.response?.status;
    const isColdStartOrBusy = !error.response || status === 502 || status === 503 || status === 504;
    const method = (originalRequest?.method || "get").toLowerCase();
    const isLoginRetryable = method === "post" && Boolean(originalRequest?.url?.includes("/auth/login"));
    const isRemoteApi = !API_URL.includes("localhost") && !API_URL.includes("127.0.0.1");
    if (originalRequest && isColdStartOrBusy && isRemoteApi && (method === "get" || isLoginRetryable)) {
      const attempt = Number(originalRequest._coldRetry || 0);
      const maxAttempts = isLoginRetryable ? 1 : 2;
      if (attempt < maxAttempts) {
        originalRequest._coldRetry = attempt + 1;
        const retryAfterSec = Number(error.response?.headers?.["retry-after"]) || 4 * (attempt + 1);
        const now = Date.now();
        if (now - lastWakeToastAt > 15000) {
          lastWakeToastAt = now;
          toast("Máy chủ đang khởi động lại, vui lòng chờ vài giây...", {
            id: "server-waking",
            icon: "⏳",
            duration: 5000,
          });
        }
        await new Promise((r) => setTimeout(r, Math.min(8000, retryAfterSec * 1000)));
        return api(originalRequest);
      }
      toast.dismiss("server-waking");
    }

    return Promise.reject(error);
  }
);

export default api;
