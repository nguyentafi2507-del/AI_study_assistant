import { create } from "zustand";
import { persist } from "zustand/middleware";
import { User } from "@/types/auth";
import { authStorage } from "@/lib/auth";

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  setUser: (user: User) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      isAuthenticated: false,
      setUser: (user) => set({ user, isAuthenticated: true }),
      logout: () => {
        authStorage.clearTokens();
        set({ user: null, isAuthenticated: false });
      },
    }),
    {
      name: "asa-auth",
      partialize: (state) => ({ user: state.user, isAuthenticated: state.isAuthenticated }),
    }
  )
);
