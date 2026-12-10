"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Bookmark, Brain, Calendar as CalendarIcon, DatabaseBackup, Sparkles } from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { GlobalSearchButton, NotificationBell } from "@/components/layout/GlobalUtilities";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { CalendarGoalsTab } from "@/components/workspace/CalendarGoalsTab";
import { BookmarksTab } from "@/components/workspace/BookmarksTab";
import { MemoryTab } from "@/components/workspace/MemoryTab";
import { DataManagementTab } from "@/components/workspace/DataManagementTab";

type TabId = "schedule" | "bookmarks" | "memory" | "data";

const TABS: { id: TabId; label: string; icon: typeof CalendarIcon }[] = [
  { id: "schedule", label: "Lịch & Mục tiêu", icon: CalendarIcon },
  { id: "bookmarks", label: "Đánh dấu", icon: Bookmark },
  { id: "memory", label: "Bộ nhớ AI", icon: Brain },
  { id: "data", label: "Dữ liệu", icon: DatabaseBackup },
];

function resolveTabFromQuery(raw: string | null): { tab: TabId; anchor?: string } {
  const key = (raw || "").toLowerCase().trim();
  if (key === "calendar" || key === "schedule") return { tab: "schedule" };
  if (key === "goals") return { tab: "schedule", anchor: "goals-section" };
  if (key === "bookmarks") return { tab: "bookmarks" };
  if (key === "memory") return { tab: "memory" };
  if (key === "trash" || key === "data") return { tab: "data", anchor: key === "trash" ? "trash-section" : undefined };
  if (key === "backup") return { tab: "data", anchor: "backup-section" };
  return { tab: "schedule" };
}

function WorkspaceContent() {
  const router = useRouter();
  const params = useSearchParams();
  const rawTab = params.get("tab");
  const resolved = resolveTabFromQuery(rawTab);
  const [tab, setTab] = useState<TabId>(resolved.tab);

  useEffect(() => {
    const next = resolveTabFromQuery(rawTab);
    setTab(next.tab);
    if (next.anchor) {
      const t = setTimeout(() => {
        document.getElementById(next.anchor!)?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 80);
      return () => clearTimeout(t);
    }
  }, [rawTab]);

  const handleSelectTab = (nextTab: TabId) => {
    setTab(nextTab);
    router.replace(`/workspace?tab=${nextTab}`, { scroll: false });
  };

  return (
    <div className="h-dvh flex night-sky overflow-hidden">
      <Sidebar variant="home" />

      <main className="flex-1 overflow-y-auto min-w-0">
        <header
          className="flex items-center justify-between gap-2 sm:gap-4 pl-16 lg:pl-6 pr-3 sm:pr-6 py-3 sticky top-0 z-10 safe-top"
          style={{
            background: "rgba(8, 8, 24, 0.72)",
            backdropFilter: "blur(12px)",
            borderBottom: "1px solid var(--border-subtle)",
          }}
        >
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Sparkles size={18} color="#c4b5fd" className="flex-shrink-0" />
              <h1 className="text-base font-bold truncate" style={{ color: "var(--text-primary)" }}>
                Trung tâm học tập Moon
              </h1>
            </div>
            <p className="text-[11px] mt-0.5 truncate" style={{ color: "var(--text-muted)" }}>
              Quản lý lịch học, mục tiêu, đánh dấu, bộ nhớ AI và dữ liệu cho toàn bộ tài khoản.
            </p>
          </div>
          <div className="flex items-center gap-2.5 flex-shrink-0">
            <GlobalSearchButton />
            <NotificationBell />
            <UserAvatarButton size={34} triggerVariant="topbar" />
          </div>
        </header>

        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
          {/* Thanh chuyển 4 Tab tinh gọn */}
          <div className="flex overflow-x-auto sm:flex-wrap gap-2 pb-1 -mx-1 px-1">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => handleSelectTab(t.id)}
                  className="inline-flex items-center gap-2 px-3.5 sm:px-4 min-h-[44px] py-2 rounded-xl text-xs sm:text-sm font-medium transition-all flex-shrink-0 cursor-pointer"
                  style={
                    active
                      ? {
                          background: "linear-gradient(135deg, rgba(109,94,252,0.42), rgba(160,107,255,0.22))",
                          border: "1px solid rgba(160,140,255,0.45)",
                          color: "var(--text-primary)",
                          boxShadow: "0 4px 16px rgba(109,94,252,0.25)",
                        }
                      : {
                          background: "rgba(13,13,38,0.65)",
                          border: "1px solid var(--border-subtle)",
                          color: "var(--text-secondary)",
                        }
                  }
                >
                  <Icon size={15} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
                  {t.label}
                </button>
              );
            })}
          </div>

          {/* Chỉ mount component của tab đang mở (lazy loading API) */}
          {tab === "schedule" && <CalendarGoalsTab />}
          {tab === "bookmarks" && <BookmarksTab />}
          {tab === "memory" && <MemoryTab />}
          {tab === "data" && <DataManagementTab />}
        </div>
      </main>
    </div>
  );
}

export default function WorkspacePage() {
  return (
    <Suspense
      fallback={
        <div className="h-full flex items-center justify-center night-sky text-xs" style={{ color: "var(--text-muted)" }}>
          Đang tải Trung tâm học tập...
        </div>
      }
    >
      <WorkspaceContent />
    </Suspense>
  );
}
