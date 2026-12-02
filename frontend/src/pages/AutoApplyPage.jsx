import React, { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Bot, Play, PauseOctagon, ShieldAlert, CheckCircle2 } from "lucide-react";
import { api } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, ConfirmDialog } from "@/components/ui";

export function AutoApplyPage() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const [query, setQuery] = useState("");
  const [confirmEnableOpen, setConfirmEnableOpen] = useState(false);

  const { data: settings } = useQuery({
    queryKey: ["automation-settings"],
    queryFn: async () => (await api.get("/api/automation/settings")).data,
  });

  const { data: logs = [] } = useQuery({
    queryKey: ["automation-logs"],
    queryFn: async () => (await api.get("/api/automation/logs")).data,
  });

  const runMutation = useMutation({
    mutationFn: async () => (await api.post("/api/automation/start", { query })).data,
    onSuccess: (res) => {
      toast(`Run ${res.run_id}: ${res.discovered} discovered, ${res.prepared} prepared, ${res.submitted} submitted.`, "success");
      qc.invalidateQueries({ queryKey: ["automation-logs"] });
      qc.invalidateQueries({ queryKey: ["applications"] });
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: () => toast("Automation run failed", "error"),
  });

  const pauseMutation = useMutation({
    mutationFn: async () => (await api.post("/api/automation/pause")).data,
    onSuccess: () => {
      toast("Auto-apply paused globally.", "info");
      qc.invalidateQueries({ queryKey: ["automation-settings"] });
    },
  });

  const stopMutation = useMutation({
    mutationFn: async () => (await api.post("/api/automation/stop")).data,
    onSuccess: () => {
      toast("ALL automations stopped and Auto-Apply turned OFF.", "info");
      qc.invalidateQueries({ queryKey: ["automation-settings"] });
    },
  });

  const confirmAndEnableAutoApply = async () => {
    await api.put("/api/automation/settings", {
      auto_apply_enabled: true,
      auto_apply_paused: false,
      has_confirmed_auto_apply: true,
      require_review_before_submit: false,
    });
    setConfirmEnableOpen(false);
    toast("Auto-Apply enabled with your configured safety limits.", "success");
    qc.invalidateQueries({ queryKey: ["automation-settings"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Auto-Apply Control Center</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Controlled, rule-bound career automation. Auto-Apply is OFF by default and never bypasses CAPTCHAs or fabricates data.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={() => pauseMutation.mutate()}>
            <PauseOctagon className="h-4 w-4 text-amber-400" /> PAUSE AUTO-APPLY
          </Button>
          <Button variant="danger" onClick={() => stopMutation.mutate()}>
            <ShieldAlert className="h-4 w-4" /> STOP ALL AUTOMATIONS
          </Button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold">
              <Bot className="h-5 w-5 text-indigo-400" />
              <span>Automation Status</span>
            </div>
            <Badge variant={settings?.auto_apply_enabled && !settings?.auto_apply_paused ? "success" : "default"}>
              {settings?.auto_apply_enabled ? (settings?.auto_apply_paused ? "PAUSED" : "ENABLED") : "OFF"}
            </Badge>
          </div>
          <div className="mt-4 space-y-2 text-xs text-slate-500 dark:text-slate-400">
            <div className="flex justify-between">
              <span>Min Match Score:</span>
              <span className="font-semibold text-slate-200">{settings?.min_match_score ?? 75}%</span>
            </div>
            <div className="flex justify-between">
              <span>Daily Limit:</span>
              <span className="font-semibold text-slate-200">{settings?.max_applications_per_day ?? 5} / day</span>
            </div>
            <div className="flex justify-between">
              <span>Weekly Limit:</span>
              <span className="font-semibold text-slate-200">{settings?.max_applications_per_week ?? 20} / week</span>
            </div>
          </div>

          <div className="mt-5 space-y-2">
            {!settings?.auto_apply_enabled && (
              <Button className="w-full" variant="outline" onClick={() => setConfirmEnableOpen(true)}>
                <CheckCircle2 className="h-4 w-4" /> Enable Auto-Apply
              </Button>
            )}
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <h2 className="text-base font-semibold">Run 15-Step Automation Pipeline</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Discovers jobs, deduplicates, checks eligibility, tailors resumes, prepares verified answers, and submits only where permitted.
          </p>
          <div className="mt-4 flex gap-3">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Optional search keyword (e.g. Data Engineering, AI, Python)..."
              className="flex-1 rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
            />
            <Button onClick={() => runMutation.mutate()} disabled={runMutation.isPending}>
              <Play className="h-4 w-4" />
              {runMutation.isPending ? "Running Pipeline..." : "Run Now"}
            </Button>
          </div>
        </Card>
      </div>

      <Card>
        <h2 className="mb-3 text-base font-semibold">Automation Execution Logs</h2>
        <div className="max-h-80 space-y-2 overflow-y-auto text-xs">
          {logs.length === 0 ? (
            <div className="py-6 text-center text-slate-500">No automation runs yet.</div>
          ) : (
            logs.map((l) => (
              <div key={l.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                <div>
                  <span className="font-mono text-[11px] text-slate-400">[{l.run_id}]</span>{" "}
                  <span className="font-semibold">{l.step}</span>: {l.message}
                </div>
                <Badge variant={l.status === "success" ? "success" : l.status === "error" ? "danger" : l.status === "warning" ? "warning" : "default"}>
                  {l.status}
                </Badge>
              </div>
            ))
          )}
        </div>
      </Card>

      <ConfirmDialog
        open={confirmEnableOpen}
        title="Confirm Enabling Auto-Apply"
        description="Auto-Apply will only submit applications on explicitly permitted sources when match score, eligibility, and daily/weekly limits are satisfied. It will never fabricate sensitive info or agree to legal terms. Proceed?"
        confirmLabel="Yes, Enable Auto-Apply"
        onConfirm={confirmAndEnableAutoApply}
        onCancel={() => setConfirmEnableOpen(false)}
      />
    </div>
  );
}
