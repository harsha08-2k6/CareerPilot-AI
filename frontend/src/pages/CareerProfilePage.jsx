import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  UserCheck,
  Plus,
  Trash2,
  Save,
  ArrowLeft,
  ArrowRight,
  Download,
  FileText,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
} from "lucide-react";
import { api, downloadBlob } from "@/services/api";
import { useToast } from "@/context/ToastContext";
import { Badge, Button, Card, Skeleton } from "@/components/ui";

const SECTIONS = [
  { id: 1, label: "1. Personal Info" },
  { id: 2, label: "2. Career & Preferences" },
  { id: 3, label: "3. Education" },
  { id: 4, label: "4. Technical Skills" },
  { id: 5, label: "5. Projects" },
  { id: 6, label: "6. Coding & Security Profiles" },
  { id: 7, label: "7. Certifications" },
  { id: 8, label: "8. Work Experience" },
  { id: 9, label: "9. Achievements & Activities" },
  { id: 10, label: "10. Additional Info" },
  { id: 11, label: "Master Resume Builder" },
];

const SKILL_CATEGORIES = [
  "Programming Languages",
  "Web Development",
  "Backend Development",
  "Frontend Development",
  "Databases",
  "Cybersecurity",
  "Network Security",
  "Ethical Hacking",
  "Penetration Testing",
  "Vulnerability Assessment",
  "Digital Forensics",
  "Information Security",
  "Cloud Security",
  "DevSecOps",
  "Tools and Platforms",
  "Operating Systems",
  "Other Skills",
];

const CODING_PLATFORMS = [
  "LeetCode",
  "HackerRank",
  "CodeChef",
  "Codeforces",
  "GeeksforGeeks",
  "HackerEarth",
  "AtCoder",
  "GitHub",
  "GitLab",
  "TryHackMe",
  "Hack The Box",
  "PortSwigger Web Security Academy",
  "Other",
];

const ACHIEVEMENT_CATEGORIES = [
  "Hackathon",
  "Cybersecurity Competition",
  "CTF Competition",
  "Bug Bounty",
  "Coding Competition",
  "Technical Event",
  "Academic Achievement",
  "Award",
  "Leadership Role",
  "Club Membership",
  "Volunteering",
  "Publication / Research Paper",
  "Workshop / Security Lab",
  "Other",
];

const csvToList = (v) =>
  String(v || "")
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

const listToCsv = (arr) => (Array.isArray(arr) ? arr.join(", ") : "");

export function CareerProfilePage() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [activeSec, setActiveSec] = useState(1);
  const [form, setForm] = useState({});
  const [masterPreview, setMasterPreview] = useState(null);
  const [hiddenSections, setHiddenSections] = useState([]);

  const { data: profile, isLoading } = useQuery({
    queryKey: ["profile"],
    queryFn: async () => (await api.get("/api/profile")).data,
  });

  const { data: completion, refetch: refetchCompletion } = useQuery({
    queryKey: ["profile-completion"],
    queryFn: async () => (await api.get("/api/profile/completion")).data,
  });

  useEffect(() => {
    if (profile) {
      const edu = profile.education_items?.length
        ? profile.education_items
        : [
            {
              institution: profile.college || "",
              degree: profile.current_degree || "BTech Computer Science and Engineering",
              specialization: profile.specialization || "Cybersecurity",
              education_level: "Undergraduate",
              start_year: 2023,
              graduation_year: profile.graduation_year || 2027,
              status: "Pursuing",
              gpa_or_percentage: profile.cgpa ? String(profile.cgpa) : "",
              grading_scale: "10.0 CGPA",
              relevant_coursework: [],
              academic_achievements: [],
              is_current: true,
            },
          ];
      setForm({ ...profile, education_items: edu });
      setHiddenSections(profile.master_resume_config?.hidden_sections || []);
    }
  }, [profile]);

  const saveMutation = useMutation({
    mutationFn: async (payload) => (await api.put("/api/profile", payload)).data,
    onSuccess: () => {
      toast("Career profile saved!", "success");
      qc.invalidateQueries({ queryKey: ["profile"] });
      refetchCompletion();
    },
    onError: () => toast("Failed to save profile", "error"),
  });

  const handleSave = async (nextStep = null, exitAfter = false) => {
    const payload = {
      ...form,
      graduation_year: form.graduation_year ? Number(form.graduation_year) : null,
      cgpa: form.cgpa ? Number(form.cgpa) : null,
      is_verified_by_user: true,
    };
    await saveMutation.mutateAsync(payload);
    if (exitAfter) {
      navigate("/");
    } else if (nextStep) {
      setActiveSec(nextStep);
    }
  };

  const fetchPublicCodingStats = async (idx) => {
    const item = form.coding_profiles[idx];
    const res = (
      await api.post("/api/profile/coding-profiles/fetch", {
        platform: item.platform,
        username: item.username,
      })
    ).data;
    const updated = [...form.coding_profiles];
    updated[idx] = {
      ...item,
      profile_url: res.profile_url || item.profile_url,
      global_rank: res.global_rank || item.global_rank,
      problems_solved: res.problems_solved ?? item.problems_solved,
      badges: res.badges || item.badges,
      data_source: res.data_source,
    };
    setForm({ ...form, coding_profiles: updated });
    toast(res.message, res.fetched ? "success" : "info");
  };

  const buildMasterResume = async () => {
    await handleSave();
    const data = (
      await api.post("/api/profile/master-resume", { hidden_sections: hiddenSections })
    ).data;
    setMasterPreview(data);
    toast("Master Resume generated from your verified profile!", "success");
  };

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-28" />
        <Skeleton className="h-96" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header & Completion Dashboard */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600/20 text-indigo-400">
              <UserCheck className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">My Career Profile &amp; Master Resume</h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Complete source of truth for Indian job matching, tailored resumes, and automated applications.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => handleSave(null, true)} disabled={saveMutation.isPending}>
              Save &amp; Exit
            </Button>
            <Button size="sm" onClick={() => handleSave()} disabled={saveMutation.isPending}>
              <Save className="h-4 w-4" /> Save Profile
            </Button>
          </div>
        </div>

        {completion && (
          <div className="mt-4 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold">
                Profile Completion: {completion.completion_percentage}%
              </span>
              <span className="text-slate-500">
                Last updated: {completion.last_updated ? new Date(completion.last_updated).toLocaleDateString() : "Today"}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div
                className="h-full bg-gradient-to-r from-indigo-500 to-emerald-500 transition-all"
                style={{ width: `${completion.completion_percentage}%` }}
              />
            </div>
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              {completion.completed_sections.map((s) => (
                <Badge key={s} variant="success"><CheckCircle2 className="h-3 w-3" /> {s}</Badge>
              ))}
              {completion.missing_sections.map((s) => (
                <Badge key={s} variant="warning"><AlertCircle className="h-3 w-3" /> {s}</Badge>
              ))}
            </div>
          </div>
        )}
      </Card>

      {/* Main 10-Section Wizard */}
      <div className="grid gap-6 lg:grid-cols-4">
        <Card className="space-y-1 p-3 lg:sticky lg:top-20 lg:col-span-1 lg:max-h-[calc(100vh-7rem)] lg:self-start lg:overflow-y-auto">
          {SECTIONS.map((s) => (
            <button
              key={s.id}
              onClick={() => setActiveSec(s.id)}
              className={`w-full rounded-lg px-3 py-2 text-left text-xs font-medium transition-colors ${
                activeSec === s.id
                  ? "bg-indigo-600 text-white"
                  : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              {s.label}
            </button>
          ))}
        </Card>

        <Card className="lg:col-span-3">
          {/* SECTION 1: Personal Info */}
          {activeSec === 1 && (
            <div className="space-y-4">
              <h2 className="text-base font-semibold">Section 1: Personal Information</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {[
                  ["Full Name *", "full_name"],
                  ["Professional Name (optional)", "professional_name"],
                  ["Email Address *", "email"],
                  ["Primary Phone *", "phone"],
                  ["Alternate Phone (optional)", "alternate_phone"],
                  ["Current City *", "current_city"],
                  ["State *", "state"],
                  ["Country *", "country"],
                  ["Current Address (optional)", "current_address"],
                  ["LinkedIn Profile URL", "linkedin_url"],
                  ["GitHub Profile URL", "github_url"],
                  ["Personal Portfolio URL", "portfolio_url"],
                  ["Professional Website (optional)", "website_url"],
                  ["Profile Photo URL (optional)", "photo_url"],
                ].map(([label, key]) => (
                  <div key={key}>
                    <label className="mb-1 block text-xs text-slate-400">{label}</label>
                    <input
                      value={String(form[key] ?? "")}
                      onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                      className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* SECTION 2: Career Objective & Preferences */}
          {activeSec === 2 && (
            <div className="space-y-4">
              <h2 className="text-base font-semibold">Section 2: Career Objective &amp; Preferences</h2>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Career Objective</label>
                <textarea
                  rows={2}
                  value={form.career_objective || ""}
                  onChange={(e) => setForm({ ...form, career_objective: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Professional Summary</label>
                <textarea
                  rows={3}
                  value={form.summary || ""}
                  onChange={(e) => setForm({ ...form, summary: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Preferred Job Roles (comma-separated)</label>
                  <input
                    value={listToCsv(form.preferred_roles)}
                    onChange={(e) => setForm({ ...form, preferred_roles: csvToList(e.target.value) })}
                    placeholder="Cybersecurity Intern, SOC Analyst, Software Engineer"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Preferred Indian Locations (comma-separated)</label>
                  <input
                    value={listToCsv(form.preferred_locations)}
                    onChange={(e) => setForm({ ...form, preferred_locations: csvToList(e.target.value) })}
                    placeholder="Hyderabad, Bengaluru, Chennai, Pune, Remote"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Preferred Industries (comma-separated)</label>
                  <input
                    value={listToCsv(form.preferred_industries)}
                    onChange={(e) => setForm({ ...form, preferred_industries: csvToList(e.target.value) })}
                    placeholder="Cybersecurity, Cloud, FinTech, SaaS"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Preferred Work Mode</label>
                  <select
                    value={form.work_mode_preference || "any"}
                    onChange={(e) => setForm({ ...form, work_mode_preference: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="any">Any (Remote / Hybrid / On-site)</option>
                    <option value="remote">Remote</option>
                    <option value="hybrid">Hybrid</option>
                    <option value="onsite">On-site</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Expected Stipend (Internships)</label>
                  <input
                    value={form.expected_stipend || ""}
                    onChange={(e) => setForm({ ...form, expected_stipend: e.target.value })}
                    placeholder="e.g. INR 25,000 - 45,000 / month"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Expected Salary (Full-time)</label>
                  <input
                    value={form.expected_salary || ""}
                    onChange={(e) => setForm({ ...form, expected_salary: e.target.value })}
                    placeholder="e.g. INR 6 - 10 LPA"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Earliest Joining Date</label>
                  <input
                    value={form.earliest_joining_date || ""}
                    onChange={(e) => setForm({ ...form, earliest_joining_date: e.target.value })}
                    placeholder="e.g. Immediate / May 2027"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Availability / Notice Period</label>
                  <input
                    value={form.availability || ""}
                    onChange={(e) => setForm({ ...form, availability: e.target.value })}
                    placeholder="e.g. Available for 6-month internship"
                    className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={Boolean(form.willing_to_relocate_india)}
                  onChange={(e) => setForm({ ...form, willing_to_relocate_india: e.target.checked })}
                />
                Willing to relocate within India
              </label>
            </div>
          )}

          {/* SECTION 3: Education */}
          {activeSec === 3 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Section 3: Education Details</h2>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      education_items: [
                        ...(form.education_items || []),
                        {
                          institution: "",
                          degree: "",
                          specialization: "",
                          education_level: "Undergraduate",
                          start_year: 2023,
                          graduation_year: 2027,
                          status: "Pursuing",
                          gpa_or_percentage: "",
                          grading_scale: "10.0 CGPA",
                          relevant_coursework: [],
                          academic_achievements: [],
                          is_current: true,
                        },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Another Education
                </Button>
              </div>
              {(form.education_items || []).map((edu, idx) => (
                <div key={idx} className="space-y-3 rounded-lg border border-slate-800 p-4 text-xs">
                  <div className="flex justify-between">
                    <span className="font-semibold">Education #{idx + 1}</span>
                    <button
                      onClick={() =>
                        setForm({ ...form, education_items: form.education_items.filter((_, i) => i !== idx) })
                      }
                      className="text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <input
                      placeholder="Institution / University"
                      value={edu.institution}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, institution: e.target.value };
                        setForm({ ...form, education_items: next, college: idx === 0 ? e.target.value : form.college });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Degree (e.g. BTech CSE)"
                      value={edu.degree}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, degree: e.target.value };
                        setForm({ ...form, education_items: next, current_degree: idx === 0 ? e.target.value : form.current_degree });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Specialization (e.g. Cybersecurity)"
                      value={edu.specialization || ""}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, specialization: e.target.value };
                        setForm({ ...form, education_items: next, specialization: idx === 0 ? e.target.value : form.specialization });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <select
                      value={edu.status || "Pursuing"}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, status: e.target.value };
                        setForm({ ...form, education_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
                    >
                      <option value="Pursuing">Pursuing</option>
                      <option value="Completed">Completed</option>
                    </select>
                    <input
                      type="number"
                      placeholder="Start Year"
                      value={edu.start_year || ""}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, start_year: e.target.value ? Number(e.target.value) : null };
                        setForm({ ...form, education_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      type="number"
                      placeholder="Graduation Year"
                      value={edu.graduation_year || ""}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        const yr = e.target.value ? Number(e.target.value) : null;
                        next[idx] = { ...edu, graduation_year: yr };
                        setForm({ ...form, education_items: next, graduation_year: idx === 0 ? yr : form.graduation_year });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="CGPA / Percentage"
                      value={edu.gpa_or_percentage || ""}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, gpa_or_percentage: e.target.value };
                        setForm({ ...form, education_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Grading Scale (e.g. 10.0 CGPA)"
                      value={edu.grading_scale || ""}
                      onChange={(e) => {
                        const next = [...form.education_items];
                        next[idx] = { ...edu, grading_scale: e.target.value };
                        setForm({ ...form, education_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                  </div>
                  <input
                    placeholder="Relevant Coursework (comma-separated)"
                    value={listToCsv(edu.relevant_coursework)}
                    onChange={(e) => {
                      const next = [...form.education_items];
                      next[idx] = { ...edu, relevant_coursework: csvToList(e.target.value) };
                      setForm({ ...form, education_items: next });
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                </div>
              ))}
            </div>
          )}

          {/* SECTION 4: Categorized Technical Skills */}
          {activeSec === 4 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-semibold">Section 4: Technical &amp; Cybersecurity Skills</h2>
                  <p className="text-xs text-slate-500">Add only skills you genuinely possess.</p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      skills: [
                        ...(form.skills || []),
                        { name: "", category: "Programming Languages", proficiency: "Intermediate", experience_duration: "", last_used: "", is_verified: true },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Skill
                </Button>
              </div>
              <div className="space-y-2">
                {(form.skills || []).map((sk, idx) => (
                  <div key={idx} className="grid items-center gap-2 rounded-lg border border-slate-800 p-2.5 text-xs sm:grid-cols-5">
                    <input
                      placeholder="Skill name"
                      value={sk.name}
                      onChange={(e) => {
                        const next = [...form.skills];
                        next[idx] = { ...sk, name: e.target.value };
                        setForm({ ...form, skills: next });
                      }}
                      className="rounded-md border border-slate-700 bg-transparent px-2.5 py-1.5"
                    />
                    <select
                      value={sk.category}
                      onChange={(e) => {
                        const next = [...form.skills];
                        next[idx] = { ...sk, category: e.target.value };
                        setForm({ ...form, skills: next });
                      }}
                      className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1.5"
                    >
                      {SKILL_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                    <select
                      value={sk.proficiency}
                      onChange={(e) => {
                        const next = [...form.skills];
                        next[idx] = { ...sk, proficiency: e.target.value };
                        setForm({ ...form, skills: next });
                      }}
                      className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1.5"
                    >
                      <option value="Beginner">Beginner</option>
                      <option value="Intermediate">Intermediate</option>
                      <option value="Advanced">Advanced</option>
                    </select>
                    <input
                      placeholder="Experience (opt.)"
                      value={sk.experience_duration || ""}
                      onChange={(e) => {
                        const next = [...form.skills];
                        next[idx] = { ...sk, experience_duration: e.target.value };
                        setForm({ ...form, skills: next });
                      }}
                      className="rounded-md border border-slate-700 bg-transparent px-2.5 py-1.5"
                    />
                    <div className="flex justify-end">
                      <button
                        onClick={() => setForm({ ...form, skills: form.skills.filter((_, i) => i !== idx) })}
                        className="text-rose-400"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* SECTION 5: Projects */}
          {activeSec === 5 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Section 5: Projects</h2>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      projects: [
                        ...(form.projects || []),
                        { title: "", description: "", problem_statement: "", solution: "", tech_stack: [], key_features: [], user_role: "", project_url: "", live_demo_url: "", category: "Cybersecurity", achievements: [], is_featured: false },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Project
                </Button>
              </div>
              {(form.projects || []).map((proj, idx) => (
                <div key={idx} className="space-y-3 rounded-lg border border-slate-800 p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <label className="flex items-center gap-2 font-semibold">
                      <input
                        type="checkbox"
                        checked={Boolean(proj.is_featured)}
                        onChange={(e) => {
                          const next = [...form.projects];
                          next[idx] = { ...proj, is_featured: e.target.checked };
                          setForm({ ...form, projects: next });
                        }}
                      />
                      Featured Project #{idx + 1}
                    </label>
                    <button
                      onClick={() => setForm({ ...form, projects: form.projects.filter((_, i) => i !== idx) })}
                      className="text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <input
                      placeholder="Project Title"
                      value={proj.title}
                      onChange={(e) => {
                        const next = [...form.projects];
                        next[idx] = { ...proj, title: e.target.value };
                        setForm({ ...form, projects: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Category (e.g. Cybersecurity, Web, AI)"
                      value={proj.category || ""}
                      onChange={(e) => {
                        const next = [...form.projects];
                        next[idx] = { ...proj, category: e.target.value };
                        setForm({ ...form, projects: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="GitHub Repository URL"
                      value={proj.project_url || ""}
                      onChange={(e) => {
                        const next = [...form.projects];
                        next[idx] = { ...proj, project_url: e.target.value };
                        setForm({ ...form, projects: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Live Demo URL (optional)"
                      value={proj.live_demo_url || ""}
                      onChange={(e) => {
                        const next = [...form.projects];
                        next[idx] = { ...proj, live_demo_url: e.target.value };
                        setForm({ ...form, projects: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                  </div>
                  <textarea
                    rows={2}
                    placeholder="Description / Problem Statement & Solution"
                    value={proj.description || ""}
                    onChange={(e) => {
                      const next = [...form.projects];
                      next[idx] = { ...proj, description: e.target.value };
                      setForm({ ...form, projects: next });
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                  <input
                    placeholder="Technologies Used (comma-separated)"
                    value={listToCsv(proj.tech_stack)}
                    onChange={(e) => {
                      const next = [...form.projects];
                      next[idx] = { ...proj, tech_stack: csvToList(e.target.value) };
                      setForm({ ...form, projects: next });
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                </div>
              ))}
            </div>
          )}

          {/* SECTION 6: Coding & Cybersecurity Profiles */}
          {activeSec === 6 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-semibold">Section 6: Coding &amp; Cybersecurity Learning Profiles</h2>
                  <p className="text-xs text-slate-500">
                    Public stats are fetched for GitHub/LeetCode when available; all other entries are clearly marked user-provided.
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      coding_profiles: [
                        ...(form.coding_profiles || []),
                        { platform: "LeetCode", username: "", profile_url: "", rating: "", global_rank: "", problems_solved: null, labs_completed: null, badges: [], data_source: "user_provided" },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Platform
                </Button>
              </div>
              {(form.coding_profiles || []).map((cp, idx) => (
                <div key={idx} className="space-y-3 rounded-lg border border-slate-800 p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Badge variant={cp.data_source === "api_verified" ? "success" : "default"}>
                        {cp.data_source === "api_verified" ? "API Verified" : "User Provided"}
                      </Badge>
                      {(cp.platform === "GitHub" || cp.platform === "LeetCode") && (
                        <Button size="sm" variant="ghost" onClick={() => fetchPublicCodingStats(idx)}>
                          <RefreshCw className="h-3 w-3" /> Fetch Public Info
                        </Button>
                      )}
                    </div>
                    <button
                      onClick={() => setForm({ ...form, coding_profiles: form.coding_profiles.filter((_, i) => i !== idx) })}
                      className="text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-3">
                    <select
                      value={cp.platform}
                      onChange={(e) => {
                        const next = [...form.coding_profiles];
                        next[idx] = { ...cp, platform: e.target.value };
                        setForm({ ...form, coding_profiles: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
                    >
                      {CODING_PLATFORMS.map((p) => <option key={p} value={p}>{p}</option>)}
                    </select>
                    <input
                      placeholder="Username"
                      value={cp.username || ""}
                      onChange={(e) => {
                        const next = [...form.coding_profiles];
                        next[idx] = { ...cp, username: e.target.value };
                        setForm({ ...form, coding_profiles: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Profile URL"
                      value={cp.profile_url || ""}
                      onChange={(e) => {
                        const next = [...form.coding_profiles];
                        next[idx] = { ...cp, profile_url: e.target.value };
                        setForm({ ...form, coding_profiles: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Rating (optional)"
                      value={cp.rating || ""}
                      onChange={(e) => {
                        const next = [...form.coding_profiles];
                        next[idx] = { ...cp, rating: e.target.value };
                        setForm({ ...form, coding_profiles: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      type="number"
                      placeholder="Problems Solved (opt.)"
                      value={cp.problems_solved ?? ""}
                      onChange={(e) => {
                        const next = [...form.coding_profiles];
                        next[idx] = { ...cp, problems_solved: e.target.value ? Number(e.target.value) : null };
                        setForm({ ...form, coding_profiles: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      type="number"
                      placeholder="Labs Completed (opt.)"
                      value={cp.labs_completed ?? ""}
                      onChange={(e) => {
                        const next = [...form.coding_profiles];
                        next[idx] = { ...cp, labs_completed: e.target.value ? Number(e.target.value) : null };
                        setForm({ ...form, coding_profiles: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* SECTION 7: Certifications */}
          {activeSec === 7 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Section 7: Certifications</h2>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      certifications: [
                        ...(form.certifications || []),
                        { name: "", issuer: "", issue_date: "", expiration_date: "", credential_id: "", credential_url: "", description: "" },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Certification
                </Button>
              </div>
              {(form.certifications || []).map((cert, idx) => (
                <div key={idx} className="grid gap-3 rounded-lg border border-slate-800 p-4 text-xs sm:grid-cols-2">
                  <input
                    placeholder="Certification Name"
                    value={cert.name}
                    onChange={(e) => {
                      const next = [...form.certifications];
                      next[idx] = { ...cert, name: e.target.value };
                      setForm({ ...form, certifications: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                  <input
                    placeholder="Issuing Organization"
                    value={cert.issuer || ""}
                    onChange={(e) => {
                      const next = [...form.certifications];
                      next[idx] = { ...cert, issuer: e.target.value };
                      setForm({ ...form, certifications: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                  <input
                    placeholder="Issue Date"
                    value={cert.issue_date || ""}
                    onChange={(e) => {
                      const next = [...form.certifications];
                      next[idx] = { ...cert, issue_date: e.target.value };
                      setForm({ ...form, certifications: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                  <input
                    placeholder="Credential Verification URL"
                    value={cert.credential_url || ""}
                    onChange={(e) => {
                      const next = [...form.certifications];
                      next[idx] = { ...cert, credential_url: e.target.value };
                      setForm({ ...form, certifications: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                </div>
              ))}
            </div>
          )}

          {/* SECTION 8: Internship & Work Experience */}
          {activeSec === 8 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Section 8: Internship &amp; Work Experience</h2>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      work_experience_items: [
                        ...(form.work_experience_items || []),
                        { company_name: "", job_title: "", employment_type: "Internship", location: "", start_date: "", end_date: "", is_current: false, responsibilities: [], technologies_used: [], achievements: [], status: "Completed", company_website: "" },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Experience
                </Button>
              </div>
              {(form.work_experience_items || []).length === 0 && (
                <div className="text-xs text-slate-500">No professional experience added yet — totally fine for students and freshers!</div>
              )}
              {(form.work_experience_items || []).map((exp, idx) => (
                <div key={idx} className="space-y-3 rounded-lg border border-slate-800 p-4 text-xs">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <input
                      placeholder="Company Name"
                      value={exp.company_name}
                      onChange={(e) => {
                        const next = [...form.work_experience_items];
                        next[idx] = { ...exp, company_name: e.target.value };
                        setForm({ ...form, work_experience_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <input
                      placeholder="Job Title"
                      value={exp.job_title}
                      onChange={(e) => {
                        const next = [...form.work_experience_items];
                        next[idx] = { ...exp, job_title: e.target.value };
                        setForm({ ...form, work_experience_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                    <select
                      value={exp.employment_type}
                      onChange={(e) => {
                        const next = [...form.work_experience_items];
                        next[idx] = { ...exp, employment_type: e.target.value };
                        setForm({ ...form, work_experience_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
                    >
                      <option value="Internship">Internship</option>
                      <option value="Full-time">Full-time</option>
                      <option value="Part-time">Part-time</option>
                      <option value="Freelance">Freelance</option>
                      <option value="Research">Research</option>
                    </select>
                    <input
                      placeholder="Location"
                      value={exp.location || ""}
                      onChange={(e) => {
                        const next = [...form.work_experience_items];
                        next[idx] = { ...exp, location: e.target.value };
                        setForm({ ...form, work_experience_items: next });
                      }}
                      className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                    />
                  </div>
                  <input
                    placeholder="Technologies Used (comma-separated)"
                    value={listToCsv(exp.technologies_used)}
                    onChange={(e) => {
                      const next = [...form.work_experience_items];
                      next[idx] = { ...exp, technologies_used: csvToList(e.target.value) };
                      setForm({ ...form, work_experience_items: next });
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                </div>
              ))}
            </div>
          )}

          {/* SECTION 9: Achievements & Activities */}
          {activeSec === 9 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Section 9: Achievements &amp; Activities</h2>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setForm({
                      ...form,
                      achievement_items: [
                        ...(form.achievement_items || []),
                        { category: "Hackathon", title: "", organization: "", date: "", description: "", verification_link: "" },
                      ],
                    })
                  }
                >
                  <Plus className="h-3.5 w-3.5" /> Add Achievement
                </Button>
              </div>
              {(form.achievement_items || []).map((ach, idx) => (
                <div key={idx} className="grid gap-3 rounded-lg border border-slate-800 p-4 text-xs sm:grid-cols-2">
                  <select
                    value={ach.category}
                    onChange={(e) => {
                      const next = [...form.achievement_items];
                      next[idx] = { ...ach, category: e.target.value };
                      setForm({ ...form, achievement_items: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2"
                  >
                    {ACHIEVEMENT_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                  <input
                    placeholder="Title"
                    value={ach.title}
                    onChange={(e) => {
                      const next = [...form.achievement_items];
                      next[idx] = { ...ach, title: e.target.value };
                      setForm({ ...form, achievement_items: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                  <input
                    placeholder="Organization / Event"
                    value={ach.organization || ""}
                    onChange={(e) => {
                      const next = [...form.achievement_items];
                      next[idx] = { ...ach, organization: e.target.value };
                      setForm({ ...form, achievement_items: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                  <input
                    placeholder="Verification Link (optional)"
                    value={ach.verification_link || ""}
                    onChange={(e) => {
                      const next = [...form.achievement_items];
                      next[idx] = { ...ach, verification_link: e.target.value };
                      setForm({ ...form, achievement_items: next });
                    }}
                    className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                  />
                </div>
              ))}
            </div>
          )}

          {/* SECTION 10: Additional Information */}
          {activeSec === 10 && (
            <div className="space-y-4">
              <h2 className="text-base font-semibold">Section 10: Additional Information (Optional)</h2>
              <div className="grid gap-3 sm:grid-cols-2 text-xs">
                <input
                  placeholder="Languages Known (comma-separated)"
                  value={listToCsv(form.languages_known)}
                  onChange={(e) => setForm({ ...form, languages_known: csvToList(e.target.value) })}
                  className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                />
                <input
                  placeholder="Soft Skills (comma-separated)"
                  value={listToCsv(form.soft_skills)}
                  onChange={(e) => setForm({ ...form, soft_skills: csvToList(e.target.value) })}
                  className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                />
                <input
                  placeholder="Work Authorization in India"
                  value={form.work_authorization_india || ""}
                  onChange={(e) => setForm({ ...form, work_authorization_india: e.target.value })}
                  className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                />
                <input
                  placeholder="Preferred Employment Type"
                  value={form.preferred_employment_type || ""}
                  onChange={(e) => setForm({ ...form, preferred_employment_type: e.target.value })}
                  className="rounded-lg border border-slate-700 bg-transparent px-3 py-2"
                />
              </div>
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={Boolean(form.willing_to_travel)}
                  onChange={(e) => setForm({ ...form, willing_to_travel: e.target.checked })}
                />
                Willing to travel for work
              </label>
            </div>
          )}

          {/* SECTION 11: Master Resume Builder */}
          {activeSec === 11 && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold">Master Resume Builder</h2>
                  <p className="text-xs text-slate-500">Generated strictly from your verified Career Profile.</p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" onClick={buildMasterResume}>
                    <Sparkles className="h-3.5 w-3.5" /> Generate / Refresh Master Resume
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => downloadBlob("/api/profile/master-resume/download?format=pdf", "Master_Resume.pdf")}>
                    <Download className="h-3.5 w-3.5" /> PDF
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => downloadBlob("/api/profile/master-resume/download?format=docx", "Master_Resume.docx")}>
                    <Download className="h-3.5 w-3.5" /> DOCX
                  </Button>
                </div>
              </div>

              <div className="rounded-lg border border-slate-800 p-3 text-xs">
                <div className="mb-2 font-semibold">Toggle Included Sections:</div>
                <div className="flex flex-wrap gap-3">
                  {["summary", "education", "skills", "projects", "coding_profiles", "certifications", "experience", "achievements"].map((sec) => {
                    const isHidden = hiddenSections.includes(sec);
                    return (
                      <label key={sec} className="flex items-center gap-1.5 capitalize">
                        <input
                          type="checkbox"
                          checked={!isHidden}
                          onChange={() =>
                            setHiddenSections((prev) =>
                              prev.includes(sec) ? prev.filter((x) => x !== sec) : [...prev, sec]
                            )
                          }
                        />
                        {sec.replace("_", " ")}
                      </label>
                    );
                  })}
                </div>
              </div>

              {masterPreview && (
                <div className="space-y-3 rounded-lg border border-indigo-500/30 bg-slate-950/70 p-4 text-xs">
                  <div className="text-base font-bold">{masterPreview.full_name}</div>
                  <div className="text-slate-400">{[masterPreview.email, masterPreview.phone, masterPreview.location].filter(Boolean).join(" | ")}</div>
                  {masterPreview.summary && <div><strong>Summary:</strong> {masterPreview.summary}</div>}
                  {masterPreview.skills?.length > 0 && <div><strong>Skills:</strong> {masterPreview.skills.join(", ")}</div>}
                  {masterPreview.coding_profiles?.length > 0 && (
                    <div><strong>Coding &amp; Security Profiles:</strong> {masterPreview.coding_profiles.join(" | ")}</div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Footer Navigation */}
          <div className="mt-6 flex justify-between border-t border-slate-200 pt-4 dark:border-slate-800">
            <Button
              variant="outline"
              size="sm"
              disabled={activeSec === 1}
              onClick={() => setActiveSec((s) => Math.max(1, s - 1))}
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back
            </Button>
            <div className="flex gap-2">
              {activeSec < 11 ? (
                <Button size="sm" onClick={() => handleSave(activeSec + 1)}>
                  Save &amp; Continue <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              ) : (
                <Button size="sm" onClick={() => handleSave()}>
                  <FileText className="h-3.5 w-3.5" /> Save Master Config
                </Button>
              )}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
