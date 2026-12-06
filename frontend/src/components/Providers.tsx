"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "react-hot-toast";
import { useState } from "react";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60 * 1000,
            retry: 1,
          },
        },
      })
  );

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
