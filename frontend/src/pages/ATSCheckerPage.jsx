import React, { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileCheck2,
  FileText,
  History,
  Sparkles,
  Trash2,
  Upload,
  Wand2,
  X,
} from "lucide-react";
import { api } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, EmptyState } from "@/components/ui";

const CATEGORY_LABELS = {
  skills_match: "Skills Match",
  keyword_match: "Keyword Match",
  experience_match: "Experience & Projects",
  education_match: "Education & Certifications",
  resume_structure: "Resume Structure",
  formatting: "Formatting & Readability",
};

function CircularScoreGauge({ score = 0, statusLabel = "Needs Improvement" }) {
  const radius = 56;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  const offset = circumference - (clamped / 100) * circumference;

  const strokeColor =
    clamped >= 75 ? "#10b981" : clamped >= 55 ? "#f59e0b" : "#f43f5e";
  const badgeVariant =
    clamped >= 75 ? "success" : clamped >= 55 ? "warning" : "danger";

  return (
    <div className="flex flex-col items-center justify-center">
      <div className="relative h-36 w-36">
        <svg className="h-full w-full -rotate-90" viewBox="0 0 132 132">
          <circle
            cx="66"
            cy="66"
            r={radius}
            fill="none"
            stroke="currentColor"
            strokeWidth="10"
            className="text-slate-200 dark:text-slate-800"
          />
          <circle
            cx="66"
            cy="66"
            r={radius}
            fill="none"
            stroke={strokeColor}
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="transition-all duration-700 ease-out"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-bold tracking-tight">{Math.round(clamped)}</span>
          <span className="text-[11px] text-slate-500 dark:text-slate-400">out of 100</span>
        </div>
      </div>
      <Badge variant={badgeVariant} className="mt-2">
        {statusLabel}
      </Badge>
    </div>
  );
}

export function ATSCheckerPage() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const fileInputRef = useRef(null);

  const [file, setFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [jdMode, setJdMode] = useState("paste"); // paste | select
  const [selectedJobId, setSelectedJobId] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [result, setResult] = useState(null);
  const [selectedRecIds, setSelectedRecIds] = useState([]);
  const [improvedData, setImprovedData] = useState(null);
  const [editedSummary, setEditedSummary] = useState("");
  const [showHistory, setShowHistory] = useState(false);

  const { data: browseData } = useQuery({
    queryKey: ["ats-jobs-list"],
    queryFn: async () => (await api.get("/api/jobs/browse?india_only=true&limit=100&offset=0")).data,
  });
  const jobsList = browseData?.items || [];

  const { data: history = [], refetch: refetchHistory } = useQuery({
    queryKey: ["ats-history"],
    queryFn: async () => (await api.get("/api/ats/history")).data,
  });

  const handleFilePick = (picked) => {
    if (!picked) return;
    const ext = picked.name.split(".").pop()?.toLowerCase();
    if (!["pdf", "docx"].includes(ext)) {
      toast("Unsupported file type. Please upload a PDF or DOCX resume.", "error");
      return;
    }
    if (picked.size > 10 * 1024 * 1024) {
      toast("File size exceeds 10 MB limit.", "error");
      return;
    }
    setFile(picked);
    setUploadProgress(0);
  };

  const handleJobSelect = (jid) => {
    setSelectedJobId(jid);
    const found = jobsList.find((j) => j.id === jid);
    if (found) {
      setJobTitle(found.title || "");
      setCompany(found.company || "");
      const skillsLine = [...(found.required_skills || []), ...(found.preferred_skills || [])].join(", ");
      setJobDescription(
        `${found.description || ""}${skillsLine ? `\n\nRequired Skills: ${skillsLine}` : ""}`.trim()
      );
    }
  };

  const analyzeMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Please upload a PDF or DOCX resume first.");
      if (jobDescription.trim().length < 30) {
        throw new Error("Please provide a job description (at least 30 characters).");
      }
      const form = new FormData();
      form.append("file", file);
      form.append("job_description", jobDescription);
      if (selectedJobId) form.append("job_id", selectedJobId);
      if (jobTitle) form.append("job_title", jobTitle);
      if (company) form.append("company", company);

      const res = await api.post("/api/ats/analyze", form, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 60000,
        onUploadProgress: (evt) => {
          if (evt.total) {
            setUploadProgress(Math.round((evt.loaded * 100) / evt.total));
          }
        },
      });
      return res.data;
    },
    onSuccess: (data) => {
      setResult(data);
      setImprovedData(null);
      setSelectedRecIds((data.recommendations || []).map((r) => r.id));
      toast(`ATS analysis complete: ${data.ats_score}/100 (${data.status_label})`, "success");
      refetchHistory();
    },
    onError: (err) => {
      setUploadProgress(0);
      toast(err?.response?.data?.detail || err?.message || "ATS analysis failed", "error");
    },
  });

  const improveMutation = useMutation({
    mutationFn: async () => {
      if (!result?.parsed_resume) throw new Error("Run an ATS analysis first.");
      const instructions = (result.recommendations || [])
        .filter((r) => selectedRecIds.includes(r.id))
        .map((r) => `${r.problem}: ${r.suggested_improvement}`);
      const res = await api.post("/api/ats/improve", {
        resume_content: result.parsed_resume,
        job_description: jobDescription,
        selected_instructions: instructions,
        job_title: jobTitle,
        company,
      });
      return res.data;
    },
    onSuccess: (data) => {
      setImprovedData(data);
      setEditedSummary(data?.improved_content?.summary || "");
      toast("Generated improved resume comparison!", "success");
    },
    onError: (err) => {
      toast(err?.response?.data?.detail || err?.message || "Failed to improve resume", "error");
    },
  });

  const downloadImproved = async (format) => {
    if (!improvedData?.improved_content) return;
    try {
      const contentToExport = {
        ...improvedData.improved_content,
        summary: editedSummary,
      };
      const res = await api.post(
        "/api/ats/download",
        {
          content: contentToExport,
          format,
          filename_stem: `improved_ats_${(jobTitle || "resume").replace(/[^a-zA-Z0-9]/g, "_")}`,
        },
        { responseType: "blob" }
      );
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = `improved_ats_resume.${format}`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      toast("Failed to download improved resume", "error");
    }
  };

  const deleteHistoryItem = async (id) => {
    await api.delete(`/api/ats/history/${id}`);
    qc.invalidateQueries({ queryKey: ["ats-history"] });
    toast("Removed from history", "success");
  };

  const toggleRec = (id) => {
    setSelectedRecIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const formatBytes = (bytes) => {
    if (!bytes) return "0 KB";
    return bytes < 1024 * 1024
      ? `${(bytes / 1024).toFixed(1)} KB`
      : `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const categoryEntries = useMemo(
    () => Object.entries(result?.category_scores || {}),
    [result]
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">ATS Resume Checker</h1>
            <Badge variant="info">
              <FileCheck2 className="h-3.5 w-3.5" /> Real-Text Scoring
            </Badge>
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Upload your PDF or DOCX resume and compare it against a job description for an estimated ATS compatibility score.
          </p>
        </div>
        <Button variant="outline" onClick={() => setShowHistory((p) => !p)}>
          <History className="h-4 w-4" />
          {showHistory ? "Hide History" : `Analysis History (${history.length})`}
        </Button>
      </div>

      {/* History Drawer */}
      {showHistory && (
        <Card className="space-y-3 p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Previous ATS Analyses</h2>
            <span className="text-xs text-slate-400">Full resume text is never stored</span>
          </div>
          {history.length === 0 ? (
            <p className="text-xs text-slate-400">No ATS analyses recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {history.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                >
                  <div>
                    <span className="font-semibold">{item.job_title}</span>
                    {item.company && <span className="text-slate-400"> · {item.company}</span>}
                    <div className="text-[11px] text-slate-500">
                      {item.resume_filename} · {new Date(item.created_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={item.ats_score >= 75 ? "success" : item.ats_score >= 55 ? "warning" : "danger"}>
                      {item.ats_score}/100 ({item.status_label})
                    </Badge>
                    <button
                      type="button"
                      onClick={() => deleteHistoryItem(item.id)}
                      className="rounded p-1 text-slate-400 hover:bg-rose-500/10 hover:text-rose-500"
                      title="Delete analysis"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Upload + JD Input Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Section 1: Resume Upload */}
        <Card className="space-y-4">
          <div>
            <h2 className="text-base font-semibold">1. Upload Resume (PDF or DOCX)</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Text is extracted securely on the backend; temporary files are deleted immediately after analysis.
            </p>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              handleFilePick(e.dataTransfer.files?.[0]);
            }}
            className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
              dragActive
                ? "border-indigo-500 bg-indigo-500/10"
                : "border-slate-300 dark:border-slate-700"
            }`}
          >
            <Upload className="mb-2 h-8 w-8 text-indigo-400" />
            <p className="text-sm font-medium">Drag &amp; drop your resume here</p>
            <p className="mt-1 text-xs text-slate-500">Supports text-based PDF or DOCX up to 10 MB</p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx"
              className="hidden"
              onChange={(e) => handleFilePick(e.target.files?.[0])}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={() => fileInputRef.current?.click()}
            >
              Browse Files
            </Button>
          </div>

          {file && (
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2.5">
                  <FileText className="h-5 w-5 shrink-0 text-indigo-400" />
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium">{file.name}</div>
                    <div className="text-xs text-slate-500">{formatBytes(file.size)}</div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setFile(null);
                    setUploadProgress(0);
                  }}
                  className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                  title="Remove file"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              {uploadProgress > 0 && (
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div
                    className="h-full bg-indigo-600 transition-all"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              )}
            </div>
          )}
        </Card>

        {/* Section 2: Job Description Input */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold">2. Target Job Description</h2>
            <div className="flex rounded-lg border border-slate-200 p-0.5 text-xs dark:border-slate-700">
              <button
                type="button"
                onClick={() => setJdMode("paste")}
                className={`rounded-md px-2.5 py-1 font-medium ${
                  jdMode === "paste" ? "bg-indigo-600 text-white" : "text-slate-400"
                }`}
              >
                Paste JD
              </button>
              <button
                type="button"
                onClick={() => setJdMode("select")}
                className={`rounded-md px-2.5 py-1 font-medium ${
                  jdMode === "select" ? "bg-indigo-600 text-white" : "text-slate-400"
                }`}
              >
                Select CareerPilot Job
              </button>
            </div>
          </div>

          {jdMode === "select" && (
            <select
              value={selectedJobId}
              onChange={(e) => handleJobSelect(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="">-- Choose a discovered India job ({jobsList.length} available) --</option>
              {jobsList.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title} — {j.company} ({j.location})
                </option>
              ))}
            </select>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <input
              type="text"
              value={jobTitle}
              onChange={(e) => setJobTitle(e.target.value)}
              placeholder="Job Title (optional)"
              className="rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
            />
            <input
              type="text"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              placeholder="Company Name (optional)"
              className="rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
            />
          </div>

          <textarea
            rows={5}
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            placeholder="Paste the full job description, required skills, and qualifications here..."
            className="w-full rounded-lg border border-slate-300 bg-transparent p-3 text-sm dark:border-slate-700"
          />

          <div className="flex items-center justify-between gap-3">
            <span className="text-xs text-slate-500">
              {jobDescription.trim().length} characters
            </span>
            <Button
              onClick={() => analyzeMutation.mutate()}
              disabled={analyzeMutation.isPending}
            >
              <Sparkles className="h-4 w-4" />
              {analyzeMutation.isPending ? "Analyzing Resume..." : "Analyze ATS Compatibility"}
            </Button>
          </div>
        </Card>
      </div>

      {/* Results Dashboard */}
      {!result ? (
        <EmptyState
          icon={<FileCheck2 className="h-6 w-6" />}
          title="Ready to check your resume"
          description="Upload a PDF or DOCX resume and provide a target job description to get your estimated ATS score, keyword gaps, and truthful improvement recommendations."
        />
      ) : (
        <div className="space-y-6">
          {/* Score & Breakdown */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="flex flex-col items-center justify-center p-6 text-center">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-indigo-400">
                {result.score_label}
              </div>
              <CircularScoreGauge
                score={result.ats_score}
                statusLabel={result.status_label}
              />
              <p className="mt-3 text-xs text-slate-400">{result.analysis_summary}</p>
              <p className="mt-2 text-[11px] text-slate-500">
                Note: This is an estimated compatibility score, not a proprietary score from a specific employer ATS.
              </p>
            </Card>

            <Card className="space-y-3 lg:col-span-2">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Category Breakdown</h2>
                <span className="text-xs text-slate-400">Weighted Scoring</span>
              </div>
              <div className="space-y-3">
                {categoryEntries.map(([key, val]) => {
                  const weight = result.weights?.[key];
                  return (
                    <div key={key} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium">
                          {CATEGORY_LABELS[key] || key}
                          {weight !== undefined && (
                            <span className="ml-1.5 text-slate-500">({weight}% weight)</span>
                          )}
                        </span>
                        <span className="font-semibold">{val}%</span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                        <div
                          className={`h-full rounded-full transition-all duration-500 ${
                            val >= 75 ? "bg-emerald-500" : val >= 55 ? "bg-amber-500" : "bg-rose-500"
                          }`}
                          style={{ width: `${Math.min(100, val)}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          </div>

          {/* Keyword Analysis */}
          <div className="grid gap-4 md:grid-cols-3">
            <Card className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-emerald-500">
                <CheckCircle2 className="h-4 w-4" /> Matched Keywords ({result.matched_keywords?.length || 0})
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {(result.matched_keywords || []).map((k) => (
                  <Badge key={k} variant="success">{k}</Badge>
                ))}
              </div>
            </Card>

            <Card className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-rose-500">
                <AlertTriangle className="h-4 w-4" /> Missing Important ({result.missing_important_keywords?.length || 0})
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {(result.missing_important_keywords || []).length === 0 ? (
                  <span className="text-xs text-slate-400">No critical required skills missing.</span>
                ) : (
                  result.missing_important_keywords.map((k) => (
                    <Badge key={k} variant="danger">{k}</Badge>
                  ))
                )}
              </div>
            </Card>

            <Card className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-amber-400">
                <Sparkles className="h-4 w-4" /> Suggested (If Genuine) ({result.suggested_keywords?.length || 0})
              </h3>
              <p className="text-[11px] text-slate-500">
                Only add these if you genuinely have hands-on experience with them.
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(result.suggested_keywords || []).map((k) => (
                  <Badge key={k} variant="warning">{k}</Badge>
                ))}
              </div>
            </Card>
          </div>

          {/* Resume Issues & Recommendations */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="space-y-3">
              <h2 className="text-base font-semibold">Detected Resume Issues ({result.issues?.length || 0})</h2>
              {(result.issues || []).length === 0 ? (
                <p className="text-xs text-emerald-500">No major structural or formatting issues detected.</p>
              ) : (
                <div className="space-y-2.5">
                  {result.issues.map((iss, idx) => (
                    <div key={idx} className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold">{iss.issue}</span>
                        <Badge variant={iss.severity === "high" ? "danger" : iss.severity === "medium" ? "warning" : "default"}>
                          {iss.severity}
                        </Badge>
                      </div>
                      <p className="mt-1 text-slate-500 dark:text-slate-400">{iss.why_it_matters}</p>
                      <p className="mt-1 font-medium text-indigo-400">Fix: {iss.how_to_fix}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold">
                  AI Recommendations ({result.ai_provider})
                </h2>
                <Button
                  size="sm"
                  onClick={() => improveMutation.mutate()}
                  disabled={improveMutation.isPending}
                >
                  <Wand2 className="h-3.5 w-3.5" />
                  {improveMutation.isPending ? "Improving..." : "Improve My Resume"}
                </Button>
              </div>
              <div className="space-y-2.5">
                {(result.recommendations || []).map((rec) => (
                  <label
                    key={rec.id}
                    className="block cursor-pointer rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                  >
                    <div className="flex items-start gap-2.5">
                      <input
                        type="checkbox"
                        checked={selectedRecIds.includes(rec.id)}
                        onChange={() => toggleRec(rec.id)}
                        className="mt-0.5"
                      />
                      <div className="space-y-1">
                        <div className="font-semibold">{rec.problem}</div>
                        <p className="text-slate-500 dark:text-slate-400">{rec.why_it_matters}</p>
                        <p className="text-emerald-500">Suggestion: {rec.suggested_improvement}</p>
                        {rec.example_bullet && (
                          <div className="rounded bg-slate-100 p-2 font-mono text-[11px] dark:bg-slate-900">
                            {rec.example_bullet}
                          </div>
                        )}
                      </div>
                    </div>
                  </label>
                ))}
              </div>
            </Card>
          </div>

          {/* Resume Improvement Comparison */}
          {improvedData && (
            <Card className="space-y-4 border-indigo-500/40">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold">Before vs. After Resume Improvement</h2>
                  <p className="text-xs text-slate-400">
                    Your original resume is preserved. Review, edit, and download the improved version below.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => downloadImproved("pdf")}>
                    <Download className="h-3.5 w-3.5" /> Download PDF
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => downloadImproved("docx")}>
                    <Download className="h-3.5 w-3.5" /> Download DOCX
                  </Button>
                </div>
              </div>

              {(improvedData.changes || []).length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-indigo-400">Changes Applied</div>
                  {improvedData.changes.map((ch, idx) => (
                    <div key={idx} className="rounded-lg border border-slate-800 p-2.5 text-xs">
                      <span className="font-semibold">{ch.section}:</span> {ch.reason}
                    </div>
                  ))}
                </div>
              )}

              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2 rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                  <div className="font-semibold text-slate-400">Original Summary</div>
                  <p className="whitespace-pre-wrap text-slate-300">
                    {improvedData.original_content?.summary || "(No summary in original resume)"}
                  </p>
                  <div className="pt-2 font-semibold text-slate-400">Original Skills Order</div>
                  <p className="text-slate-300">
                    {(improvedData.original_content?.skills || []).join(", ") || "None"}
                  </p>
                </div>

                <div className="space-y-2 rounded-lg border border-emerald-500/30 p-3 text-xs">
                  <div className="font-semibold text-emerald-400">Improved Summary (Editable)</div>
                  <textarea
                    rows={4}
                    value={editedSummary}
                    onChange={(e) => setEditedSummary(e.target.value)}
                    className="w-full rounded border border-slate-700 bg-transparent p-2 text-xs"
                  />
                  <div className="pt-1 font-semibold text-emerald-400">Prioritized Verified Skills</div>
                  <p className="text-slate-200">
                    {(improvedData.improved_content?.skills || []).join(", ") || "None"}
                  </p>
                </div>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
