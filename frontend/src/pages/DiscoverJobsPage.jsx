import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Compass,
  Search,
  RefreshCw,
  ExternalLink,
  Plus,
  AlertTriangle,
  CheckCircle2,
  MapPin,
  ShieldCheck,
  SlidersHorizontal,
  Globe,
  FileEdit,
  Sparkles,
} from "lucide-react";
import { api } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, EmptyState, Skeleton } from "@/components/ui";

const INDIAN_CITIES = [
  "Hyderabad",
  "Bengaluru",
  "Chennai",
  "Mumbai",
  "Pune",
  "Delhi NCR",
  "Visakhapatnam",
  "Vijayawada",
];

const INDIAN_STATES = [
  "Telangana",
  "Karnataka",
  "Tamil Nadu",
  "Maharashtra",
  "Andhra Pradesh",
  "Delhi NCR",
  "West Bengal",
  "Gujarat",
];

const JOB_CATEGORIES = [
  "Cybersecurity",
  "Software Engineering",
  "Data & AI",
  "Cloud & DevOps",
  "Other",
];

const CATEGORY_LABELS = {
  general_portal: "General Job Portals",
  internship_fresher: "Internship & Fresher Platforms",
  tech_startup: "Tech & Startup Platforms",
  government_portal: "Government & Official Internships",
  company_career: "Official Company Career Pages",
};

const HEADING_PATTERNS = /^(about\b|our vision|our values|key responsibilities|responsibilities|ideal candidate|requirements|qualifications|what you'?ll do|who you are|preferred qualifications|nice to have|skills|benefits|perks|role overview|job description)/i;

function JobDescriptionView({ text }) {
  if (!text) return null;
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  let inListSection = false;

  return (
    <div className="mt-4 space-y-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
      {lines.map((line, idx) => {
        const isHeading =
          (line.endsWith(":") && line.length < 70) ||
          (HEADING_PATTERNS.test(line) && line.length < 70);

        if (isHeading) {
          inListSection = /responsibilit|ideal candidate|values|requirements|qualifications|what you'?ll do|skills|perks|benefits/i.test(line);
          return (
            <h4 key={idx} className="pt-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
              {line}
            </h4>
          );
        }

        const explicitBullet = line.startsWith("•") || line.startsWith("-") || line.startsWith("*");
        if (!explicitBullet && line.length > 160) {
          inListSection = false;
        }

        const cleanBullet = line.replace(/^[•\-*]\s+/, "");
        if (explicitBullet || (inListSection && line.length <= 160)) {
          return (
            <div key={idx} className="flex items-start gap-2.5 pl-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
              <span>{cleanBullet}</span>
            </div>
          );
        }

        return <p key={idx}>{line}</p>;
      })}
    </div>
  );
}

export function DiscoverJobsPage() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [query, setQuery] = useState("");
  const [resumeFilter, setResumeFilter] = useState(false);
  const [minScore, setMinScore] = useState(60);
  const [workMode, setWorkMode] = useState("all");
  const [oppType, setOppType] = useState("all");
  const [fresherOnly, setFresherOnly] = useState(false);
  const [city, setCity] = useState("all");
  const [stateFilter, setStateFilter] = useState("all");
  const [companyFilter, setCompanyFilter] = useState("");
  const [jobCategory, setJobCategory] = useState("all");
  const [sourceFilter, setSourceFilter] = useState("all");
  const [skills, setSkills] = useState("");
  const [minStipend, setMinStipend] = useState("");
  const [postedDays, setPostedDays] = useState("");
  const [hasDeadline, setHasDeadline] = useState(false);

  const [limit, setLimit] = useState(24);
  const [selectedJob, setSelectedJob] = useState(null);
  const [showRegistry, setShowRegistry] = useState(false);
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const [activeCat, setActiveCat] = useState("all");
  const [searchSummary, setSearchSummary] = useState(null);

  // Load persisted resume filter preference
  const { data: autoSettings } = useQuery({
    queryKey: ["automation-settings"],
    queryFn: async () => (await api.get("/api/automation/settings")).data,
  });

  useEffect(() => {
    if (autoSettings) {
      setResumeFilter(Boolean(autoSettings.resume_filter_enabled));
      if (autoSettings.resume_filter_min_score) {
        setMinScore(Number(autoSettings.resume_filter_min_score));
      }
    }
  }, [autoSettings]);

  const persistResumePref = async (enabled, scoreVal) => {
    setResumeFilter(enabled);
    setMinScore(scoreVal);
    setLimit(24);
    try {
      await api.put("/api/automation/settings", {
        resume_filter_enabled: enabled,
        resume_filter_min_score: scoreVal,
      });
    } catch {
      // ignore if offline
    }
  };

  const { data: sources = [], refetch: refetchSources } = useQuery({
    queryKey: ["job-sources", query],
    queryFn: async () => (await api.get(`/api/jobs/sources?q=${encodeURIComponent(query)}`)).data,
  });

  const { data: searchHistory = [] } = useQuery({
    queryKey: ["job-search-history"],
    queryFn: async () => (await api.get("/api/jobs/search-history")).data,
  });

  const { data: diagnosticsData } = useQuery({
    queryKey: ["job-search-diagnostics"],
    queryFn: async () => (await api.get("/api/jobs/diagnostics")).data,
  });

  const { data: resumes = [] } = useQuery({
    queryKey: ["resumes"],
    queryFn: async () => (await api.get("/api/resumes")).data,
  });
  const primaryResume = resumes.find((r) => r.is_primary) || resumes[0];

  const { data: browseData, isLoading, isFetching } = useQuery({
    queryKey: [
      "jobs-browse",
      query,
      resumeFilter,
      minScore,
      workMode,
      oppType,
      fresherOnly,
      city,
      stateFilter,
      companyFilter,
      jobCategory,
      sourceFilter,
      skills,
      minStipend,
      postedDays,
      hasDeadline,
      limit,
    ],
    queryFn: async () => {
      const params = new URLSearchParams();
      params.set("india_only", "true");
      params.set("resume_filter", String(resumeFilter));
      params.set("min_score", String(minScore));
      params.set("limit", String(limit));
      params.set("offset", "0");
      if (query) params.set("q", query);
      if (workMode !== "all") params.set("work_mode", workMode);
      if (oppType !== "all") params.set("opportunity_type", oppType);
      if (fresherOnly) params.set("fresher_only", "true");
      if (city !== "all") params.set("city", city);
      if (stateFilter !== "all") params.set("state", stateFilter);
      if (companyFilter) params.set("company", companyFilter);
      if (jobCategory !== "all") params.set("job_category", jobCategory);
      if (sourceFilter !== "all") params.set("source", sourceFilter);
      if (skills) params.set("skills", skills);
      if (minStipend) params.set("min_stipend", minStipend);
      if (postedDays) params.set("posted_within_days", postedDays);
      if (hasDeadline) params.set("has_deadline", "true");
      return (await api.get(`/api/jobs/browse?${params.toString()}`)).data;
    },
  });

  const jobs = browseData?.items || [];
  const totalJobs = browseData?.total || 0;
  const hasMore = Boolean(browseData?.has_more);

  const discoverMutation = useMutation({
    mutationFn: async (opts = {}) =>
      (
        await api.post(
          "/api/jobs/search",
          {
            query,
            include_demo: false,
            india_only: true,
            force_refresh: Boolean(opts?.forceRefresh),
            sources: opts?.sources || undefined,
            limit_per_source: 250,
          },
          { timeout: 180000 }
        )
      ).data,
    onSuccess: (data) => {
      setSearchSummary(data);
      toast(`Searched ${data.sources_checked} sources. Found ${data.opportunities_found} India opportunities (${data.discovered} new).`, "success");
      qc.invalidateQueries({ queryKey: ["jobs-browse"] });
      qc.invalidateQueries({ queryKey: ["recommended-jobs"] });
      qc.invalidateQueries({ queryKey: ["dashboard-analytics"] });
      qc.invalidateQueries({ queryKey: ["job-search-history"] });
      qc.invalidateQueries({ queryKey: ["job-search-diagnostics"] });
      refetchSources();
    },
    onError: (err) => {
      const msg = err?.response?.data?.detail || err?.message || "Job discovery failed";
      toast(msg, "error");
    },
  });

  const trackMutation = useMutation({
    mutationFn: async (jobId) => (await api.post("/api/applications", { job_id: jobId })).data,
    onSuccess: () => {
      toast("Saved to Application Tracker!", "success");
      qc.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: () => toast("Could not save application", "error"),
  });

  const tailorResumeForJob = useMutation({
    mutationFn: async (jobId) => {
      if (!primaryResume) throw new Error("Upload a resume in Resume Studio first");
      const rv = (await api.post("/api/resumes/tailor", { resume_id: primaryResume.id, job_id: jobId })).data;
      await api.post("/api/applications", { job_id: jobId, resume_version_id: rv.id });
      return rv;
    },
    onSuccess: () => {
      toast("Tailored resume generated! Opening Resume Studio...", "success");
      navigate("/resume-studio");
    },
    onError: (err) => toast(err?.response?.data?.detail || err?.message || "Failed to tailor resume", "error"),
  });

  const toggleSource = async (name, currentActive) => {
    await api.put(`/api/jobs/sources/${name}`, { is_active: !currentActive });
    refetchSources();
  };

  const eligibilityBadge = (status) => {
    if (status === "Eligible") {
      return (
        <span className="inline-flex items-center gap-1 text-emerald-500">
          <CheckCircle2 className="h-3.5 w-3.5" /> Eligible
        </span>
      );
    }
    if (status === "Possibly eligible") {
      return (
        <span className="inline-flex items-center gap-1 text-amber-400">
          <AlertTriangle className="h-3.5 w-3.5" /> Possibly eligible
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 text-rose-500">
        <AlertTriangle className="h-3.5 w-3.5" /> Not eligible
      </span>
    );
  };

  const latestSummary = searchSummary || searchHistory[0];
  const filteredSources = activeCat === "all" ? sources : sources.filter((s) => s.category === activeCat);
  const apiSourcesCount = sources.filter((s) => s.api_available && s.is_active).length;

  return (
    <div className="space-y-6">
      {/* Header & Main Action Buttons */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">India Job &amp; Internship Discovery</h1>
            <Badge variant="success">
              <ShieldCheck className="h-3.5 w-3.5" /> India Only (Enforced)
            </Badge>
            <Badge variant="info">{sources.length} Registered Sources</Badge>
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Searches {apiSourcesCount} active official API adapters + direct search links to {sources.length - apiSourcesCount}+ Indian portals.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={() => setShowDiagnostics((p) => !p)}>
            <Globe className="h-4 w-4" />
            {showDiagnostics ? "Hide Diagnostics" : "Search Coverage & Diagnostics"}
          </Button>
          <Button variant="outline" onClick={() => setShowRegistry((p) => !p)}>
            <SlidersHorizontal className="h-4 w-4" />
            {showRegistry ? "Hide Sources" : "Job Sources & Status"}
          </Button>
          <Button variant="outline" onClick={() => discoverMutation.mutate({ forceRefresh: true })} disabled={discoverMutation.isPending}>
            <RefreshCw className={`h-4 w-4 ${discoverMutation.isPending ? "animate-spin" : ""}`} />
            Refresh Jobs
          </Button>
          <Button onClick={() => discoverMutation.mutate({ forceRefresh: false })} disabled={discoverMutation.isPending}>
            <Search className="h-4 w-4" />
            {discoverMutation.isPending ? "Searching India..." : "Search All India Jobs"}
          </Button>
        </div>
      </div>

      {/* Prominent Resume Match Filter Toggle Card */}
      <Card className="border-indigo-500/30 bg-indigo-500/5 p-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              role="switch"
              aria-checked={resumeFilter}
              onClick={() => persistResumePref(!resumeFilter, minScore)}
              className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors ${
                resumeFilter ? "bg-indigo-600" : "bg-slate-600"
              }`}
            >
              <span
                className={`inline-block h-5 w-5 transform rounded-full bg-white transition-transform ${
                  resumeFilter ? "translate-x-5" : "translate-x-0"
                }`}
              />
            </button>
            <div>
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Sparkles className="h-4 w-4 text-indigo-400" />
                <span>Filter jobs by my resume</span>
                <Badge variant={resumeFilter ? "success" : "default"}>{resumeFilter ? "ON" : "OFF"}</Badge>
              </div>
              <p className="text-xs text-slate-400">
                {resumeFilter
                  ? `Showing only eligible India opportunities matching your resume & profile (${minScore}%+ match).`
                  : "Showing ALL verified active India-based opportunities with match scores & eligibility warnings."}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-400">Min Match Score:</span>
            <select
              value={minScore}
              onChange={(e) => persistResumePref(resumeFilter, Number(e.target.value))}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs"
            >
              <option value={50}>50%+</option>
              <option value={60}>60%+ (Default)</option>
              <option value={70}>70%+</option>
              <option value={80}>80%+</option>
              <option value={90}>90%+</option>
            </select>
          </div>
        </div>
      </Card>

      {/* Real Search Summary & Source Transparency */}
      {latestSummary?.summary_text && (
        <Card className="p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-indigo-400">Latest Search Summary</span>
            {(latestSummary.created_at || latestSummary.last_successful_sync) && (
              <span className="text-slate-500">
                Last updated: {new Date(latestSummary.last_successful_sync || latestSummary.created_at).toLocaleString()}
              </span>
            )}
          </div>
          <p className="mt-1 text-slate-300">{latestSummary.summary_text}</p>
          {latestSummary.source_statuses?.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {latestSummary.source_statuses
                .filter((st) => st.search_method === "api_adapter" || ["Working", "Partial", "No results", "Credentials required", "Failed", "Search successful", "Successfully searched", "Authentication required", "Search failed"].includes(st.status))
                .map((st) => (
                  <Badge
                    key={st.name}
                    variant={
                      st.status === "Working" || st.status === "Search successful" || st.status === "Successfully searched"
                        ? "success"
                        : st.status === "Partial"
                        ? "info"
                        : st.status === "Credentials required" || st.status === "Authentication required" || st.status === "No results"
                        ? "warning"
                        : "danger"
                    }
                  >
                    {st.display_name || st.name}: {st.status} ({st.valid_jobs ?? st.count})
                  </Badge>
                ))}
            </div>
          )}
        </Card>
      )}

      {/* Search Coverage & Diagnostics Panel */}
      {showDiagnostics && (
        <Card className="space-y-4 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold">Search Coverage &amp; Diagnostics</h2>
              <p className="text-xs text-slate-400">
                Real-time visibility into searched sources, generated queries, duplicates, and filter rejections.
              </p>
            </div>
            {(searchSummary?.last_successful_sync || diagnosticsData?.last_successful_sync) && (
              <Badge variant="info">
                Last Sync: {new Date(searchSummary?.last_successful_sync || diagnosticsData?.last_successful_sync).toLocaleString()}
              </Badge>
            )}
          </div>

          {(() => {
            const diag = searchSummary?.diagnostics || diagnosticsData;
            if (!diag) return <p className="text-slate-400">Run a search to populate diagnostics.</p>;
            const coverage = diag.source_coverage || [];
            const queriesUsed = diag.queries_used || [];
            return (
              <>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
                  <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5">
                    <div className="text-slate-400">Results Returned</div>
                    <div className="mt-0.5 text-base font-bold text-slate-100">{diag.results_returned ?? diag.opportunities_found ?? 0}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5">
                    <div className="text-slate-400">New Jobs Saved</div>
                    <div className="mt-0.5 text-base font-bold text-emerald-400">{diag.new_discovered ?? 0}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5">
                    <div className="text-slate-400">Duplicates Merged</div>
                    <div className="mt-0.5 text-base font-bold text-slate-300">{diag.duplicates ?? 0}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5">
                    <div className="text-slate-400">Rejected (India)</div>
                    <div className="mt-0.5 text-base font-bold text-amber-400">{diag.rejected_india ?? 0}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5">
                    <div className="text-slate-400">Ineligible</div>
                    <div className="mt-0.5 text-base font-bold text-rose-400">{diag.rejected_eligibility ?? 0}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5">
                    <div className="text-slate-400">Below Resume Threshold</div>
                    <div className="mt-0.5 text-base font-bold text-slate-300">{diag.rejected_resume ?? 0}</div>
                  </div>
                </div>

                {queriesUsed.length > 0 && (
                  <div>
                    <div className="mb-1.5 font-semibold text-slate-300">Generated Search Queries ({queriesUsed.length})</div>
                    <div className="flex flex-wrap gap-1.5">
                      {queriesUsed.map((qText) => (
                        <Badge key={qText} variant="default">{qText}</Badge>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-slate-300">
                      Automated Sources ({coverage.filter((c) => c.search_method === "api_adapter").length} executed) · External Links ({coverage.filter((c) => c.search_method !== "api_adapter").length} in registry)
                    </div>
                    {coverage.some((c) => c.status === "Failed" || c.status === "Credentials required" || c.status === "Search failed") && (
                      <Button
                        variant="outline"
                        onClick={() => {
                          const failedNames = coverage
                            .filter((c) => c.status === "Failed" || c.status === "Credentials required" || c.status === "Search failed")
                            .map((c) => c.name);
                          discoverMutation.mutate({ forceRefresh: true, sources: failedNames });
                        }}
                        disabled={discoverMutation.isPending}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Retry Failed Sources
                      </Button>
                    )}
                  </div>
                  <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
                    {coverage.map((st) => (
                      <div key={st.name} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 px-3 py-2">
                        <div className="min-w-0">
                          <span className="font-semibold text-slate-200">{st.display_name || st.name}</span>
                          {st.integration_type && (
                            <span className="ml-2 text-[11px] text-slate-500">[{st.integration_type}]</span>
                          )}
                          {(st.pages_retrieved > 0 || st.raw_results > 0 || st.new_discovered > 0 || st.duplicates > 0) && (
                            <div className="mt-0.5 text-[11px] text-slate-400">
                              Pages: {st.pages_retrieved || 1} · Raw: {st.raw_results ?? st.results_returned ?? 0} · Valid India: {st.valid_jobs ?? st.count ?? 0} · New: {st.new_discovered ?? 0} · Dups: {st.duplicates ?? 0}
                              {st.rejected_india ? ` · Rejected (India): ${st.rejected_india}` : ""}
                              {st.has_more ? " · More results available" : ""}
                              {st.usage_info ? ` · ${st.usage_info}` : ""}
                            </div>
                          )}
                          {st.error && <div className="mt-0.5 text-[11px] text-amber-400">{st.error}</div>}
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          {typeof st.duration_ms === "number" && st.duration_ms > 0 && (
                            <span className="text-[11px] text-slate-500">{st.duration_ms}ms</span>
                          )}
                          <Badge
                            variant={
                              st.status === "Working" || st.status === "Search successful" || st.status === "Successfully searched"
                                ? "success"
                                : st.status === "Partial" || st.status === "External link only" || st.status === "External search required"
                                ? "info"
                                : st.status === "Credentials required" || st.status === "Authentication required" || st.status === "No results"
                                ? "warning"
                                : st.status?.startsWith("Not searched")
                                ? "default"
                                : "danger"
                            }
                          >
                            {st.status}
                            {(st.status === "Working" || st.status === "Partial" || st.status === "Search successful" || st.status === "Successfully searched")
                              ? ` – ${st.valid_jobs ?? st.count} valid`
                              : ""}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            );
          })()}
        </Card>
      )}

      {/* Source Selection & Direct Portal Search Panel */}
      {showRegistry && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">Centralized Indian Job Source Registry</h2>
              <p className="text-xs text-slate-500">
                API-enabled sources are searched automatically. Portals that prohibit automated scraping provide direct search links.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                onClick={() => setActiveCat("all")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium ${activeCat === "all" ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-300"}`}
              >
                All ({sources.length})
              </button>
              {Object.entries(CATEGORY_LABELS).map(([k, label]) => (
                <button
                  key={k}
                  onClick={() => setActiveCat(k)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${activeCat === k ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-300"}`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid max-h-80 gap-2.5 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
            {filteredSources.map((src) => (
              <div
                key={src.name}
                className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold">{src.display_name}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                    <Badge variant={src.api_available ? "success" : "default"}>
                      {src.api_available ? "API Adapter" : "External Link Only"}
                    </Badge>
                    {src.last_error && <span className="truncate text-amber-400">{src.last_error}</span>}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <a href={src.direct_search_url} target="_blank" rel="noreferrer" title="Open portal search">
                    <Button size="sm" variant="ghost"><ExternalLink className="h-3.5 w-3.5" /></Button>
                  </a>
                  <input
                    type="checkbox"
                    checked={src.is_active}
                    onChange={() => toggleSource(src.name, src.is_active)}
                    title="Enable/disable source"
                  />
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Comprehensive Filters */}
      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => { setQuery(e.target.value); setLimit(24); }}
              placeholder="Search title, keyword, or cybersecurity/tech role..."
              className="w-full rounded-lg border border-slate-300 bg-transparent py-2 pl-9 pr-3 text-sm dark:border-slate-700"
            />
          </div>

          <input
            type="text"
            value={companyFilter}
            onChange={(e) => { setCompanyFilter(e.target.value); setLimit(24); }}
            placeholder="Company name (e.g. Zscaler, Rubrik)..."
            className="rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
          />

          <select
            value={jobCategory}
            onChange={(e) => { setJobCategory(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Job Categories</option>
            {JOB_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>

          <select
            value={oppType}
            onChange={(e) => { setOppType(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Role Types</option>
            <option value="internship">Internship</option>
            <option value="full_time">Full-time</option>
            <option value="part_time">Part-time</option>
            <option value="fresher">Fresher / Entry-level</option>
          </select>

          <select
            value={workMode}
            onChange={(e) => { setWorkMode(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Work Modes</option>
            <option value="onsite">On-site</option>
            <option value="hybrid">Hybrid</option>
            <option value="remote">Remote (India)</option>
          </select>

          <select
            value={city}
            onChange={(e) => { setCity(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Indian Cities</option>
            {INDIAN_CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>

          <select
            value={stateFilter}
            onChange={(e) => { setStateFilter(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Indian States</option>
            {INDIAN_STATES.map((st) => <option key={st} value={st}>{st}</option>)}
          </select>

          <input
            type="text"
            value={skills}
            onChange={(e) => { setSkills(e.target.value); setLimit(24); }}
            placeholder="Filter by skills (e.g. Python, Security)..."
            className="rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
          />

          <select
            value={sourceFilter}
            onChange={(e) => { setSourceFilter(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Source Websites</option>
            {sources.filter((s) => s.api_available).map((s) => (
              <option key={s.name} value={s.name}>{s.display_name}</option>
            ))}
          </select>

          <select
            value={postedDays}
            onChange={(e) => { setPostedDays(e.target.value); setLimit(24); }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">Date Posted: Any</option>
            <option value="1">Last 24 hours</option>
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
          </select>

          <div className="flex flex-wrap items-center gap-3">
            <input
              type="number"
              value={minStipend}
              onChange={(e) => { setMinStipend(e.target.value); setLimit(24); }}
              placeholder="Min Stipend"
              className="w-28 rounded-lg border border-slate-300 bg-transparent px-2.5 py-2 text-sm dark:border-slate-700"
            />
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-slate-400">
              <input type="checkbox" checked={fresherOnly} onChange={(e) => setFresherOnly(e.target.checked)} />
              Fresher/Intern
            </label>
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-slate-400">
              <input type="checkbox" checked={hasDeadline} onChange={(e) => setHasDeadline(e.target.checked)} />
              Deadline
            </label>
          </div>
        </div>
      </Card>

      {/* Results Count */}
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>Showing {jobs.length} of {totalJobs} verified India opportunities</span>
        {isFetching && <span>Updating results...</span>}
      </div>

      {isLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-48" />)}
        </div>
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Compass className="h-6 w-6" />}
          title="No verified India jobs matching your filters"
          description={
            resumeFilter
              ? "Try turning OFF 'Filter jobs by my resume', lowering the minimum match score, or clicking 'Search All India Jobs'."
              : "Click 'Search All India Jobs' to search official Indian career boards and public APIs."
          }
          action={<Button onClick={() => discoverMutation.mutate()}>Search All India Jobs</Button>}
        />
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            {jobs.map((job) => (
              <Card key={job.id} className="flex flex-col justify-between transition-colors hover:border-indigo-500/40">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2.5">
                      {job.company_logo && (
                        <img src={job.company_logo} alt={job.company} className="h-9 w-9 rounded-lg object-contain bg-white p-1" />
                      )}
                      <div>
                        <h3 className="font-semibold">{job.title}</h3>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                          <span className="font-medium text-slate-700 dark:text-slate-300">{job.company}</span>
                          <span>•</span>
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3 w-3" /> {job.location} {job.state ? `(${job.state})` : ""}
                          </span>
                          <span>• {job.work_mode}</span>
                        </div>
                      </div>
                    </div>
                    {job.match && (
                      <Badge variant={job.match.overall_score >= 75 ? "success" : job.match.overall_score >= 60 ? "info" : "default"}>
                        {job.match.overall_score}% Match
                      </Badge>
                    )}
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                    {job.match && eligibilityBadge(job.match.eligibility_status)}
                    <Badge>{job.opportunity_type}</Badge>
                    <Badge>{job.job_category}</Badge>
                    {job.required_experience && <span className="text-slate-500">Exp: {job.required_experience}</span>}
                    {job.compensation && <span className="font-medium text-emerald-500">{job.compensation}</span>}
                  </div>

                  <p className="mt-2.5 line-clamp-2 text-xs text-slate-600 dark:text-slate-300">{job.description}</p>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {job.required_skills.slice(0, 5).map((sk) => (
                      <Badge key={sk}>{sk}</Badge>
                    ))}
                    {job.match?.missing_skills?.slice(0, 2).map((ms) => (
                      <Badge key={`m-${ms}`} variant="warning">Missing: {ms}</Badge>
                    ))}
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                    <span className="inline-flex items-center gap-1">
                      <Globe className="h-3 w-3" /> Found through: {job.aggregator_provider || job.source_name}
                    </span>
                    {job.original_board && <span>• Apply on: {job.original_board}</span>}
                    <span>• {job.verification_status}</span>
                    {job.posted_at && <span>• Posted {new Date(job.posted_at).toLocaleDateString()}</span>}
                    {job.source_links?.length > 1 && (
                      <Badge variant="info">+{job.source_links.length - 1} other source(s)</Badge>
                    )}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3 dark:border-slate-800">
                  <Button size="sm" variant="ghost" onClick={() => setSelectedJob(job)}>
                    View Details
                  </Button>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Button size="sm" variant="outline" onClick={() => trackMutation.mutate(job.id)}>
                      <Plus className="h-3.5 w-3.5" /> Save Job
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={tailorResumeForJob.isPending}
                      onClick={() => tailorResumeForJob.mutate(job.id)}
                    >
                      <FileEdit className="h-3.5 w-3.5" /> Tailor Resume
                    </Button>
                    <a href={job.application_url} target="_blank" rel="noreferrer">
                      <Button size="sm">
                        <ExternalLink className="h-3.5 w-3.5" /> Apply
                      </Button>
                    </a>
                  </div>
                </div>
              </Card>
            ))}
          </div>

          {hasMore && (
            <div className="flex justify-center pt-2">
              <Button variant="outline" onClick={() => setLimit((l) => l + 24)} disabled={isFetching}>
                {isFetching ? "Loading..." : `Load More (${totalJobs - jobs.length} remaining)`}
              </Button>
            </div>
          )}
        </>
      )}

      {selectedJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <Card className="max-h-[85vh] w-full max-w-2xl overflow-y-auto shadow-2xl">
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-lg font-bold">{selectedJob.title}</h2>
                <p className="text-sm text-slate-500">
                  {selectedJob.company} • {selectedJob.location} • {selectedJob.work_mode}
                </p>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setSelectedJob(null)}>Close</Button>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-500 dark:text-slate-400">
              <div><strong>Type:</strong> {selectedJob.opportunity_type} {selectedJob.internship_duration ? `(${selectedJob.internship_duration})` : ""}</div>
              <div><strong>Experience:</strong> {selectedJob.required_experience || "Not specified"}</div>
              <div><strong>Stipend/Salary:</strong> {selectedJob.compensation || "Not disclosed"}</div>
              <div><strong>Eligibility:</strong> {selectedJob.minimum_qualification || "See description"}</div>
              <div><strong>Verification:</strong> {selectedJob.verification_status}</div>
              <div><strong>Last Verified:</strong> {selectedJob.last_verified_at ? new Date(selectedJob.last_verified_at).toLocaleDateString() : "Today"}</div>
            </div>
            {selectedJob.source_links?.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <strong className="w-full">Verified Source Links:</strong>
                {selectedJob.source_links.map((lk) => (
                  <a key={lk.id} href={lk.source_url} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline">
                    {lk.source_name} {lk.is_official ? "(Official)" : ""} ↗
                  </a>
                ))}
              </div>
            )}
            {selectedJob.match && (
              <div className="mt-4 space-y-2 rounded-lg bg-slate-100 p-4 text-xs dark:bg-slate-800/60">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">Resume Match: {selectedJob.match.overall_score}% ({selectedJob.match.category})</span>
                  {eligibilityBadge(selectedJob.match.eligibility_status)}
                </div>
                {selectedJob.match.ineligibility_reasons.length > 0 && (
                  <div className="text-rose-400">
                    <strong>Eligibility Notes:</strong> {selectedJob.match.ineligibility_reasons.join(" ")}
                  </div>
                )}
                <div><strong>Matched Skills:</strong> {selectedJob.match.matched_skills.join(", ") || "None"}</div>
                <div><strong>Missing Skills:</strong> {selectedJob.match.missing_skills.join(", ") || "None"}</div>
              </div>
            )}
            <JobDescriptionView text={selectedJob.description} />
          </Card>
        </div>
      )}
    </div>
  );
}
