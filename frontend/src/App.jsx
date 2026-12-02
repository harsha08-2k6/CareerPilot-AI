import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { ToastProvider } from "@/context/ToastContext";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DiscoverJobsPage } from "@/pages/DiscoverJobsPage";
import { RecommendedJobsPage } from "@/pages/RecommendedJobsPage";
import { ResumeStudioPage } from "@/pages/ResumeStudioPage";
import { ATSCheckerPage } from "@/pages/ATSCheckerPage";
import { ApplicationsPage } from "@/pages/ApplicationsPage";
import { AutoApplyPage } from "@/pages/AutoApplyPage";
import { InterviewPrepPage } from "@/pages/InterviewPrepPage";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { CareerProfilePage } from "@/pages/CareerProfilePage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15000,
    },
  },
});

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 text-sm text-slate-400">
        Loading CareerPilot AI...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <BrowserRouter>
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route path="/register" element={<RegisterPage />} />
                <Route
                  path="/"
                  element={
                    <ProtectedRoute>
                      <DashboardLayout />
                    </ProtectedRoute>
                  }
                >
                  <Route index element={<DashboardPage />} />
                  <Route path="career-profile" element={<CareerProfilePage />} />
                  <Route path="discover" element={<DiscoverJobsPage />} />
                  <Route path="recommended" element={<RecommendedJobsPage />} />
                  <Route path="resume-studio" element={<ResumeStudioPage />} />
                  <Route path="ats-checker" element={<ATSCheckerPage />} />
                  <Route path="applications" element={<ApplicationsPage />} />
                  <Route path="auto-apply" element={<AutoApplyPage />} />
                  <Route path="interview-prep" element={<InterviewPrepPage />} />
                  <Route path="analytics" element={<AnalyticsPage />} />
                  <Route path="settings" element={<SettingsPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </BrowserRouter>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
