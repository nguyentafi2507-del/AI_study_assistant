"use client";

import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "react-hot-toast";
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
          duration: 4000,
          style: {
            background: "#14143a",
            color: "#eeeaff",
            border: "1px solid rgba(150,130,255,0.25)",
            fontSize: "16px",
            padding: "14px 18px",
          },
          success: { style: { border: "1px solid rgba(34,197,94,0.5)" } },
          error: { style: { border: "1px solid rgba(239,68,68,0.5)" } },
        }}
      />
    </QueryClientProvider>
  );
}
