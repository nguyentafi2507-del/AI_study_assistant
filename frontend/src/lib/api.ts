import axios from "axios";
import toast from "react-hot-toast";
import { authStorage } from "./auth";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 30000,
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

api.interceptors.response.use(
  (response) => response,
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

    // B3/B7: Xử lý server đang thức dậy trên Render Free (502/503/504/network) cho GET với backoff
    const status = error.response?.status;
    const isColdStartOrBusy = !error.response || status === 502 || status === 503 || status === 504;
    const method = (originalRequest?.method || "get").toLowerCase();
    if (originalRequest && isColdStartOrBusy && method === "get") {
      const attempt = Number(originalRequest._coldRetry || 0);
      if (attempt < 2) {
        originalRequest._coldRetry = attempt + 1;
        const retryAfterSec = Number(error.response?.headers?.["retry-after"]) || 3 * (attempt + 1);
        toast.loading("Máy chủ đang khởi động hoặc tạm bận, vui lòng chờ...", {
          id: "server-waking",
          duration: Math.min(12000, retryAfterSec * 1000 + 2000),
        });
        await new Promise((r) => setTimeout(r, Math.min(10000, retryAfterSec * 1000)));
        return api(originalRequest).finally(() => toast.dismiss("server-waking"));
      }
    }

    return Promise.reject(error);
  }
);

export default api;
