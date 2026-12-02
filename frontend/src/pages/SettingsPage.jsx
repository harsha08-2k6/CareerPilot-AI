import React, { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Save, Mail, Shield, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { Button, Card, ConfirmDialog } from "@/components/ui";

export function SettingsPage() {
  const { toast } = useToast();
  const { logout } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: settings } = useQuery({
    queryKey: ["automation-settings"],
    queryFn: async () => (await api.get("/api/automation/settings")).data,
  });

  const [minScore, setMinScore] = useState(75);
  const [maxDay, setMaxDay] = useState(5);
  const [maxWeek, setMaxWeek] = useState(20);
  const [tailoringOn, setTailoringOn] = useState(true);
  const [reviewReq, setReviewReq] = useState(true);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const [emailSubject, setEmailSubject] = useState("");
  const [emailBody, setEmailBody] = useState("");
  const [emailResult, setEmailResult] = useState("");
  const [draftCompany, setDraftCompany] = useState("");
  const [draftRole, setDraftRole] = useState("");
  const [draftText, setDraftText] = useState("");

  useEffect(() => {
    if (settings) {
      setMinScore(settings.min_match_score);
      setMaxDay(settings.max_applications_per_day);
      setMaxWeek(settings.max_applications_per_week);
      setTailoringOn(settings.resume_tailoring_enabled);
      setReviewReq(settings.require_review_before_submit);
    }
  }, [settings]);

  const saveMutation = useMutation({
    mutationFn: async () =>
      (
        await api.put("/api/automation/settings", {
          min_match_score: Number(minScore),
          max_applications_per_day: Number(maxDay),
          max_applications_per_week: Number(maxWeek),
          resume_tailoring_enabled: tailoringOn,
          require_review_before_submit: reviewReq,
        })
      ).data,
    onSuccess: () => {
      toast("Automation & matching settings saved!", "success");
      qc.invalidateQueries({ queryKey: ["automation-settings"] });
    },
  });

  const classifyEmail = async () => {
    const res = await api.post("/api/email/classify", {
      subject: emailSubject,
      sender: "recruiting@company.com",
      body: emailBody,
    });
    setEmailResult(`Category: ${res.data.classification.category} (Confidence: ${res.data.classification.confidence}) — ${res.data.classification.summary}`);
  };

  const generateDraft = async () => {
    const res = await api.post("/api/email/draft", {
      draft_type: "follow_up",
      company: draftCompany || "Hiring Team",
      job_title: draftRole || "Engineering Intern",
    });
    setDraftText(`Subject: ${res.data.draft.subject}\n\n${res.data.draft.body}`);
  };

  const deleteAccount = async () => {
    await api.delete("/api/auth/account");
    await logout();
    navigate("/register");
    toast("Your account and all associated data have been deleted.", "info");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings, Email &amp; Privacy</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Configure matching thresholds, application limits, Gmail integration, and account privacy.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold">Auto-Apply Rules &amp; Limits</h2>
            <Button size="sm" onClick={() => saveMutation.mutate()}>
              <Save className="h-3.5 w-3.5" /> Save Settings
            </Button>
          </div>
          <div className="space-y-4 text-sm">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Minimum Match Score (%)</label>
              <input
                type="number"
                min={0}
                max={100}
                value={minScore}
                onChange={(e) => setMinScore(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Max Applications / Day</label>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={maxDay}
                  onChange={(e) => setMaxDay(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Max Applications / Week</label>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={maxWeek}
                  onChange={(e) => setMaxWeek(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={tailoringOn} onChange={(e) => setTailoringOn(e.target.checked)} />
              Enable automatic Resume Tailoring for eligible jobs
            </label>
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={reviewReq} onChange={(e) => setReviewReq(e.target.checked)} />
              Require manual review before submitting applications
            </label>
          </div>
        </Card>

        <Card>
          <div className="mb-3 flex items-center gap-2">
            <Mail className="h-4 w-4 text-indigo-400" />
            <h2 className="text-base font-semibold">Email Response Tracking &amp; AI Drafter</h2>
          </div>
          <p className="text-xs text-slate-500">
            Detect interview/assessment updates from emails and draft follow-ups (never sent automatically).
          </p>
          <div className="mt-3 space-y-2.5 text-xs">
            <input
              placeholder="Email subject (e.g. Interview Invitation - DataFlow)"
              value={emailSubject}
              onChange={(e) => setEmailSubject(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-700"
            />
            <textarea
              rows={2}
              placeholder="Paste email body to classify & match..."
              value={emailBody}
              onChange={(e) => setEmailBody(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-700"
            />
            <Button size="sm" variant="outline" onClick={classifyEmail}>Classify Email</Button>
            {emailResult && <div className="rounded-md bg-indigo-500/10 p-2 text-indigo-300">{emailResult}</div>}

            <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
              <div className="mb-2 font-semibold">Draft Follow-Up Email</div>
              <div className="flex gap-2">
                <input
                  placeholder="Company"
                  value={draftCompany}
                  onChange={(e) => setDraftCompany(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 bg-transparent px-2.5 py-1.5 dark:border-slate-700"
                />
                <input
                  placeholder="Role"
                  value={draftRole}
                  onChange={(e) => setDraftRole(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 bg-transparent px-2.5 py-1.5 dark:border-slate-700"
                />
                <Button size="sm" variant="secondary" onClick={generateDraft}>Draft</Button>
              </div>
              {draftText && (
                <textarea rows={5} readOnly value={draftText} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950/60 p-2 text-xs" />
              )}
            </div>
          </div>
        </Card>
      </div>

      <Card className="border-rose-500/30">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <Shield className="mt-0.5 h-5 w-5 text-rose-500" />
            <div>
              <h2 className="text-base font-semibold">Privacy &amp; Data Deletion</h2>
              <p className="text-xs text-slate-500">
                Your resumes, profile, and application history are isolated per user. You can permanently delete your account at any time.
              </p>
            </div>
          </div>
          <Button variant="danger" size="sm" onClick={() => setDeleteOpen(true)}>
            <Trash2 className="h-3.5 w-3.5" /> Delete My Account
          </Button>
        </div>
      </Card>

      <ConfirmDialog
        open={deleteOpen}
        title="Permanently Delete Account?"
        description="This will permanently delete your profile, resumes, tailored versions, and application records. This action cannot be undone."
        confirmLabel="Delete Permanently"
        danger
        onConfirm={deleteAccount}
        onCancel={() => setDeleteOpen(false)}
      />
    </div>
  );
}
