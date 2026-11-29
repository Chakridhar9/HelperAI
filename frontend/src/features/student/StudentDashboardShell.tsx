import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  BookOpen,
  CheckCircle2,
  Clock,
  EyeOff,
  GraduationCap,
  Inbox,
  MessageSquare,
  Plus,
  Sparkles,
} from "lucide-react";
import {
  DEMO_CLASSROOMS,
  DEMO_STUDENT_DOUBTS,
  type DemoDoubtItem,
} from "../../data/demoShellData";
import type { StudentNavTab } from "../../components/layout/AppShell";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Input } from "../../components/ui/FormFields";
import { Modal } from "../../components/ui/Modal";
import { CardSkeleton, EmptyState } from "../../components/ui/States";
import {
  VoiceCaptureShell,
  type LocalDraftPreview,
} from "../../components/voice/VoiceCaptureShell";
import {
  joinClassroom,
  listClassrooms,
  type ClassroomItem,
} from "../../lib/api";

const STATUS_TONE = {
  Draft: "neutral",
  Submitted: "brand",
  "Pending Teacher": "warning",
  Answered: "brand",
  "Follow-up": "warning",
  Resolved: "success",
} as const;

export function StudentDashboardShell({
  activeTab,
  onTabChange,
  onNotify,
}: {
  activeTab: StudentNavTab;
  onTabChange: (tab: StudentNavTab) => void;
  onNotify: (title: string, description: string, tone?: "info" | "success" | "warning" | "error") => void;
}) {
  const [selectedClassroomId, setSelectedClassroomId] = useState(
    DEMO_CLASSROOMS[0].id
  );
  const [selectedSubject, setSelectedSubject] = useState("All Subjects");
  const [doubtFilter, setDoubtFilter] = useState<
    "all" | "pending" | "resolved"
  >("all");
  const [previewMode, setPreviewMode] = useState<"demo" | "empty" | "loading">(
    "demo"
  );
  const [localDrafts, setLocalDrafts] = useState<DemoDoubtItem[]>([]);
  const [inspectingDoubt, setInspectingDoubt] = useState<DemoDoubtItem | null>(
    null
  );

  const [liveClassrooms, setLiveClassrooms] = useState<ClassroomItem[]>([]);
  const [joinCode, setJoinCode] = useState("");
  const [joining, setJoining] = useState(false);

  const loadClassrooms = async () => {
    try {
      const res = await listClassrooms();
      setLiveClassrooms(res.classrooms);
    } catch {
      // Keep UI functional even if classrooms fetch fails
    }
  };

  useEffect(() => {
    void loadClassrooms();
  }, []);

  const handleJoinClassroom = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = joinCode.trim().toUpperCase();
    if (!trimmed) return;
    setJoining(true);
    try {
      const res = await joinClassroom(trimmed);
      setJoinCode("");
      await loadClassrooms();
      onNotify("Joined classroom", res.message, "success");
    } catch (err) {
      onNotify(
        "Could not join classroom",
        err instanceof Error ? err.message : "Invalid classroom code.",
        "error"
      );
    } finally {
      setJoining(false);
    }
  };

  const activeClassroom =
    DEMO_CLASSROOMS.find((c) => c.id === selectedClassroomId) ||
    DEMO_CLASSROOMS[0];

  const allDoubts = useMemo(() => {
    if (previewMode === "empty") return localDrafts;
    return [...localDrafts, ...DEMO_STUDENT_DOUBTS];
  }, [localDrafts, previewMode]);

  const filteredDoubts = useMemo(() => {
    return allDoubts.filter((d) => {
      if (
        selectedSubject !== "All Subjects" &&
        d.subject !== selectedSubject
      ) {
        return false;
      }
      if (doubtFilter === "pending") {
        return d.status === "Pending Teacher" || d.status === "Answered" || d.status === "Draft";
      }
      if (doubtFilter === "resolved") {
        return d.status === "Resolved";
      }
      return true;
    });
  }, [allDoubts, doubtFilter, selectedSubject]);

  const pendingCount = allDoubts.filter(
    (d) => d.status === "Pending Teacher" || d.status === "Answered"
  ).length;
  const resolvedCount = allDoubts.filter((d) => d.status === "Resolved").length;

  const handleSaveLocalDraft = (draft: LocalDraftPreview) => {
    const item: DemoDoubtItem = {
      id: `local-${Date.now()}`,
      classroomId: activeClassroom.id,
      subject: draft.subject,
      topic: draft.topic || null,
      originalTranscript: draft.text,
      languageLabel: `${draft.languageLabel} • Teacher-Ready Draft`,
      translation: null,
      structuredQuestion: draft.structuredQuestion || draft.text,
      anonymous: draft.anonymous,
      studentDisplayName: draft.anonymous ? "Anonymous Student" : "You (Local Preview)",
      priority: "Normal",
      status: "Draft",
      createdAtLabel: "Just now (Teacher-Ready)",
    };
    setLocalDrafts((prev) => [item, ...prev]);
    onNotify(
      "Teacher-ready draft saved",
      "Added to your doubts. Ready for classroom submission in Stage 6.",
      "success"
    );
  };

  return (
    <div className="space-y-6">
      {/* Classroom Context Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight text-ink sm:text-2xl">
              Student Workspace
            </h1>
            <Badge tone="brand">Demo Preview Data</Badge>
          </div>
          <p className="mt-0.5 text-xs text-ink-muted sm:text-sm">
            Active class: <strong className="text-ink">{activeClassroom.name}</strong> ({activeClassroom.teacherName})
          </p>
        </div>

        {/* Preview State Inspector (Demo vs Empty vs Loading) */}
        <div className="inline-flex self-start rounded-xl border border-border bg-subtle p-1 text-xs">
          {(["demo", "empty", "loading"] as const).map((state) => (
            <button
              key={state}
              type="button"
              onClick={() => setPreviewMode(state)}
              className={`rounded-lg px-2.5 py-1 font-medium capitalize transition-colors ${
                previewMode === state
                  ? "bg-surface text-ink shadow-sm"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              {state === "demo" ? "Demo Data" : state}
            </button>
          ))}
        </div>
      </div>

      {activeTab === "ask" && (
        <div className="space-y-6">
          <VoiceCaptureShell
            subjects={activeClassroom.subjects}
            selectedSubject={selectedSubject}
            onSubjectChange={setSelectedSubject}
            onSaveLocalDraft={handleSaveLocalDraft}
            onNotify={onNotify}
          />

          {/* Calm, Non-Overwhelming Progress Overview */}
          <div className="grid gap-4 sm:grid-cols-3">
            <Card className="p-4 sm:p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-ink-muted">
                  Recent Questions
                </span>
                <MessageSquare className="h-4 w-4 text-brand" />
              </div>
              <p className="mt-2 text-2xl font-bold text-ink">{allDoubts.length}</p>
              <p className="mt-1 text-xs text-ink-soft">Demo preview count</p>
            </Card>
            <Card className="p-4 sm:p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-ink-muted">
                  Awaiting Reply / Follow-up
                </span>
                <Clock className="h-4 w-4 text-status-warning" />
              </div>
              <p className="mt-2 text-2xl font-bold text-ink">{pendingCount}</p>
              <p className="mt-1 text-xs text-ink-soft">Teacher loop active in Stage 7</p>
            </Card>
            <Card className="p-4 sm:p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-ink-muted">
                  Doubts Resolved
                </span>
                <CheckCircle2 className="h-4 w-4 text-status-success" />
              </div>
              <p className="mt-2 text-2xl font-bold text-ink">{resolvedCount}</p>
              <p className="mt-1 text-xs text-ink-soft">Confirmed understood</p>
            </Card>
          </div>
        </div>
      )}

      {activeTab === "doubts" && (
        <div className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap gap-2">
              {(
                [
                  { id: "all", label: "Recent Doubts" },
                  { id: "pending", label: "Pending Responses" },
                  { id: "resolved", label: "Resolved" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setDoubtFilter(tab.id)}
                  className={`rounded-xl px-3.5 py-2 text-xs font-medium transition-colors border ${
                    doubtFilter === tab.id
                      ? "border-brand bg-brand-soft text-brand"
                      : "border-border bg-surface text-ink-muted hover:bg-subtle hover:text-ink"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap gap-1.5">
              {["All Subjects", ...activeClassroom.subjects].map((subj) => (
                <button
                  key={subj}
                  type="button"
                  onClick={() => setSelectedSubject(subj)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    selectedSubject === subj
                      ? "bg-ink text-canvas"
                      : "bg-subtle text-ink-muted hover:text-ink"
                  }`}
                >
                  {subj}
                </button>
              ))}
            </div>
          </div>

          {previewMode === "loading" ? (
            <div className="space-y-3">
              <CardSkeleton />
              <CardSkeleton />
            </div>
          ) : filteredDoubts.length === 0 ? (
            <EmptyState
              icon={<Inbox className="h-6 w-6" />}
              title="No doubts in this view yet"
              description="Speak or type a question in the Ask Doubt tab, or switch back to Demo Data to preview how pending and resolved threads appear."
              action={
                <Button variant="primary" onClick={() => onTabChange("ask")}>
                  <Sparkles className="h-4 w-4" />
                  Ask a Doubt
                </Button>
              }
            />
          ) : (
            <div className="space-y-3">
              {filteredDoubts.map((doubt) => (
                <Card
                  key={doubt.id}
                  className="p-4 transition-shadow hover:shadow-md sm:p-5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={STATUS_TONE[doubt.status]}>
                        {doubt.status}
                      </Badge>
                      <Badge tone="neutral">{doubt.subject}</Badge>
                      {doubt.anonymous && (
                        <Badge tone="neutral">
                          <EyeOff className="h-3 w-3" />
                          Anonymous
                        </Badge>
                      )}
                    </div>
                    <span className="text-xs text-ink-soft">
                      {doubt.createdAtLabel}
                    </span>
                  </div>

                  <p className="mt-3 text-sm font-semibold text-ink sm:text-base">
                    {doubt.structuredQuestion}
                  </p>

                  {doubt.translation && (
                    <p className="mt-1.5 text-xs text-ink-muted">
                      Original ({doubt.languageLabel}): “{doubt.originalTranscript}”
                    </p>
                  )}

                  {doubt.teacherResponsePreview && (
                    <div className="mt-3 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-xs leading-relaxed text-ink">
                      <span className="font-semibold text-status-success">
                        Teacher Reply Preview:{" "}
                      </span>
                      {doubt.teacherResponsePreview}
                    </div>
                  )}

                  <div className="mt-4 flex justify-end">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setInspectingDoubt(doubt)}
                    >
                      Inspect Details
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "classrooms" && (
        <div className="space-y-5">
          {/* Join a real classroom */}
          <Card>
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h2 className="text-base font-semibold text-ink">
                  Join a Classroom
                </h2>
                <p className="mt-0.5 text-xs text-ink-muted">
                  Enter the 6-character code shared by your teacher to enroll.
                </p>
              </div>
              <form
                onSubmit={handleJoinClassroom}
                className="flex w-full items-end gap-2 sm:w-auto"
              >
                <div className="flex-1 sm:w-44">
                  <Input
                    label="Classroom code"
                    value={joinCode}
                    onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                    placeholder="e.g., A1B2C3"
                    maxLength={10}
                    required
                  />
                </div>
                <Button
                  type="submit"
                  variant="primary"
                  loading={joining}
                >
                  <Plus className="h-4 w-4" />
                  Join
                </Button>
              </form>
            </div>
          </Card>

          {liveClassrooms.length > 0 && (
            <div className="space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                Your Enrolled Classrooms ({liveClassrooms.length})
              </h3>
              <div className="grid gap-4 md:grid-cols-2">
                {liveClassrooms.map((cls) => (
                  <Card key={cls.id} className="border-brand/40">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
                          <BookOpen className="h-5 w-5" />
                        </div>
                        <div>
                          <h2 className="text-base font-semibold text-ink">
                            {cls.name}
                          </h2>
                          <p className="mt-0.5 text-xs text-ink-muted">
                            {cls.teacher_name} • Code:{" "}
                            <code className="font-mono font-semibold text-ink">
                              {cls.code}
                            </code>
                          </p>
                        </div>
                      </div>
                      <Badge tone="success">Enrolled</Badge>
                    </div>
                    {cls.description && (
                      <p className="mt-3 text-xs text-ink-muted">
                        {cls.description}
                      </p>
                    )}
                    <div className="mt-4 flex flex-wrap gap-1.5">
                      {cls.subjects.length > 0 ? (
                        cls.subjects.map((subj) => (
                          <Badge key={subj.id} tone="brand">
                            {subj.name}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-xs text-ink-soft">
                          No subjects added yet.
                        </span>
                      )}
                    </div>
                  </Card>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
              Demo Preview Classrooms
            </h3>
            <div className="grid gap-4 md:grid-cols-2">
              {DEMO_CLASSROOMS.map((cls) => {
                const isSelected = cls.id === activeClassroom.id;
                return (
                  <Card
                    key={cls.id}
                    className={isSelected ? "border-brand ring-1 ring-brand/20" : ""}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
                          <BookOpen className="h-5 w-5" />
                        </div>
                        <div>
                          <h2 className="text-base font-semibold text-ink">
                            {cls.name}
                          </h2>
                          <p className="mt-0.5 text-xs text-ink-muted">
                            {cls.teacherName} • Join Code:{" "}
                            <code className="font-mono font-semibold text-ink">
                              {cls.code}
                            </code>
                          </p>
                        </div>
                      </div>
                      <Badge tone="neutral">Demo Class</Badge>
                    </div>

                    <div className="mt-4 flex flex-wrap gap-1.5">
                      {cls.subjects.map((subj) => (
                        <button
                          key={subj}
                          type="button"
                          onClick={() => {
                            setSelectedClassroomId(cls.id);
                            setSelectedSubject(subj);
                            onTabChange("ask");
                            onNotify(
                              `Selected ${subj}`,
                              `Switched to Ask Doubt for ${cls.name}.`,
                              "info"
                            );
                          }}
                          className="rounded-lg border border-border bg-subtle px-2.5 py-1 text-xs font-medium text-ink-muted hover:border-brand hover:text-brand"
                        >
                          {subj}
                        </button>
                      ))}
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t border-border pt-3.5">
                  <span className="inline-flex items-center gap-1.5 text-xs text-ink-soft">
                    <GraduationCap className="h-3.5 w-3.5" />
                    Demo preview classroom
                  </span>
                  <Button
                    variant={isSelected ? "secondary" : "primary"}
                    size="sm"
                    onClick={() => {
                      setSelectedClassroomId(cls.id);
                      setSelectedSubject("All Subjects");
                    }}
                  >
                    {isSelected ? "Active Class" : "Switch Class"}
                  </Button>
                </div>
              </Card>
            );
          })}
            </div>
          </div>
        </div>
      )}

      <Modal
        open={inspectingDoubt !== null}
        onClose={() => setInspectingDoubt(null)}
        title="Doubt Thread Preview"
        subtitle={inspectingDoubt ? `${inspectingDoubt.subject} • ${inspectingDoubt.languageLabel}` : ""}
        footer={
          <Button variant="primary" onClick={() => setInspectingDoubt(null)}>
            Close
          </Button>
        }
      >
        {inspectingDoubt && (
          <div className="space-y-3 text-sm">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                Original Transcript
              </p>
              <p className="mt-1 rounded-xl bg-subtle p-3 text-ink">
                {inspectingDoubt.originalTranscript}
              </p>
            </div>
            {inspectingDoubt.translation && (
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                  English Translation
                </p>
                <p className="mt-1 rounded-xl bg-subtle p-3 text-ink">
                  {inspectingDoubt.translation}
                </p>
              </div>
            )}
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                Teacher-Ready Question
              </p>
              <p className="mt-1 rounded-xl border border-brand/20 bg-brand-soft/50 p-3 text-ink">
                {inspectingDoubt.structuredQuestion}
              </p>
            </div>
            <p className="text-xs text-ink-muted">
              Voice &amp; text follow-ups and confirmation of resolution unlock in Stage 8.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
