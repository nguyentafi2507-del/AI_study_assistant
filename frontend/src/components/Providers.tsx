"use client";

import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast, { ToastBar, Toaster } from "react-hot-toast";
import { X } from "lucide-react";
import { useEffect, useState } from "react";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(() => {
    const client = new QueryClient({
      mutationCache: new MutationCache({
        onSuccess: () => {
          // Tự động làm mới toàn bộ dữ liệu đang hiển thị & đánh dấu stale mọi cache khi có thao tác thêm/sửa/xóa
          void client.invalidateQueries({ refetchType: "all" });
        },
      }),
      defaultOptions: {
        queries: {
          staleTime: 10 * 1000,
          refetchOnWindowFocus: true,
          retry: 1,
        },
      },
    });
    return client;
  });

  useEffect(() => {
    if (typeof window !== "undefined" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      {children}
      <Toaster
        position="top-right"
        toastOptions={{
          duration: 4500,
          style: {
            background: "#14143a",
            color: "#eeeaff",
            border: "1px solid rgba(150,130,255,0.28)",
            fontSize: "14px",
            padding: "10px 14px",
            maxWidth: "420px",
          },
          success: { style: { border: "1px solid rgba(34,197,94,0.5)" } },
          error: { style: { border: "1px solid rgba(239,68,68,0.5)" } },
        }}
      >
        {(t) => (
          <ToastBar toast={t}>
            {({ icon, message }) => (
              <div className="flex items-center gap-2.5 w-full">
                {icon}
                <div className="flex-1 text-sm leading-snug">{message}</div>
                {t.type !== "loading" && (
                  <button
                    type="button"
                    onClick={() => toast.dismiss(t.id)}
                    title="Đóng thông báo"
                    aria-label="Đóng thông báo"
                    className="p-1 rounded-md opacity-70 hover:opacity-100 hover:bg-white/10 transition flex-shrink-0 cursor-pointer"
                    style={{ color: "#c4b5fd" }}
                  >
                    <X size={14} />
                  </button>
                )}
              </div>
            )}
          </ToastBar>
        )}
      </Toaster>
    </QueryClientProvider>
  );
}
