import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, tokenStore } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string, name: string) => Promise<User>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(Boolean(tokenStore.get()));
  const qc = useQueryClient();

  const refresh = useCallback(async () => {
    if (!tokenStore.get()) return;
    try {
      setUser(await api.me());
    } catch {
      tokenStore.clear();
      setUser(null);
    }
  }, []);

  useEffect(() => {
    refresh().finally(() => setLoading(false));
  }, [refresh]);

  // Вхід або вихід в іншій вкладці змінює спільний токен: ця вкладка одразу показує актуальний акаунт
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== null && e.key !== tokenStore.key) return;
      qc.clear();
      if (tokenStore.get()) refresh();
      else setUser(null);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [qc, refresh]);

  const accept = (token: string, u: User) => {
    tokenStore.set(token);
    qc.clear();
    setUser(u);
    return u;
  };

  const value: AuthState = {
    user,
    loading,
    login: async (email, password) => {
      const r = await api.login(email, password);
      return accept(r.access_token, r.user);
    },
    register: async (email, password, name) => {
      const r = await api.register(email, password, name);
      return accept(r.access_token, r.user);
    },
    logout: () => {
      tokenStore.clear();
      qc.clear();
      setUser(null);
    },
    refresh,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
