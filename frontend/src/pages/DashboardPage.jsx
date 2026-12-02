import React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Briefcase,
  Sparkles,
  Send,
  CalendarClock,
  Award,
  Target,
  ArrowRight,
  Bot,
  Lightbulb,
  Clock,
} from "lucide-react";
import { api } from "@/services/api";
import { Badge, Button, Card, Skeleton } from "@/components/ui";

export function DashboardPage() {
  const { data: dash, isLoading } = useQuery({
    queryKey: ["dashboard-analytics"],
    queryFn: async () => (await api.get("/api/analytics/dashboard")).data,
  });

  const { data: recommended = [] } = useQuery({
    queryKey: ["recommended-top"],
    queryFn: async () => (await api.get("/api/jobs/recommended?min_score=60")).data,
  });

  const { data: recentJobs = [] } = useQuery({
    queryKey: ["recent-jobs"],
    queryFn: async () => (await api.get("/api/jobs?limit=5")).data,
  });

  const { data: applications = [] } = useQuery({
    queryKey: ["applications-recent"],
    queryFn: async () => (await api.get("/api/applications")).data,
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  const cards = dash?.cards || {};
  const autoStatus = dash?.auto_apply_status || {};

  const kpis = [
    { label: "Total Jobs Discovered", value: cards.total_jobs_discovered ?? 0, icon: Briefcase, color: "text-sky-400" },
    { label: "Jobs Matching Resume", value: cards.jobs_matching_resume ?? 0, icon: Sparkles, color: "text-indigo-400" },
    { label: "Applications Submitted", value: cards.applications_submitted ?? 0, icon: Send, color: "text-emerald-400" },
    { label: "Interviews Scheduled", value: cards.interviews_scheduled ?? 0, icon: CalendarClock, color: "text-amber-400" },
    { label: "Offers Received", value: cards.offers_received ?? 0, icon: Award, color: "text-pink-400" },
    { label: "Average Match Score", value: `${cards.average_match_score ?? 0}%`, icon: Target, color: "text-violet-400" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Career Command Center</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Real-time overview of your discovered opportunities, resume match performance, and application pipeline.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link to="/resume-studio">
            <Button variant="outline" size="sm">Upload Resume</Button>
          </Link>
          <Link to="/discover">
            <Button size="sm">Discover Jobs</Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label} className="flex flex-col justify-between p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{k.label}</span>
                <Icon className={`h-4 w-4 ${k.color}`} />
              </div>
              <div className="mt-3 text-2xl font-bold">{k.value}</div>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold">Best Matching Opportunities</h2>
            <Link to="/recommended" className="flex items-center gap-1 text-xs font-medium text-indigo-400 hover:underline">
              View all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {recommended.length === 0 ? (
            <div className="py-8 text-center text-sm text-slate-500">
              Upload your resume and run Job Discovery to see personalized matches.
            </div>
          ) : (
            <div className="space-y-3">
              {recommended.slice(0, 4).map((job) => (
                <div
                  key={job.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800"
                >
                  <div>
                    <div className="font-medium">{job.title}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {job.company} • {job.location} • {job.work_mode}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={job.match && job.match.overall_score >= 75 ? "success" : "info"}>
                      {job.match?.overall_score ?? 0}% {job.match?.category}
                    </Badge>
                    <Link to="/recommended">
                      <Button size="sm" variant="outline">Review</Button>
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-6">
          <Card>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-indigo-400" />
                <h2 className="text-base font-semibold">Auto-Apply Status</h2>
              </div>
              <Badge variant={autoStatus.enabled && !autoStatus.paused ? "success" : "default"}>
                {autoStatus.enabled ? (autoStatus.paused ? "Paused" : "Active") : "OFF"}
              </Badge>
            </div>
            <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
              Minimum Match Threshold: <span className="font-semibold text-slate-300">{autoStatus.min_match_score ?? 75}%</span>
            </p>
            <div className="mt-4">
              <Link to="/auto-apply">
                <Button size="sm" variant="outline" className="w-full">Manage Automation</Button>
              </Link>
            </div>
          </Card>

          <Card>
            <div className="mb-3 flex items-center gap-2">
              <Clock className="h-4 w-4 text-amber-400" />
              <h2 className="text-base font-semibold">Upcoming Deadlines</h2>
            </div>
            {(dash?.upcoming_deadlines || []).length === 0 ? (
              <div className="text-xs text-slate-500">No upcoming deadlines tracked yet.</div>
            ) : (
              <div className="space-y-2.5">
                {dash.upcoming_deadlines.slice(0, 4).map((d) => (
                  <div key={d.id} className="flex items-center justify-between text-xs">
                    <div className="min-w-0 pr-2">
                      <div className="truncate font-medium">{d.title}</div>
                      <div className="text-slate-500">{d.company}</div>
                    </div>
                    <Badge variant={d.days_left !== null && d.days_left <= 5 ? "warning" : "default"}>
                      {d.days_left !== null ? `${d.days_left}d left` : "Open"}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold">Application Activity</h2>
            <Link to="/applications" className="text-xs text-indigo-400 hover:underline">Open Kanban</Link>
          </div>
          {applications.length === 0 ? (
            <div className="text-xs text-slate-500">No applications tracked yet.</div>
          ) : (
            <div className="space-y-2.5">
              {applications.slice(0, 5).map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded-lg bg-slate-100/60 px-3 py-2 text-xs dark:bg-slate-800/50">
                  <div>
                    <div className="font-medium">{a.job_title}</div>
                    <div className="text-slate-500">{a.company}</div>
                  </div>
                  <Badge variant={a.status === "Offer" || a.status === "Interview" ? "success" : "info"}>{a.status}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <div className="mb-3 flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-amber-400" />
            <h2 className="text-base font-semibold">Resume Improvement Suggestions</h2>
          </div>
          {(dash?.resume_suggestions || []).length === 0 ? (
            <div className="text-xs text-slate-500">Match your resume against jobs to unlock tailored improvement tips.</div>
          ) : (
            <ul className="space-y-2 text-xs text-slate-600 dark:text-slate-300">
              {dash.resume_suggestions.map((s, idx) => (
                <li key={idx} className="rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">{s}</li>
              ))}
            </ul>
          )}
          {recentJobs.length > 0 && (
            <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
              <div className="mb-2 text-xs font-semibold text-slate-500">Recently Discovered</div>
              <div className="space-y-1.5 text-xs">
                {recentJobs.slice(0, 3).map((j) => (
                  <div key={j.id} className="flex justify-between">
                    <span className="truncate font-medium">{j.title} — {j.company}</span>
                    <span className="text-slate-500">{j.source_name}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
