"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Link from "next/link";
import { Eye, EyeOff, Loader2, Mail, Lock } from "lucide-react";
import { useEffect, useState } from "react";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { useAuth } from "@/hooks/useAuth";
import { LoginRequest } from "@/types/auth";

const schema = z.object({
  email: z.string().email("Email không hợp lệ"),
  password: z.string().min(1, "Vui lòng nhập mật khẩu"),
});

type FormData = z.infer<typeof schema>;

export default function LoginPage() {
  const [showPassword, setShowPassword] = useState(false);
  const { login, isLoggingIn } = useAuth();

  // Đánh thức sẵn backend Render Free ngay khi mở trang đăng nhập để tránh cold-start timeout
  useEffect(() => {
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "";
    if (!apiBase) return;
    const healthUrl = apiBase.replace(/\/api\/v1\/?$/, "") + "/health";
    fetch(healthUrl, { method: "GET", mode: "cors" }).catch(() => {});
  }, []);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<FormData>({ resolver: zodResolver(schema) });

  const onSubmit = (data: FormData) => {
    login(data as LoginRequest);
  };

  return (
    <div className="animate-fade-in">
      {/* Logo */}
      <div className="text-center mb-6 sm:mb-10">
        <MoonLogo size={84} className="mb-4 sm:mb-6" priority />
        <h1 className="text-3xl sm:text-[36px] leading-tight font-bold gradient-text">
          Moon
        </h1>
        <p className="text-xs sm:text-sm tracking-widest uppercase mt-1" style={{ color: "var(--text-muted)" }}>
          AI Study Assistant
        </p>
        <p className="mt-2 sm:mt-3 text-base sm:text-[21px]" style={{ color: "var(--text-secondary)" }}>
          Đăng nhập để tiếp tục học tập
        </p>
      </div>

      {/* Card */}
      <div
        className="rounded-3xl p-5 sm:p-10 md:p-12"
        style={{
          background: "var(--bg-secondary)",
          border: "1px solid var(--border-default)",
          boxShadow: "0 25px 60px rgba(124,58,237,0.18)",
        }}
      >
        <h2 className="text-2xl sm:text-[30px] font-semibold mb-6 sm:mb-8" style={{ color: "var(--text-primary)" }}>
          Chào mừng trở lại 👋
        </h2>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5 sm:space-y-7">
          {/* Email */}
          <div>
            <label className="block text-sm sm:text-[21px] font-medium mb-2 sm:mb-3" style={{ color: "var(--text-secondary)" }}>
              Email
            </label>
            <div className="relative">
              <div className="absolute left-3.5 sm:left-4 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }}>
                <Mail size={20} />
              </div>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                placeholder="you@example.com"
                {...register("email")}
                className="w-full pl-11 sm:pl-14 pr-4 sm:pr-5 py-3.5 sm:py-[18px] rounded-2xl text-base sm:text-[21px] transition-all duration-200 focus:outline-none"
                style={{
                  background: "var(--bg-tertiary)",
                  border: `1.5px solid ${errors.email ? "var(--error)" : "var(--border-default)"}`,
                  color: "var(--text-primary)",
                }}
                onFocus={(e) => {
                  if (!errors.email) e.target.style.borderColor = "var(--accent-from)";
                }}
                onBlur={(e) => {
                  if (!errors.email) e.target.style.borderColor = "var(--border-default)";
                }}
              />
            </div>
            {errors.email && (
              <p className="mt-2 text-[18px]" style={{ color: "var(--error)" }}>
                {errors.email.message}
              </p>
            )}
          </div>

          {/* Password */}
          <div>
            <label className="block text-sm sm:text-[21px] font-medium mb-2 sm:mb-3" style={{ color: "var(--text-secondary)" }}>
              Mật khẩu
            </label>
            <div className="relative">
              <div className="absolute left-3.5 sm:left-4 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }}>
                <Lock size={20} />
              </div>
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                placeholder="••••••••"
                {...register("password")}
                className="w-full pl-11 sm:pl-14 pr-14 sm:pr-16 py-3.5 sm:py-[18px] rounded-2xl text-base sm:text-[21px] transition-all duration-200 focus:outline-none"
                style={{
                  background: "var(--bg-tertiary)",
                  border: `1.5px solid ${errors.password ? "var(--error)" : "var(--border-default)"}`,
                  color: "var(--text-primary)",
                }}
                onFocus={(e) => {
                  if (!errors.password) e.target.style.borderColor = "var(--accent-from)";
                }}
                onBlur={(e) => {
                  if (!errors.password) e.target.style.borderColor = "var(--border-default)";
                }}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-4 top-1/2 -translate-y-1/2 transition-colors"
                style={{ color: "var(--text-muted)" }}
              >
                {showPassword ? <EyeOff size={24} /> : <Eye size={24} />}
              </button>
            </div>
            {errors.password && (
              <p className="mt-2 text-[18px]" style={{ color: "var(--error)" }}>
                {errors.password.message}
              </p>
            )}
          </div>

          {/* Submit */}
          <button
            id="login-submit"
            type="submit"
            disabled={isLoggingIn}
            className="w-full py-3.5 sm:py-[18px] rounded-2xl font-semibold text-base sm:text-[21px] text-white transition-all duration-200 flex items-center justify-center gap-3 mt-3 hover:brightness-110"
            style={{
              background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
              opacity: isLoggingIn ? 0.7 : 1,
              cursor: isLoggingIn ? "not-allowed" : "pointer",
              boxShadow: isLoggingIn ? "none" : "0 8px 28px rgba(124,58,237,0.35)",
            }}
          >
            {isLoggingIn ? (
              <>
                <Loader2 size={24} className="animate-spin-slow" />
                Đang đăng nhập...
              </>
            ) : (
              "Đăng nhập"
            )}
          </button>
        </form>

        {/* Footer */}
        <p className="mt-6 sm:mt-8 text-center text-sm sm:text-[19px]" style={{ color: "var(--text-muted)" }}>
          Chưa có tài khoản?{" "}
          <Link
            href="/register"
            className="font-semibold transition-colors hover:underline"
            style={{ color: "var(--accent-from)" }}
          >
            Đăng ký ngay
          </Link>
        </p>
      </div>
    </div>
  );
}