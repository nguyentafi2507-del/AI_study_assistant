import { create } from "zustand";
import { persist } from "zustand/middleware";

interface WorkspaceUiState {
  /** ID Không gian học tập đang hoạt động — chỉ xóa khi người dùng bấm nút Thoát hoặc xóa không gian. */
  activeWorkspaceId: string | null;
  setActiveWorkspaceId: (id: string | null) => void;
  clearActiveWorkspace: () => void;
}

export const useWorkspaceStore = create<WorkspaceUiState>()(
  persist(
    (set) => ({
      activeWorkspaceId: null,
      setActiveWorkspaceId: (id) => set({ activeWorkspaceId: id }),
      clearActiveWorkspace: () => set({ activeWorkspaceId: null }),
    }),
    {
      name: "moon-active-workspace",
    }
  )
);
