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
          // Chỉ refetch các query đang hiển thị trên màn hình; query nền chỉ đánh dấu stale để tránh gọi API hàng loạt gây 429
          void client.invalidateQueries({ refetchType: "active" });
        },
      }),
      defaultOptions: {
        queries: {
          staleTime: 30 * 1000,
          refetchOnWindowFocus: false,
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
        containerStyle={{
          top: "calc(0.75rem + env(safe-area-inset-top))",
          left: 12,
          right: 12,
          zIndex: 99999,
        }}
        toastOptions={{
          duration: 4500,
          style: {
            background: "#14143a",
            color: "#eeeaff",
            border: "1px solid rgba(150,130,255,0.28)",
            fontSize: "13px",
            padding: "10px 12px",
            maxWidth: "min(400px, calc(100vw - 24px))",
            width: "100%",
          },
          success: { style: { border: "1px solid rgba(34,197,94,0.5)" } },
          error: { style: { border: "1px solid rgba(239,68,68,0.5)" } },
        }}
      >
        {(t) => (
          <ToastBar toast={t}>
            {({ icon, message }) => (
              <div className="flex items-center gap-2.5 w-full min-w-0">
                <div className="flex-shrink-0">{icon}</div>
                <div className="flex-1 text-xs sm:text-sm leading-snug break-words min-w-0">{message}</div>
                {t.type !== "loading" && (
                  <button
                    type="button"
                    onClick={() => toast.dismiss(t.id)}
                    title="Đóng thông báo"
                    aria-label="Đóng thông báo"
                    className="w-7 h-7 flex items-center justify-center rounded-lg opacity-75 hover:opacity-100 hover:bg-white/10 transition flex-shrink-0 cursor-pointer"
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
