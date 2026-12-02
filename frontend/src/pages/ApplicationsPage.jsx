import React, { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Kanban, ExternalLink, CheckCircle2, Sparkles, AlertCircle, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, EmptyState } from "@/components/ui";

const STATUSES = [
  "Saved",
  "Resume Ready",
  "Ready to Apply",
  "Applied",
  "Assessment",
  "Interview",
  "Rejected",
  "Offer",
];

export function ApplicationsPage() {
  const { toast } = useToast();
  const qc = useQueryClient();

  const [companyFilter, setCompanyFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedApp, setSelectedApp] = useState(null);
  const [answerDrafts, setAnswerDrafts] = useState({});

  const { data: applications = [] } = useQuery({
    queryKey: ["applications", companyFilter, statusFilter],
    queryFn: async () => {
      const p = new URLSearchParams();
      if (companyFilter) p.set("company", companyFilter);
      if (statusFilter !== "all") p.set("status", statusFilter);
      return (await api.get(`/api/applications?${p.toString()}`)).data;
    },
  });

  const statusMutation = useMutation({
    mutationFn: async ({ id, status }) =>
      (await api.put(`/api/applications/${id}/status`, { status })).data,
    onSuccess: (updated) => {
      toast(`Moved to ${updated.status}`, "success");
      qc.invalidateQueries({ queryKey: ["applications"] });
      qc.invalidateQueries({ queryKey: ["dashboard-analytics"] });
      if (selectedApp?.id === updated.id) setSelectedApp(updated);
    },
  });

  const prepareMutation = useMutation({
    mutationFn: async (id) => (await api.post(`/api/applications/${id}/prepare`)).data,
    onSuccess: (updated) => {
      toast("Tailored resume & answers prepared!", "success");
      setSelectedApp(updated);
      qc.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const submitMutation = useMutation({
    mutationFn: async ({ id, manual }) =>
      (await api.post(`/api/applications/${id}/submit`, { confirm_manual_submission: manual })).data,
    onSuccess: (updated) => {
      toast(
        updated.submission_confirmed ? "Application submitted & confirmed!" : "Prepared in Assisted mode — review external page.",
        updated.submission_confirmed ? "success" : "info"
      );
      setSelectedApp(updated);
      qc.invalidateQueries({ queryKey: ["applications"] });
      qc.invalidateQueries({ queryKey: ["dashboard-analytics"] });
    },
  });

  const saveAnswer = async (appId, answerId) => {
    const val = answerDrafts[answerId] || "";
    const res = await api.put(`/api/applications/${appId}/answers`, { answer_id: answerId, answer: val });
    setSelectedApp(res.data);
    toast("Answer saved & verified", "success");
    qc.invalidateQueries({ queryKey: ["applications"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Application Tracking Board</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Drag and drop cards across stages, prepare verified answers, and confirm submissions.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            placeholder="Filter by company..."
            value={companyFilter}
            onChange={(e) => setCompanyFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-transparent px-3 py-1.5 text-sm dark:border-slate-700"
          />
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="all">All Statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>

      {applications.length === 0 ? (
        <EmptyState
          icon={<Kanban className="h-6 w-6" />}
          title="No applications tracked yet"
          description="Track jobs from Discover Jobs or Recommended Jobs to manage them on your Kanban board."
        />
      ) : (
        <div className="flex gap-4 overflow-x-auto pb-4">
          {STATUSES.map((colStatus) => {
            const colApps = applications.filter((a) => a.status === colStatus);
            return (
              <div
                key={colStatus}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  const appId = e.dataTransfer.getData("text/plain");
                  if (appId) statusMutation.mutate({ id: appId, status: colStatus });
                }}
                className="min-w-[260px] flex-1 rounded-xl border border-slate-200 bg-slate-100/60 p-3 dark:border-slate-800 dark:bg-slate-900/40"
              >
                <div className="mb-3 flex items-center justify-between text-xs font-semibold">
                  <span>{colStatus}</span>
                  <Badge>{colApps.length}</Badge>
                </div>
                <div className="space-y-2.5">
                  {colApps.map((app) => (
                    <div
                      key={app.id}
                      draggable
                      onDragStart={(e) => e.dataTransfer.setData("text/plain", app.id)}
                      onClick={() => setSelectedApp(app)}
                      className="cursor-pointer rounded-lg border border-slate-200 bg-white p-3 shadow-sm transition-colors hover:border-indigo-500 dark:border-slate-800 dark:bg-slate-900"
                    >
                      <div className="text-sm font-semibold">{app.job_title}</div>
                      <div className="mt-0.5 text-xs text-slate-500">{app.company} • {app.location}</div>
                      <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[11px]">
                        {app.match_score !== null && <Badge variant="info">{app.match_score}%</Badge>}
                        {app.resume_version_id && <Badge variant="success">Tailored Resume</Badge>}
                        {app.external_application_id && <Badge>Ref: {app.external_application_id}</Badge>}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {selectedApp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <Card className="max-h-[88vh] w-full max-w-2xl overflow-y-auto">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold">{selectedApp.job_title}</h2>
                <p className="text-sm text-slate-500">{selectedApp.company} • {selectedApp.location}</p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={async () => {
                    await api.delete(`/api/applications/${selectedApp.id}`);
                    setSelectedApp(null);
                    qc.invalidateQueries({ queryKey: ["applications"] });
                    toast("Application deleted", "info");
                  }}
                >
                  <Trash2 className="h-4 w-4 text-rose-500" />
                </Button>
                <Button size="sm" variant="outline" onClick={() => setSelectedApp(null)}>Close</Button>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <select
                value={selectedApp.status}
                onChange={(e) => statusMutation.mutate({ id: selectedApp.id, status: e.target.value })}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              >
                {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>

              <Button size="sm" variant="secondary" onClick={() => prepareMutation.mutate(selectedApp.id)}>
                <Sparkles className="h-3.5 w-3.5" /> Prepare Resume &amp; Answers
              </Button>

              <a href={selectedApp.application_url} target="_blank" rel="noreferrer">
                <Button size="sm" variant="outline">
                  <ExternalLink className="h-3.5 w-3.5" /> Open Portal
                </Button>
              </a>

              {!selectedApp.submission_confirmed && (
                <Button size="sm" onClick={() => submitMutation.mutate({ id: selectedApp.id, manual: true })}>
                  <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Applied
                </Button>
              )}
            </div>

            <div className="mt-5 space-y-3">
              <h3 className="text-sm font-semibold">Prepared Application Answers</h3>
              {selectedApp.answers.length === 0 ? (
                <div className="text-xs text-slate-500">Click &quot;Prepare Resume &amp; Answers&quot; to generate verified responses.</div>
              ) : (
                selectedApp.answers.map((ans) => (
                  <div key={ans.id} className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                    <div className="flex items-center justify-between gap-2 font-medium">
                      <span>{ans.question}</span>
                      {ans.needs_user_input && (
                        <Badge variant="warning">
                          <AlertCircle className="h-3 w-3" /> Needs Input
                        </Badge>
                      )}
                    </div>
                    <textarea
                      rows={2}
                      value={answerDrafts[ans.id] ?? ans.answer}
                      onChange={(e) => setAnswerDrafts({ ...answerDrafts, [ans.id]: e.target.value })}
                      placeholder={ans.is_sensitive ? "Sensitive/legal field: please enter your truthful response manually." : ""}
                      className="mt-2 w-full rounded-md border border-slate-300 bg-transparent p-2 text-xs dark:border-slate-700"
                    />
                    <div className="mt-1.5 flex justify-end">
                      <Button size="sm" variant="outline" onClick={() => saveAnswer(selectedApp.id, ans.id)}>Save Answer</Button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
