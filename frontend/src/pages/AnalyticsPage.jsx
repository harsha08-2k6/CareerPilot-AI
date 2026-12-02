import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import { api } from "@/services/api";
import { Card, Skeleton } from "@/components/ui";

const COLORS = ["#6366f1", "#10b981", "#f59e0b", "#ec4899", "#06b6d4", "#f43f5e"];

export function AnalyticsPage() {
  const { data: appStats, isLoading: l1 } = useQuery({
    queryKey: ["analytics-apps"],
    queryFn: async () => (await api.get("/api/analytics/applications")).data,
  });

  const { data: matchStats, isLoading: l2 } = useQuery({
    queryKey: ["analytics-match"],
    queryFn: async () => (await api.get("/api/analytics/match-performance")).data,
  });

  if (l1 || l2) {
    return (
      <div className="grid gap-6 md:grid-cols-2">
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Career Analytics</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Visualize your application funnel, match score distribution, and top skill gaps.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-4 text-base font-semibold">Applications by Status</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={appStats?.by_status || []}>
                <XAxis dataKey="status" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <h2 className="mb-4 text-base font-semibold">Match Score Distribution</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={matchStats?.by_category || []}
                  dataKey="count"
                  nameKey="category"
                  cx="50%"
                  cy="50%"
                  outerRadius={85}
                  label
                >
                  {(matchStats?.by_category || []).map((_, idx) => (
                    <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card>
        <h2 className="mb-3 text-base font-semibold">Top Missing Skills Across Discovered Jobs</h2>
        {(matchStats?.top_missing_skills || []).length === 0 ? (
          <div className="text-xs text-slate-500">No skill gaps recorded yet.</div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-5">
            {matchStats.top_missing_skills.map((item) => (
              <div key={item.skill} className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                <div className="font-semibold">{item.skill}</div>
                <div className="mt-1 text-slate-500">Requested in {item.count} jobs</div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
