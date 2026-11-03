"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/store/authStore";
import { authStorage } from "@/lib/auth";
import { Sidebar } from "@/components/layout/Sidebar";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();
  const [mounted, setMounted] = useState(false);

  // Chỉ kiểm tra đăng nhập sau khi đã mount ở client
  useEffect(() => {
    setMounted(true);
  }, []);

  const authed = mounted && (isAuthenticated || authStorage.isAuthenticated());

  useEffect(() => {
    if (mounted && !authed) {
      router.replace("/login");
    }
  }, [mounted, authed, router]);

  // Server và lần render đầu của client giống hệt nhau: một khung nền trống
  if (!authed) {
    return (
      <div className="h-screen" style={{ background: "var(--bg-primary)" }} />
    );
  }

  return (
    <div className="h-screen flex overflow-hidden" style={{ background: "var(--bg-primary)" }}>
      <Sidebar />
      <main className="flex-1 overflow-hidden">
        {children}
      </main>
    </div>
  );
}