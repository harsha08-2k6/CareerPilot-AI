import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Rocket, Lock, Mail } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { Button, Card } from "@/components/ui";
import { api } from "@/services/api";

export function LoginPage() {
  const { login } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const [forgotOpen, setForgotOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await login(email, password);
      toast("Welcome back to CareerPilot AI!", "success");
      navigate("/");
    } catch (err) {
      const msg = err?.response?.data?.detail || "Invalid credentials";
      toast(msg, "error");
    } finally {
      setLoading(false);
    }
  };

  const requestReset = async () => {
    try {
      const res = await api.post("/api/auth/forgot-password", { email: resetEmail });
      toast(res.data.message, "info");
      if (res.data.dev_reset_token) {
        setResetToken(res.data.dev_reset_token);
      }
    } catch {
      toast("Failed to request password reset", "error");
    }
  };

  const confirmReset = async () => {
    try {
      await api.post("/api/auth/reset-password", { token: resetToken, new_password: newPassword });
      toast("Password reset! You can now sign in.", "success");
      setForgotOpen(false);
    } catch {
      toast("Invalid or expired reset token", "error");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4 text-slate-100">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/30">
            <Rocket className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight">Sign in to CareerPilot AI</h1>
          <p className="mt-1 text-sm text-slate-400">Your intelligent internship &amp; job automation assistant</p>
        </div>

        <Card className="border-slate-800 bg-slate-900/90">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Email</label>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@university.edu"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>
            <div className="flex justify-end">
              <button type="button" onClick={() => setForgotOpen(true)} className="text-xs text-indigo-400 hover:underline">
                Forgot password?
              </button>
            </div>
            <Button type="submit" disabled={loading} className="w-full">
              {loading ? "Signing in..." : "Sign In"}
            </Button>
          </form>

          <div className="mt-4 text-center text-xs text-slate-400">
            Don&apos;t have an account?{" "}
            <Link to="/register" className="font-medium text-indigo-400 hover:underline">
              Create one
            </Link>
          </div>
        </Card>
      </div>

      {forgotOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="w-full max-w-md border-slate-800 bg-slate-900">
            <h2 className="text-lg font-semibold">Reset Password</h2>
            <div className="mt-4 space-y-3">
              <input
                type="email"
                placeholder="Account email"
                value={resetEmail}
                onChange={(e) => setResetEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
              />
              <Button variant="secondary" size="sm" onClick={requestReset}>Generate Reset Token</Button>
              {resetToken && (
                <>
                  <input
                    type="text"
                    placeholder="Reset token"
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs"
                  />
                  <input
                    type="password"
                    placeholder="New password (min 8 chars)"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  />
                  <Button size="sm" onClick={confirmReset}>Set New Password</Button>
                </>
              )}
              <div className="flex justify-end pt-2">
                <Button variant="ghost" size="sm" onClick={() => setForgotOpen(false)}>Close</Button>
              </div>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
