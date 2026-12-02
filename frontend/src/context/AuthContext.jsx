import React, { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/services/api";

const AuthContext = createContext(undefined);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    const token = localStorage.getItem("cp_access_token");
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await api.get("/api/auth/me");
      setUser(res.data);
    } catch {
      localStorage.removeItem("cp_access_token");
      localStorage.removeItem("cp_refresh_token");
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const login = async (email, password) => {
    const res = await api.post("/api/auth/login", { email, password });
    localStorage.setItem("cp_access_token", res.data.access_token);
    localStorage.setItem("cp_refresh_token", res.data.refresh_token);
    await refreshUser();
  };

  const register = async (email, password, fullName) => {
    await api.post("/api/auth/register", { email, password, full_name: fullName });
    await login(email, password);
  };

  const logout = async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      // ignore
    }
    localStorage.removeItem("cp_access_token");
    localStorage.removeItem("cp_refresh_token");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
