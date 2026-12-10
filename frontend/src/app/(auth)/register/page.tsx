"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Link from "next/link";
import { Eye, EyeOff, Loader2, Mail, Lock, User } from "lucide-react";
import { useState } from "react";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { useAuth } from "@/hooks/useAuth";
import { RegisterRequest } from "@/types/auth";

const schema = z.object({
  full_name: z.string().min(1, "Vui lòng nhập họ và tên"),
  email: z.string().email("Email không hợp lệ"),
  password: z.string().min(6, "Mật khẩu tối thiểu 6 ký tự"),
  confirmPassword: z.string(),
}).refine((d) => d.password === d.confirmPassword, {
  message: "Mật khẩu không khớp",
  path: ["confirmPassword"],
});

type FormData = z.infer<typeof schema>;

interface InputFieldProps {
  id: string;
  type: string;
  placeholder: string;
  icon: React.ReactNode;
  error?: string;
  rightElement?: React.ReactNode;
  registration: any;
}

function InputField({ id, type, placeholder, icon, error, rightElement, registration }: InputFieldProps) {
  return (
    <div>
      <div className="relative">
        <div className="absolute left-4 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }}>
          {icon}
        </div>
        <input
          id={id}
          type={type}
          placeholder={placeholder}
          {...registration}
          className="w-full pl-12 sm:pl-14 py-3.5 sm:py-[18px] rounded-2xl text-base sm:text-[21px] transition-all duration-200 focus:outline-none"
          style={{
            paddingRight: rightElement ? "64px" : "20px",
            background: "var(--bg-tertiary)",
            border: `1.5px solid ${error ? "var(--error)" : "var(--border-default)"}`,
            color: "var(--text-primary)",
          }}
          onFocus={(e) => { if (!error) e.target.style.borderColor = "var(--accent-from)"; }}
          onBlur={(e) => { if (!error) e.target.style.borderColor = "var(--border-default)"; }}
        />
        {rightElement && (
          <div className="absolute right-4 top-1/2 -translate-y-1/2">{rightElement}</div>
        )}
      </div>
      {error && (
        <p className="mt-2 text-[18px]" style={{ color: "var(--error)" }}>{error}</p>
      )}
    </div>
  );
}

export default function RegisterPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const { register: authRegister, isRegistering } = useAuth();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<FormData>({ resolver: zodResolver(schema) });

  const onSubmit = ({ full_name, email, password }: FormData) => {
    authRegister({ full_name, email, password } as RegisterRequest);
  };

  const labelClass = "block text-sm sm:text-[21px] font-medium mb-2 sm:mb-3";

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
          Tạo tài khoản để bắt đầu học thông minh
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
          Tạo tài khoản mới ✨
        </h2>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4 sm:space-y-6">
          {/* Full name */}
          <div>
            <label className={labelClass} style={{ color: "var(--text-secondary)" }}>
              Họ và tên
            </label>
            <InputField
              id="register-fullname"
              type="text"
              placeholder="Nguyễn Văn A"
              icon={<User size={24} />}
              error={errors.full_name?.message}
              registration={register("full_name")}
            />
          </div>

          {/* Email */}
          <div>
            <label className={labelClass} style={{ color: "var(--text-secondary)" }}>
              Email
            </label>
            <InputField
              id="register-email"
              type="email"
              placeholder="you@example.com"
              icon={<Mail size={24} />}
              error={errors.email?.message}
              registration={register("email")}
            />
          </div>

          {/* Password */}
          <div>
            <label className={labelClass} style={{ color: "var(--text-secondary)" }}>
              Mật khẩu
            </label>
            <InputField
              id="register-password"
              type={showPassword ? "text" : "password"}
              placeholder="Tối thiểu 6 ký tự"
              icon={<Lock size={24} />}
              error={errors.password?.message}
              registration={register("password")}
              rightElement={
                <button type="button" onClick={() => setShowPassword(!showPassword)}
                  style={{ color: "var(--text-muted)" }}>
                  {showPassword ? <EyeOff size={24} /> : <Eye size={24} />}
                </button>
              }
            />
          </div>

          {/* Confirm Password */}
          <div>
            <label className={labelClass} style={{ color: "var(--text-secondary)" }}>
              Xác nhận mật khẩu
            </label>
            <InputField
              id="register-confirm"
              type={showConfirm ? "text" : "password"}
              placeholder="Nhập lại mật khẩu"
              icon={<Lock size={24} />}
              error={errors.confirmPassword?.message}
              registration={register("confirmPassword")}
              rightElement={
                <button type="button" onClick={() => setShowConfirm(!showConfirm)}
                  style={{ color: "var(--text-muted)" }}>
                  {showConfirm ? <EyeOff size={24} /> : <Eye size={24} />}
                </button>
              }
            />
          </div>

          {/* Submit */}
          <button
            id="register-submit"
            type="submit"
            disabled={isRegistering}
            className="w-full py-3.5 sm:py-[18px] rounded-2xl font-semibold text-base sm:text-[21px] text-white transition-all duration-200 flex items-center justify-center gap-3 mt-3 hover:brightness-110"
            style={{
              background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
              opacity: isRegistering ? 0.7 : 1,
              cursor: isRegistering ? "not-allowed" : "pointer",
              boxShadow: isRegistering ? "none" : "0 8px 28px rgba(124,58,237,0.35)",
            }}
          >
            {isRegistering ? (
              <>
                <Loader2 size={24} className="animate-spin-slow" />
                Đang tạo tài khoản...
              </>
            ) : (
              "Tạo tài khoản"
            )}
          </button>
        </form>

        <p className="mt-6 sm:mt-8 text-center text-sm sm:text-[19px]" style={{ color: "var(--text-muted)" }}>
          Đã có tài khoản?{" "}
          <Link href="/login" className="font-semibold hover:underline" style={{ color: "var(--accent-from)" }}>
            Đăng nhập
          </Link>
        </p>
      </div>
    </div>
  );
}