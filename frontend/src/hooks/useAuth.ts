import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import api from "@/lib/api";
import { authStorage } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import { LoginRequest, RegisterRequest, TokenResponse, User } from "@/types/auth";
import toast from "react-hot-toast";

function getErrorMessage(error: any, fallback: string): string {
  if (!error?.response) return "Không kết nối được tới máy chủ";
  const detail = error.response.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail[0]?.msg ?? fallback;
  return fallback;
}

export function useAuth() {
  const router = useRouter();
  const { user, isAuthenticated, setUser, logout: storeLogout } = useAuthStore();

  const loginMutation = useMutation({
    mutationFn: async (data: LoginRequest): Promise<TokenResponse> => {
      const res = await api.post<TokenResponse>("/auth/login", data);
      return res.data;
    },
    onSuccess: async (data) => {
      authStorage.setTokens(data.access_token, data.refresh_token);
      // Fetch user profile
      const userRes = await api.get<User>("/auth/me");
      setUser(userRes.data);
      toast.success("Đăng nhập thành công!");
      router.push("/chat");
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Đăng nhập thất bại"));
    },
  });

  const registerMutation = useMutation({
    mutationFn: async (data: RegisterRequest): Promise<User> => {
      const res = await api.post<User>("/auth/register", data);
      return res.data;
    },
    onSuccess: () => {
      toast.success("Đăng ký thành công! Vui lòng đăng nhập.");
      router.push("/login");
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Đăng ký thất bại"));
    },
  });

  const logout = async () => {
    try {
      const refreshToken = authStorage.getRefreshToken();
      if (refreshToken) {
        await api.post("/auth/logout", { refresh_token: refreshToken });
      }
    } catch {}
    storeLogout();
    router.push("/login");
    toast.success("Đã đăng xuất");
  };

  return {
    user,
    isAuthenticated,
    login: loginMutation.mutate,
    loginAsync: loginMutation.mutateAsync,
    isLoggingIn: loginMutation.isPending,
    register: registerMutation.mutate,
    isRegistering: registerMutation.isPending,
    logout,
  };
}
