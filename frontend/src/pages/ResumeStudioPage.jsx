import React, { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Upload, FileText, Download, CheckCircle2, Trash2, Star, Sparkles, Save } from "lucide-react";
import { api, downloadBlob } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, EmptyState } from "@/components/ui";

export function ResumeStudioPage() {
  const { toast } = useToast();
  const qc = useQueryClient();

  const [tab, setTab] = useState("resumes");
  const [title, setTitle] = useState("Data Engineering Resume");
  const [category, setCategory] = useState("data_engineering");
  const [file, setFile] = useState(null);
  const [selectedVersion, setSelectedVersion] = useState(null);
  const [editedSummary, setEditedSummary] = useState("");

  const { data: resumes = [] } = useQuery({
    queryKey: ["resumes"],
    queryFn: async () => (await api.get("/api/resumes")).data,
  });

  const { data: versions = [] } = useQuery({
    queryKey: ["resume-versions"],
    queryFn: async () => (await api.get("/api/resumes/versions")).data,
  });

  const { data: profile } = useQuery({
    queryKey: ["profile"],
    queryFn: async () => (await api.get("/api/profile")).data,
  });

  const [profileForm, setProfileForm] = useState({});
  const [skillsInput, setSkillsInput] = useState("");

  useEffect(() => {
    if (profile) {
      setProfileForm(profile);
      setSkillsInput(profile.skills.map((s) => s.name).join(", "));
    }
  }, [profile]);

  useEffect(() => {
    if (versions.length > 0 && !selectedVersion) {
      setSelectedVersion(versions[0]);
      setEditedSummary(String(versions[0].tailored_content?.summary || ""));
    }
  }, [versions, selectedVersion]);

  const uploadMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose a PDF or DOCX file");
      const fd = new FormData();
      fd.append("file", file);
      fd.append("title", title);
      fd.append("category", category);
      fd.append("is_primary", "true");
      fd.append("sync_to_profile", "true");
      return (await api.post("/api/resumes/upload", fd, { headers: { "Content-Type": "multipart/form-data" } })).data;
    },
    onSuccess: () => {
      toast("Resume uploaded, parsed, and synced to your profile!", "success");
      setFile(null);
      qc.invalidateQueries({ queryKey: ["resumes"] });
      qc.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (err) => {
      const msg = err?.response?.data?.detail || "Upload failed";
      toast(msg, "error");
    },
  });

  const saveProfileMutation = useMutation({
    mutationFn: async () => {
      const parsedSkills = skillsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
        .map((name) => ({ name, category: "technical", proficiency: "intermediate", is_verified: true }));
      return (
        await api.put("/api/profile", {
          full_name: profileForm.full_name,
          email: profileForm.email,
          phone: profileForm.phone,
          location: profileForm.location,
          current_city: profileForm.current_city,
          state: profileForm.state,
          country: profileForm.country || "India",
          headline: profileForm.headline,
          summary: profileForm.summary,
          current_degree: profileForm.current_degree,
          specialization: profileForm.specialization,
          education_status: profileForm.education_status,
          college: profileForm.college,
          graduation_year: profileForm.graduation_year ? Number(profileForm.graduation_year) : null,
          cgpa: profileForm.cgpa ? Number(profileForm.cgpa) : null,
          linkedin_url: profileForm.linkedin_url,
          github_url: profileForm.github_url,
          portfolio_url: profileForm.portfolio_url,
          availability: profileForm.availability,
          work_authorization_india: profileForm.work_authorization_india,
          expected_stipend_salary: profileForm.expected_stipend_salary,
          is_verified_by_user: true,
          skills: parsedSkills,
        })
      ).data;
    },
    onSuccess: () => {
      toast("Verified candidate profile saved!", "success");
      qc.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: () => toast("Failed to save profile", "error"),
  });

  const saveVersionMutation = useMutation({
    mutationFn: async (v) => {
      const updatedContent = { ...v.tailored_content, summary: editedSummary };
      return (await api.put(`/api/resumes/versions/${v.id}`, { tailored_content: updatedContent, is_verified: true })).data;
    },
    onSuccess: (updated) => {
      toast("Tailored resume updated & regenerated!", "success");
      setSelectedVersion(updated);
      qc.invalidateQueries({ queryKey: ["resume-versions"] });
    },
  });

  const toggleModification = async (modId) => {
    if (!selectedVersion) return;
    const next = { ...selectedVersion.accepted_changes, [modId]: !selectedVersion.accepted_changes[modId] };
    const res = await api.put(`/api/resumes/versions/${selectedVersion.id}`, { accepted_changes: next });
    setSelectedVersion(res.data);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Resume Studio &amp; Verified Profile</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Upload multiple resumes, verify extracted data, and inspect side-by-side tailored resumes.
          </p>
        </div>
        <div className="flex rounded-lg border border-slate-200 p-1 dark:border-slate-800">
          {["resumes", "profile", "tailored"].map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize transition-colors ${
                tab === t ? "bg-indigo-600 text-white" : "text-slate-500 hover:text-slate-200"
              }`}
            >
              {t === "resumes" ? "Resumes" : t === "profile" ? "Candidate Profile" : `Tailored Versions (${versions.length})`}
            </button>
          ))}
        </div>
      </div>

      {tab === "resumes" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card>
            <h2 className="text-base font-semibold">Upload Resume (PDF / DOCX)</h2>
            <p className="mt-1 text-xs text-slate-500">
              AI extracts your verified skills, education, and projects without inventing facts.
            </p>
            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium">Resume Label</label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Role Track</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="sde">Software Development</option>
                  <option value="data_engineering">Data Engineering</option>
                  <option value="ai_ml">AI / ML</option>
                  <option value="cloud">Cloud Engineering</option>
                  <option value="general">General</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Resume File</label>
                <input
                  type="file"
                  accept=".pdf,.docx"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="w-full text-xs"
                />
              </div>
              <Button
                className="w-full"
                disabled={!file || uploadMutation.isPending}
                onClick={() => uploadMutation.mutate()}
              >
                <Upload className="h-4 w-4" />
                {uploadMutation.isPending ? "Parsing Resume..." : "Upload & Analyze"}
              </Button>
            </div>
          </Card>

          <Card className="lg:col-span-2">
            <h2 className="mb-4 text-base font-semibold">Your Resumes</h2>
            {resumes.length === 0 ? (
              <EmptyState
                icon={<FileText className="h-6 w-6" />}
                title="No resumes uploaded"
                description="Upload your primary PDF or DOCX resume on the left to initialize your candidate profile."
              />
            ) : (
              <div className="space-y-3">
                {resumes.map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{r.title}</span>
                        {r.is_primary && <Badge variant="success">Primary</Badge>}
                        <Badge>{r.category}</Badge>
                      </div>
                      <div className="mt-0.5 text-xs text-slate-500">
                        {r.original_filename} • {r.file_type.toUpperCase()} • {Math.round(r.file_size_bytes / 1024)} KB
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {!r.is_primary && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={async () => {
                            await api.put(`/api/resumes/${r.id}/primary`);
                            qc.invalidateQueries({ queryKey: ["resumes"] });
                          }}
                        >
                          <Star className="h-3.5 w-3.5" /> Set Primary
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => downloadBlob(`/api/resumes/${r.id}/download?format=${r.file_type}`, r.original_filename)}
                      >
                        <Download className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          await api.delete(`/api/resumes/${r.id}`);
                          qc.invalidateQueries({ queryKey: ["resumes"] });
                          toast("Resume deleted", "info");
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === "profile" && (
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold">Verified Candidate Profile (Source of Truth)</h2>
              <p className="text-xs text-slate-500">All AI tailoring and application answers strictly use only this verified data.</p>
            </div>
            <div className="flex items-center gap-2">
              {profile?.is_verified_by_user && (
                <Badge variant="success"><CheckCircle2 className="h-3.5 w-3.5" /> Verified</Badge>
              )}
              <Button onClick={() => saveProfileMutation.mutate()} disabled={saveProfileMutation.isPending}>
                <Save className="h-4 w-4" /> Save &amp; Verify Profile
              </Button>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["Full Name", "full_name"],
              ["Email", "email"],
              ["Phone", "phone"],
              ["Location", "location"],
              ["Current City", "current_city"],
              ["State", "state"],
              ["Country", "country"],
              ["Current Degree", "current_degree"],
              ["Specialization", "specialization"],
              ["Education Status", "education_status"],
              ["College / University", "college"],
              ["Graduation Year", "graduation_year"],
              ["CGPA", "cgpa"],
              ["Work Authorization (India)", "work_authorization_india"],
              ["Expected Stipend / Salary", "expected_stipend_salary"],
              ["Availability", "availability"],
              ["LinkedIn URL", "linkedin_url"],
              ["GitHub URL", "github_url"],
              ["Portfolio URL", "portfolio_url"],
            ].map(([label, key]) => (
              <div key={key}>
                <label className="mb-1 block text-xs font-medium text-slate-500">{label}</label>
                <input
                  value={String(profileForm[key] ?? "")}
                  onChange={(e) => setProfileForm({ ...profileForm, [key]: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                />
              </div>
            ))}
          </div>

          <div className="mt-4">
            <label className="mb-1 block text-xs font-medium text-slate-500">Verified Technical Skills (comma-separated)</label>
            <textarea
              rows={2}
              value={skillsInput}
              onChange={(e) => setSkillsInput(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
            />
          </div>

          <div className="mt-4">
            <label className="mb-1 block text-xs font-medium text-slate-500">Professional Summary</label>
            <textarea
              rows={3}
              value={profileForm.summary || ""}
              onChange={(e) => setProfileForm({ ...profileForm, summary: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
            />
          </div>
        </Card>
      )}

      {tab === "tailored" && (
        <div className="grid gap-6 lg:grid-cols-4">
          <Card className="space-y-2 lg:sticky lg:top-20 lg:col-span-1 lg:max-h-[calc(100vh-7rem)] lg:self-start lg:overflow-y-auto">
            <h2 className="mb-2 text-sm font-semibold">Tailored Versions</h2>
            {versions.length === 0 ? (
              <div className="text-xs text-slate-500">Tailor a resume from Recommended Jobs to see versions here.</div>
            ) : (
              versions.map((v) => (
                <button
                  key={v.id}
                  onClick={() => {
                    setSelectedVersion(v);
                    setEditedSummary(String(v.tailored_content?.summary || ""));
                  }}
                  className={`w-full rounded-lg border p-2.5 text-left text-xs transition-colors ${
                    selectedVersion?.id === v.id
                      ? "border-indigo-500 bg-indigo-500/10"
                      : "border-slate-200 dark:border-slate-800"
                  }`}
                >
                  <div className="font-semibold">{v.version_name}</div>
                  <div className="mt-0.5 text-slate-500">{v.modifications.length} modifications</div>
                </button>
              ))
            )}
          </Card>

          <Card className="lg:col-span-3">
            {!selectedVersion ? (
              <EmptyState
                icon={<Sparkles className="h-6 w-6" />}
                title="Select a tailored resume"
                description="Choose a tailored version on the left or generate one from Recommended Jobs."
              />
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold">{selectedVersion.version_name}</h2>
                    <p className="text-xs text-slate-500">Side-by-side comparison &amp; ATS export</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => downloadBlob(`/api/resumes/${selectedVersion.id}/download?format=pdf`, `${selectedVersion.version_name}.pdf`)}
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => downloadBlob(`/api/resumes/${selectedVersion.id}/download?format=docx`, `${selectedVersion.version_name}.docx`)}
                    >
                      <Download className="h-3.5 w-3.5" /> DOCX
                    </Button>
                    <Button size="sm" onClick={() => saveVersionMutation.mutate(selectedVersion)}>
                      <Save className="h-3.5 w-3.5" /> Save Edits
                    </Button>
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 p-4 text-xs dark:border-slate-800">
                    <div className="mb-2 font-semibold uppercase tracking-wider text-slate-500">Original Resume</div>
                    <div className="mb-2 font-medium">Summary:</div>
                    <p className="text-slate-500">{String(selectedVersion.original_content?.summary || "(Empty)")}</p>
                    <div className="mb-1 mt-3 font-medium">Skills Order:</div>
                    <p className="text-slate-500">
                      {(selectedVersion.original_content?.skills || []).join(", ")}
                    </p>
                  </div>

                  <div className="rounded-lg border border-indigo-500/40 bg-indigo-500/5 p-4 text-xs">
                    <div className="mb-2 font-semibold uppercase tracking-wider text-indigo-400">Tailored Resume (Editable)</div>
                    <div className="mb-1 font-medium">Summary:</div>
                    <textarea
                      rows={3}
                      value={editedSummary}
                      onChange={(e) => setEditedSummary(e.target.value)}
                      className="w-full rounded-md border border-slate-700 bg-slate-950/60 p-2 text-xs"
                    />
                    <div className="mb-1 mt-3 font-medium">Prioritized Skills:</div>
                    <p className="text-emerald-400">
                      {(selectedVersion.tailored_content?.skills || []).join(", ")}
                    </p>
                  </div>
                </div>

                <div>
                  <h3 className="mb-2 text-sm font-semibold">Highlighted Modifications</h3>
                  <div className="space-y-2">
                    {selectedVersion.modifications.map((m) => {
                      const accepted = selectedVersion.accepted_changes?.[m.id] ?? true;
                      return (
                        <div key={m.id} className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                          <div>
                            <div className="font-semibold capitalize">{m.section} — {m.reason}</div>
                            <div className="mt-1 text-rose-400 line-through">{m.before}</div>
                            <div className="mt-0.5 text-emerald-400">{m.after}</div>
                          </div>
                          <Button size="sm" variant={accepted ? "secondary" : "outline"} onClick={() => toggleModification(m.id)}>
                            {accepted ? "Accepted" : "Rejected"}
                          </Button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
