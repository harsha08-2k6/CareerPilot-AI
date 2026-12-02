import React, { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { GraduationCap, Sparkles, CheckSquare, Square } from "lucide-react";
import { api } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, EmptyState } from "@/components/ui";

export function InterviewPrepPage() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const [selectedAppId, setSelectedAppId] = useState("");
  const [activeId, setActiveId] = useState(null);

  const { data: applications = [] } = useQuery({
    queryKey: ["applications"],
    queryFn: async () => (await api.get("/api/applications")).data,
  });

  const { data: interviews = [] } = useQuery({
    queryKey: ["interviews"],
    queryFn: async () => (await api.get("/api/interviews")).data,
  });

  const activeWorkspace = interviews.find((i) => i.id === activeId) || interviews[0] || null;

  const generateMutation = useMutation({
    mutationFn: async () => {
      const appId = selectedAppId || applications[0]?.id;
      if (!appId) throw new Error("Track an application first");
      return (await api.post("/api/interviews/generate", { application_id: appId })).data;
    },
    onSuccess: (created) => {
      toast("Interview preparation workspace generated!", "success");
      setActiveId(created.id);
      qc.invalidateQueries({ queryKey: ["interviews"] });
    },
    onError: (err) => toast(err?.message || "Failed to generate prep", "error"),
  });

  const toggleItem = async (itemKey) => {
    if (!activeWorkspace) return;
    const current = activeWorkspace.progress?.completed_items || [];
    const next = current.includes(itemKey) ? current.filter((x) => x !== itemKey) : [...current, itemKey];
    await api.put(`/api/interviews/${activeWorkspace.id}/progress`, { progress: { completed_items: next } });
    qc.invalidateQueries({ queryKey: ["interviews"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Interview Preparation Workspace</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Role-specific technical, behavioral, and STAR answers grounded strictly in your verified projects.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={selectedAppId}
            onChange={(e) => setSelectedAppId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">Select Application...</option>
            {applications.map((a) => (
              <option key={a.id} value={a.id}>{a.company} — {a.job_title}</option>
            ))}
          </select>
          <Button onClick={() => generateMutation.mutate()} disabled={generateMutation.isPending}>
            <Sparkles className="h-4 w-4" /> Generate Prep
          </Button>
        </div>
      </div>

      {!activeWorkspace ? (
        <EmptyState
          icon={<GraduationCap className="h-6 w-6" />}
          title="No interview workspaces yet"
          description="Select a tracked application above and click 'Generate Prep' to build a tailored preparation kit."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-4">
          <Card className="space-y-2 lg:sticky lg:top-20 lg:col-span-1 lg:max-h-[calc(100vh-7rem)] lg:self-start lg:overflow-y-auto">
            <h2 className="text-sm font-semibold">Workspaces</h2>
            {interviews.map((i) => (
              <button
                key={i.id}
                onClick={() => setActiveId(i.id)}
                className={`w-full rounded-lg border p-2.5 text-left text-xs ${
                  activeWorkspace.id === i.id ? "border-indigo-500 bg-indigo-500/10" : "border-slate-200 dark:border-slate-800"
                }`}
              >
                <div className="font-semibold">{i.company}</div>
                <div className="text-slate-500">{i.job_title}</div>
              </button>
            ))}
          </Card>

          <div className="space-y-6 lg:col-span-3">
            <Card>
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold">{activeWorkspace.company} — {activeWorkspace.job_title}</h2>
                  <p className="text-xs text-slate-500">{activeWorkspace.round_name}</p>
                </div>
                <Badge variant="info">
                  {(activeWorkspace.progress?.completed_items || []).length} topics completed
                </Badge>
              </div>
            </Card>

            <div className="grid gap-4 md:grid-cols-2">
              <Card>
                <h3 className="mb-3 text-sm font-semibold">Technical Questions</h3>
                <div className="space-y-2 text-xs">
                  {activeWorkspace.prep_workspace.technical_questions.map((q, idx) => {
                    const key = `tech-${idx}`;
                    const done = (activeWorkspace.progress?.completed_items || []).includes(key);
                    return (
                      <div key={key} onClick={() => toggleItem(key)} className="flex cursor-pointer items-start gap-2 rounded-md p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800/60">
                        {done ? <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" /> : <Square className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />}
                        <span className={done ? "line-through opacity-60" : ""}>{q}</span>
                      </div>
                    );
                  })}
                </div>
              </Card>

              <Card>
                <h3 className="mb-3 text-sm font-semibold">Coding Practice &amp; Revision Notes</h3>
                <ul className="space-y-2 text-xs text-slate-600 dark:text-slate-300">
                  {activeWorkspace.prep_workspace.coding_practice.map((c, idx) => (
                    <li key={idx} className="rounded-md bg-slate-100 px-2.5 py-1.5 dark:bg-slate-800/60">{c}</li>
                  ))}
                  {activeWorkspace.prep_workspace.revision_notes.map((r, idx) => (
                    <li key={`r-${idx}`} className="rounded-md border border-slate-200 px-2.5 py-1.5 dark:border-slate-800">{r}</li>
                  ))}
                </ul>
              </Card>
            </div>

            <Card>
              <h3 className="mb-3 text-sm font-semibold">STAR Answers (Grounded in Your Verified Projects)</h3>
              {activeWorkspace.prep_workspace.star_answers.length === 0 ? (
                <div className="text-xs text-slate-500">Add projects to your verified profile to generate project-specific STAR answers.</div>
              ) : (
                <div className="space-y-4">
                  {activeWorkspace.prep_workspace.star_answers.map((s, idx) => (
                    <div key={idx} className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                      <div className="font-semibold text-indigo-400">{s.question}</div>
                      <div className="mt-2 grid gap-1.5 text-slate-600 dark:text-slate-300">
                        <div><strong>Situation:</strong> {s.situation}</div>
                        <div><strong>Task:</strong> {s.task}</div>
                        <div><strong>Action:</strong> {s.action}</div>
                        <div><strong>Result:</strong> {s.result}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
