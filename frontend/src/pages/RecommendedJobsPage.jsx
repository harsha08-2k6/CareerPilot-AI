import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Sparkles,
  CheckCircle2,
  XCircle,
  FileEdit,
  RefreshCw,
  MapPin,
  ExternalLink,
  Download,
  ArrowRight,
  ShieldAlert,
} from "lucide-react";
import { api, downloadBlob } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, EmptyState, Skeleton } from "@/components/ui";

const WIZARD_STEPS = [
  "Job Selected",
  "Resume Generated",
  "Resume Reviewed",
  "Application Details Filled",
  "Ready to Submit",
  "Application Submitted",
];

export function RecommendedJobsPage() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [selectedJob, setSelectedJob] = useState(null);
  const [step, setStep] = useState(1);
  const [version, setVersion] = useState(null);
  const [appRecord, setAppRecord] = useState(null);
  const [editingResume, setEditingResume] = useState(false);
  const [editedSummary, setEditedSummary] = useState("");
  const [formFields, setFormFields] = useState({});
  const [answerDrafts, setAnswerDrafts] = useState({});

  const { data: jobs = [], isLoading } = useQuery({
    queryKey: ["recommended-jobs"],
    queryFn: async () => (await api.get("/api/jobs/recommended?min_score=50&eligible_only=true")).data,
  });

  const { data: resumes = [] } = useQuery({
    queryKey: ["resumes"],
    queryFn: async () => (await api.get("/api/resumes")).data,
  });

  const primaryResume = resumes.find((r) => r.is_primary) || resumes[0];

  const rematchMutation = useMutation({
    mutationFn: async () => (await api.post("/api/jobs/match-all")).data,
    onSuccess: (d) => {
      toast(`Re-evaluated ${d.matched} jobs against your resume.`, "success");
      qc.invalidateQueries({ queryKey: ["recommended-jobs"] });
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const openJobWizard = (job) => {
    setSelectedJob(job);
    setStep(1);
    setVersion(null);
    setAppRecord(null);
    setEditingResume(false);
  };

  const generateTailoredMutation = useMutation({
    mutationFn: async (job) => {
      if (!primaryResume) throw new Error("Upload your resume in Resume Studio first.");
      const rv = (await api.post("/api/resumes/tailor", { resume_id: primaryResume.id, job_id: job.id })).data;
      const app = (await api.post("/api/applications", { job_id: job.id, resume_version_id: rv.id })).data;
      const prepped = (await api.post(`/api/applications/${app.id}/prepare`)).data;
      return { rv, prepped };
    },
    onSuccess: ({ rv, prepped }) => {
      setVersion(rv);
      setEditedSummary(String(rv.tailored_content?.summary || ""));
      setAppRecord(prepped);
      setFormFields(prepped.application_form_data || {});
      setStep(2);
      toast("Tailored resume generated & application pre-filled!", "success");
      qc.invalidateQueries({ queryKey: ["applications"] });
      qc.invalidateQueries({ queryKey: ["resume-versions"] });
    },
    onError: (err) => {
      toast(err?.response?.data?.detail || err?.message || "Failed to generate tailored resume", "error");
    },
  });

  const saveResumeEdits = async () => {
    if (!version) return;
    const updated = (
      await api.put(`/api/resumes/versions/${version.id}`, {
        tailored_content: { ...version.tailored_content, summary: editedSummary },
        is_verified: true,
      })
    ).data;
    setVersion(updated);
    setEditingResume(false);
    toast("Tailored resume edits saved!", "success");
  };

  const approveResumeAndContinue = async () => {
    if (!version) return;
    if (editingResume) {
      await saveResumeEdits();
    }
    setStep(4);
  };

  const saveFormAndAnswers = async () => {
    if (!appRecord) return;
    for (const ans of appRecord.answers || []) {
      const draft = answerDrafts[ans.id];
      if (draft !== undefined && draft !== ans.answer) {
        await api.put(`/api/applications/${appRecord.id}/answers`, { answer_id: ans.id, answer: draft });
      }
    }
    const updated = (
      await api.put(`/api/applications/${appRecord.id}/form-data`, {
        form_data: formFields,
        save_to_profile: true,
      })
    ).data;
    setAppRecord(updated);
    setStep(5);
    toast("Application details saved to your reusable profile!", "success");
    qc.invalidateQueries({ queryKey: ["profile"] });
  };

  const submitDirectMutation = useMutation({
    mutationFn: async (manualConfirm) => {
      return (
        await api.post(`/api/applications/${appRecord.id}/submit`, {
          confirm_manual_submission: manualConfirm,
        })
      ).data;
    },
    onSuccess: (updated) => {
      setAppRecord(updated);
      qc.invalidateQueries({ queryKey: ["applications"] });
      qc.invalidateQueries({ queryKey: ["dashboard-analytics"] });
      if (updated.submission_confirmed) {
        setStep(6);
        toast("Application submitted and confirmed!", "success");
      } else {
        const lastLog = updated.submission_logs?.[updated.submission_logs.length - 1];
        toast(lastLog?.message || "Portal requires manual completion via official link.", "info");
      }
    },
    onError: (err) => {
      toast(err?.response?.data?.detail || "Submission attempt failed", "error");
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Recommended India Opportunities</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Select any role to generate a tailored resume, autofill your profile, and apply directly.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => rematchMutation.mutate()} disabled={rematchMutation.isPending}>
          <RefreshCw className={`h-3.5 w-3.5 ${rematchMutation.isPending ? "animate-spin" : ""}`} />
          Refresh Matches
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-48" />)}
        </div>
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Sparkles className="h-6 w-6" />}
          title="No recommended India matches yet"
          description="Upload your resume in Resume Studio and click Find Jobs in Discover Jobs to see eligible Indian matches."
          action={<Button onClick={() => navigate("/discover")}>Go to Discover Jobs</Button>}
        />
      ) : (
        <div className="space-y-4">
          {jobs.map((job) => {
            const m = job.match;
            return (
              <Card key={job.id} className="transition-colors hover:border-indigo-500/40">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-lg font-semibold">{job.title}</h3>
                      <Badge>{job.opportunity_type}</Badge>
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
                      <span>{job.company}</span>
                      <span>•</span>
                      <span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5" /> {job.location}</span>
                      <span>• {job.work_mode}</span>
                      {job.compensation && <span className="font-medium text-emerald-500">• {job.compensation}</span>}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={m.overall_score >= 90 ? "success" : m.overall_score >= 75 ? "info" : "default"}>
                      {m.overall_score}% — {m.category}
                    </Badge>
                    <Button size="sm" onClick={() => openJobWizard(job)}>
                      <FileEdit className="h-3.5 w-3.5" /> Generate Tailored Resume &amp; Apply
                    </Button>
                  </div>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-5">
                  {[
                    ["Required Skills", m.score_breakdown?.required_skills ?? 0],
                    ["Preferred Skills", m.score_breakdown?.preferred_skills ?? 0],
                    ["Eligibility", m.score_breakdown?.education_eligibility ?? 0],
                    ["Projects/Exp", m.score_breakdown?.projects_experience ?? 0],
                    ["Location", m.score_breakdown?.location_preferences ?? 0],
                  ].map(([label, val]) => (
                    <div key={String(label)} className="rounded-lg bg-slate-100 p-2.5 text-xs dark:bg-slate-800/60">
                      <div className="flex justify-between text-slate-500 dark:text-slate-400">
                        <span>{label}</span>
                        <span className="font-semibold text-slate-900 dark:text-slate-100">{val}%</span>
                      </div>
                      <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                        <div className="h-full bg-indigo-500" style={{ width: `${Math.min(100, Number(val || 0))}%` }} />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="mt-4 grid gap-4 text-xs md:grid-cols-2">
                  <div>
                    <div className="mb-1.5 flex items-center gap-1 font-semibold text-emerald-500">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Why it matches
                    </div>
                    <ul className="list-disc space-y-1 pl-4 text-slate-600 dark:text-slate-300">
                      {m.why_matches.map((w, i) => <li key={i}>{w}</li>)}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-1.5 flex items-center gap-1 font-semibold text-amber-500">
                      <XCircle className="h-3.5 w-3.5" /> Missing Skills &amp; Gaps
                    </div>
                    <ul className="list-disc space-y-1 pl-4 text-slate-600 dark:text-slate-300">
                      {m.why_not_matches.map((w, i) => <li key={i}>{w}</li>)}
                      {m.resume_suggestions.map((s, i) => <li key={`s-${i}`}>{s}</li>)}
                    </ul>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* 6-Step Direct Application Wizard Modal */}
      {selectedJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <Card className="max-h-[90vh] w-full max-w-3xl overflow-y-auto shadow-2xl">
            <div className="flex items-start justify-between gap-3 border-b border-slate-200 pb-4 dark:border-slate-800">
              <div>
                <h2 className="text-lg font-bold">{selectedJob.title}</h2>
                <p className="text-xs text-slate-500">
                  {selectedJob.company} • {selectedJob.location} • {selectedJob.work_mode}
                </p>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setSelectedJob(null)}>Close</Button>
            </div>

            {/* 6-Step Progress Bar */}
            <div className="my-4 grid grid-cols-3 gap-2 sm:grid-cols-6">
              {WIZARD_STEPS.map((label, idx) => {
                const sNum = idx + 1;
                const active = step >= sNum;
                return (
                  <div
                    key={label}
                    className={`rounded-lg border px-2 py-1.5 text-center text-[11px] font-medium ${
                      active
                        ? "border-indigo-500 bg-indigo-500/15 text-indigo-300"
                        : "border-slate-800 text-slate-500"
                    }`}
                  >
                    {sNum}. {label}
                  </div>
                );
              })}
            </div>

            {/* STEP 1: Job Selected */}
            {step === 1 && (
              <div className="space-y-4 text-xs">
                <div className="grid gap-2 rounded-lg bg-slate-100 p-3 dark:bg-slate-800/60 sm:grid-cols-2">
                  <div><strong>Match Score:</strong> {selectedJob.match?.overall_score}% ({selectedJob.match?.category})</div>
                  <div><strong>Eligibility:</strong> {selectedJob.match?.eligibility_status}</div>
                  <div><strong>Required Skills:</strong> {selectedJob.required_skills.join(", ") || "See description"}</div>
                  <div><strong>Missing Skills:</strong> {selectedJob.match?.missing_skills?.join(", ") || "None"}</div>
                  <div><strong>Stipend/Salary:</strong> {selectedJob.compensation || "Not disclosed"}</div>
                  <div><strong>Deadline:</strong> {selectedJob.deadline_at ? new Date(selectedJob.deadline_at).toLocaleDateString() : "Open"}</div>
                </div>
                <div className="max-h-60 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-800 p-3 text-slate-300">
                  {selectedJob.description}
                </div>
                <div className="flex justify-end gap-2">
                  <Button
                    onClick={() => generateTailoredMutation.mutate(selectedJob)}
                    disabled={generateTailoredMutation.isPending}
                  >
                    <Sparkles className="h-4 w-4" />
                    {generateTailoredMutation.isPending ? "Generating Tailored Resume..." : "Generate Tailored Resume & Apply"}
                  </Button>
                </div>
              </div>
            )}

            {/* STEP 2 & 3: Resume Preview & Approval */}
            {(step === 2 || step === 3) && version && (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">Tailored Resume Preview (Truthful &amp; Job-Specific)</h3>
                  <div className="flex gap-2">
                    <Button size="sm" variant="outline" onClick={() => setEditingResume((p) => !p)}>
                      {editingResume ? "Done Editing" : "Edit Resume"}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => generateTailoredMutation.mutate(selectedJob)}
                      disabled={generateTailoredMutation.isPending}
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Regenerate Resume
                    </Button>
                  </div>
                </div>

                <div className="rounded-lg border border-indigo-500/30 bg-slate-950/60 p-4 space-y-3">
                  <div>
                    <div className="text-base font-bold">{String(version.tailored_content?.full_name || "")}</div>
                    <div className="text-slate-400">
                      {[version.tailored_content?.email, version.tailored_content?.phone, version.tailored_content?.location]
                        .filter(Boolean)
                        .join(" | ")}
                    </div>
                  </div>
                  <div>
                    <div className="font-semibold text-indigo-400">Tailored Summary</div>
                    {editingResume ? (
                      <textarea
                        rows={3}
                        value={editedSummary}
                        onChange={(e) => setEditedSummary(e.target.value)}
                        className="mt-1 w-full rounded-md border border-slate-700 bg-slate-900 p-2 text-xs"
                      />
                    ) : (
                      <p className="mt-1 text-slate-300">{editedSummary || String(version.tailored_content?.summary || "")}</p>
                    )}
                  </div>
                  <div>
                    <div className="font-semibold text-indigo-400">Prioritized Verified Skills</div>
                    <p className="mt-1 text-emerald-400">
                      {(version.tailored_content?.skills || []).join(", ")}
                    </p>
                  </div>
                  {version.modifications?.length > 0 && (
                    <div className="border-t border-slate-800 pt-2">
                      <div className="font-semibold text-slate-300">Changes vs Original Resume:</div>
                      <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-400">
                        {version.modifications.map((mod) => (
                          <li key={mod.id}><strong>{mod.section}:</strong> {mod.reason}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap justify-between gap-2">
                  <Button
                    variant="outline"
                    onClick={() => {
                      setSelectedJob(null);
                      toast("Tailored resume saved. You can finish applying anytime from Applications.", "info");
                    }}
                  >
                    Apply Later
                  </Button>
                  <Button onClick={approveResumeAndContinue}>
                    Approve &amp; Continue <ArrowRight className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            )}

            {/* STEP 4: Application Details Filled */}
            {step === 4 && appRecord && (
              <div className="space-y-4 text-xs">
                <div className="rounded-lg border border-slate-800 p-3">
                  <div className="font-semibold">Autofilled Profile Details (Saved &amp; Reusable)</div>
                  {formFields.missing_required_fields?.length > 0 && (
                    <div className="mt-1 text-amber-400">
                      Missing required fields: {formFields.missing_required_fields.join(", ")}
                    </div>
                  )}
                  <div className="mt-3 grid gap-3 sm:grid-cols-2">
                    {[
                      ["Full Name", "full_name"],
                      ["Email", "email"],
                      ["Phone", "phone"],
                      ["Current City (India)", "current_city"],
                      ["State", "state"],
                      ["College / University", "college"],
                      ["Degree", "degree"],
                      ["Specialization", "specialization"],
                      ["Graduation Year", "graduation_year"],
                      ["Work Authorization (India)", "work_authorization_india"],
                      ["Expected Stipend / Salary", "expected_stipend_salary"],
                      ["Availability / Notice Period", "availability"],
                    ].map(([label, key]) => (
                      <div key={key}>
                        <label className="mb-1 block text-slate-400">{label}</label>
                        <input
                          value={String(formFields[key] ?? "")}
                          onChange={(e) => setFormFields({ ...formFields, [key]: e.target.value })}
                          className="w-full rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs"
                        />
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="font-semibold">Application Questions (Review Truthful Answers)</div>
                  {(appRecord.answers || []).map((ans) => (
                    <div key={ans.id} className="rounded-lg border border-slate-800 p-2.5">
                      <div className="flex justify-between font-medium">
                        <span>{ans.question}</span>
                        {ans.needs_user_input && <Badge variant="warning">Needs Input</Badge>}
                      </div>
                      <textarea
                        rows={2}
                        value={answerDrafts[ans.id] ?? ans.answer}
                        onChange={(e) => setAnswerDrafts({ ...answerDrafts, [ans.id]: e.target.value })}
                        className="mt-1.5 w-full rounded-md border border-slate-700 bg-slate-950 p-2 text-xs"
                      />
                    </div>
                  ))}
                </div>

                <div className="flex justify-between">
                  <Button variant="outline" onClick={() => setStep(2)}>Back to Resume</Button>
                  <Button onClick={saveFormAndAnswers}>
                    Save &amp; Review Submission <ArrowRight className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            )}

            {/* STEP 5: Ready to Submit */}
            {step === 5 && appRecord && (
              <div className="space-y-4 text-xs">
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-2">
                  <div><strong>Company:</strong> {appRecord.company}</div>
                  <div><strong>Role:</strong> {appRecord.job_title}</div>
                  <div><strong>Application Portal:</strong> {appRecord.portal_name} ({appRecord.portal_compatibility?.method})</div>
                  <div><strong>Tailored Resume Attached:</strong> {version?.version_name} (Stored securely)</div>
                  <div><strong>Applicant:</strong> {formFields.full_name} ({formFields.email}, {formFields.current_city})</div>
                </div>

                {!appRecord.portal_compatibility?.supported ? (
                  <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-amber-200">
                    <div className="flex items-center gap-2 font-semibold">
                      <ShieldAlert className="h-4 w-4" /> Direct Automated Submission Not Supported on This Portal
                    </div>
                    <p className="mt-1">{appRecord.portal_compatibility?.reason}</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <a href={appRecord.application_url} target="_blank" rel="noreferrer">
                        <Button size="sm" variant="outline"><ExternalLink className="h-3.5 w-3.5" /> Open Official Application Page</Button>
                      </a>
                      {version && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => downloadBlob(`/api/resumes/${version.id}/download?format=pdf`, `${version.version_name}.pdf`)}
                        >
                          <Download className="h-3.5 w-3.5" /> Optional Resume PDF
                        </Button>
                      )}
                      <Button size="sm" onClick={() => submitDirectMutation.mutate(true)}>
                        I Have Submitted on Official Portal — Confirm
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {appRecord.submission_logs?.length > 0 && (
                      <div className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 p-3 text-indigo-200">
                        <div><strong>Latest Portal Attempt:</strong> {appRecord.submission_logs[appRecord.submission_logs.length - 1].message}</div>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <a href={appRecord.application_url} target="_blank" rel="noreferrer">
                            <Button size="sm" variant="outline"><ExternalLink className="h-3.5 w-3.5" /> Open Official Portal</Button>
                          </a>
                          <Button size="sm" onClick={() => submitDirectMutation.mutate(true)}>
                            Confirm Final Submission
                          </Button>
                        </div>
                      </div>
                    )}
                    <div className="flex justify-between">
                      <Button variant="outline" onClick={() => setStep(4)}>Back</Button>
                      <Button
                        onClick={() => submitDirectMutation.mutate(false)}
                        disabled={submitDirectMutation.isPending}
                      >
                        {submitDirectMutation.isPending ? "Attaching Resume & Filling Portal..." : "Confirm & Submit Application"}
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* STEP 6: Application Submitted */}
            {step === 6 && appRecord && (
              <div className="space-y-4 py-4 text-center">
                <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-400" />
                <h3 className="text-lg font-bold">Application Submitted &amp; Tracked!</h3>
                <p className="text-xs text-slate-400">
                  {appRecord.company} — {appRecord.job_title} ({appRecord.portal_name})
                  {appRecord.external_application_id && ` • Ref: ${appRecord.external_application_id}`}
                </p>
                <div className="flex justify-center gap-3">
                  <Button variant="outline" onClick={() => setSelectedJob(null)}>Continue Browsing</Button>
                  <Button onClick={() => { setSelectedJob(null); navigate("/applications"); }}>
                    Open Application Tracker
                  </Button>
                </div>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
