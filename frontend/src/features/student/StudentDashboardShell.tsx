import { useEffect, useMemo, useState, useCallback, type FormEvent } from "react";
import {
  BookOpen,
  Check,
  CheckCheck,
  CheckCircle2,
  Clock,
  EyeOff,
  GraduationCap,
  Inbox,
  MessageSquare,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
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
import { Input, Textarea } from "../../components/ui/FormFields";
import { Modal } from "../../components/ui/Modal";
import { CardSkeleton, EmptyState } from "../../components/ui/States";
import {
  VoiceCaptureShell,
  type LocalDraftPreview,
} from "../../components/voice/VoiceCaptureShell";
import {
  getDoubt,
  joinClassroom,
  listClassrooms,
  listDoubts,
  postDoubtReply,
  updateDoubtStatus,
  type ClassroomItem,
  type DoubtItem,
} from "../../lib/api";
import { useClassroomRealtime, WebSocketEvent } from "../../lib/useClassroomRealtime";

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
  onRealtimeStatusChange,
  onNewNotification,
  inspectDoubtId,
}: {
  activeTab: StudentNavTab;
  onTabChange: (tab: StudentNavTab) => void;
  onNotify: (title: string, description: string, tone?: "info" | "success" | "warning" | "error") => void;
  onRealtimeStatusChange?: (connected: boolean) => void;
  onNewNotification?: () => void;
  inspectDoubtId?: string | null;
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
  const [inspectingDetail, setInspectingDetail] = useState<DoubtItem | null>(null);
  const [inspectingLoading, setInspectingLoading] = useState(false);
  const [inspectingError, setInspectingError] = useState<string | null>(null);
  const [followUpText, setFollowUpText] = useState("");
  const [sendingFollowUp, setSendingFollowUp] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [showFollowUpInput, setShowFollowUpInput] = useState(false);

  const [liveClassrooms, setLiveClassrooms] = useState<ClassroomItem[]>([]);
  const [liveDoubts, setLiveDoubts] = useState<DemoDoubtItem[]>([]);
  const [liveDoubtsLoading, setLiveDoubtsLoading] = useState(false);
  const [liveDoubtsError, setLiveDoubtsError] = useState<string | null>(null);
  const [isLiveMode, setIsLiveMode] = useState(false);
  const [joinCode, setJoinCode] = useState("");
  const [joining, setJoining] = useState(false);

  const formatRelativeTime = (isoString: string): string => {
    try {
      const date = new Date(isoString);
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMins = Math.floor(diffMs / 60000);
      if (diffMins < 1) return "Just now";
      if (diffMins < 60) return `${diffMins}m ago`;
      const diffHours = Math.floor(diffMins / 60);
      if (diffHours < 24) return `${diffHours}h ago`;
      const diffDays = Math.floor(diffHours / 24);
      return `${diffDays}d ago`;
    } catch {
      return "Recent";
    }
  };

  const mapBackendDoubtToDemoDoubt = (d: DoubtItem): DemoDoubtItem => {
    let mappedStatus: DemoDoubtItem["status"] = "Submitted";
    if (d.status === "ANSWERED") mappedStatus = "Answered";
    else if (d.status === "RESOLVED") mappedStatus = "Resolved";
    else if (d.status === "OPEN") mappedStatus = "Follow-up";
    else if (d.status === "SUBMITTED") mappedStatus = "Submitted";

    let mappedPriority: DemoDoubtItem["priority"] = "Normal";
    if (d.priority === "URGENT" || d.priority === "HIGH") mappedPriority = "Urgent";

    const lastReply = d.replies && d.replies.length > 0 ? d.replies[d.replies.length - 1].message : undefined;

    return {
      id: d.id,
      classroomId: d.classroom_id,
      subject: d.subject || "General",
      topic: d.topic,
      originalTranscript: d.original_transcript,
      languageLabel: d.original_language.toUpperCase(),
      translation: null,
      structuredQuestion: d.structured_question || d.structured_title,
      anonymous: d.is_anonymous,
      studentDisplayName: d.is_anonymous ? "You (Anonymous)" : d.student_name,
      priority: mappedPriority,
      status: mappedStatus,
      createdAtLabel: formatRelativeTime(d.created_at),
      teacherResponsePreview: lastReply,
      replies: d.replies,
    };
  };

  const loadDoubts = useCallback(async (options?: { silent?: boolean }) => {
    const silent = options?.silent ?? false;
    if (!silent) {
      setLiveDoubtsLoading(true);
    }
    setLiveDoubtsError(null);
    try {
      const res = await listDoubts();
      if (res && Array.isArray(res.doubts) && res.doubts.length > 0) {
        const mapped = res.doubts.map(mapBackendDoubtToDemoDoubt);
        setLiveDoubts(mapped);
        setIsLiveMode(true);
      } else {
        setLiveDoubts([]);
        setIsLiveMode(false);
      }
    } catch (err) {
      if (!silent) {
        const msg = err instanceof Error ? err.message : "Failed to load your doubts";
        setLiveDoubtsError(msg);
      }
    } finally {
      if (!silent) {
        setLiveDoubtsLoading(false);
      }
    }
  }, []);

  const handleOpenDoubtDetails = async (doubt: DemoDoubtItem) => {
    setInspectingDoubt(doubt);
    setInspectingDetail(null);
    setInspectingError(null);
    setFollowUpText("");
    setShowFollowUpInput(false);

    // If it's a live database doubt, fetch full thread
    if (isLiveMode && liveDoubts.some((d) => d.id === doubt.id)) {
      setInspectingLoading(true);
      try {
        const res = await getDoubt(doubt.id);
        if (res && res.doubt) {
          setInspectingDetail(res.doubt);
        }
      } catch (err) {
        setInspectingError(err instanceof Error ? err.message : "Failed to load doubt thread");
      } finally {
        setInspectingLoading(false);
      }
    }
  };

  const handleSendFollowUp = async () => {
    if (!inspectingDoubt || !followUpText.trim()) return;
    setSendingFollowUp(true);
    try {
      await postDoubtReply(inspectingDoubt.id, followUpText.trim());
      setFollowUpText("");
      setShowFollowUpInput(false);
      onNotify("Follow-up sent", "Your question was sent to your teacher.", "success");
      const updated = await getDoubt(inspectingDoubt.id);
      if (updated?.doubt) {
        setInspectingDetail(updated.doubt);
        setInspectingDoubt(mapBackendDoubtToDemoDoubt(updated.doubt));
      }
      void loadDoubts();
    } catch (err) {
      onNotify(
        "Failed to send follow-up",
        err instanceof Error ? err.message : "Error sending follow-up message.",
        "error"
      );
    } finally {
      setSendingFollowUp(false);
    }
  };

  const handleMarkResolved = async () => {
    if (!inspectingDoubt) return;
    setUpdatingStatus(true);
    try {
      const res = await updateDoubtStatus(inspectingDoubt.id, "RESOLVED");
      onNotify("Doubt marked as resolved", "Glad to hear your question was clarified!", "success");
      if (res?.doubt) {
        setInspectingDetail(res.doubt);
        setInspectingDoubt(mapBackendDoubtToDemoDoubt(res.doubt));
      }
      void loadDoubts();
    } catch (err) {
      onNotify(
        "Failed to resolve doubt",
        err instanceof Error ? err.message : "Error updating doubt status.",
        "error"
      );
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleReopen = async () => {
    if (!inspectingDoubt) return;
    setUpdatingStatus(true);
    try {
      const res = await updateDoubtStatus(inspectingDoubt.id, "OPEN");
      setShowFollowUpInput(true);
      onNotify("Doubt reopened", "Thread reopened. You can post further questions.", "info");
      if (res?.doubt) {
        setInspectingDetail(res.doubt);
        setInspectingDoubt(mapBackendDoubtToDemoDoubt(res.doubt));
      }
      void loadDoubts();
    } catch (err) {
      onNotify(
        "Failed to reopen doubt",
        err instanceof Error ? err.message : "Error reopening doubt.",
        "error"
      );
    } finally {
      setUpdatingStatus(false);
    }
  };

  const loadClassrooms = async () => {
    try {
      const res = await listClassrooms();
      setLiveClassrooms(res.classrooms);
      if (res.classrooms.length > 0) {
        setSelectedClassroomId((prev) => {
          if (res.classrooms.some((c) => c.id === prev)) return prev;
          return res.classrooms[0].id;
        });
      }
    } catch {
      // Keep UI functional even if classrooms fetch fails
    }
  };

  const realtimeClassroomId = useMemo(() => {
    if (liveClassrooms.length === 0) return null;
    if (liveClassrooms.some((c) => c.id === selectedClassroomId)) {
      return selectedClassroomId;
    }
    return liveClassrooms[0].id;
  }, [liveClassrooms, selectedClassroomId]);

  const handlePollDoubts = useCallback(() => {
    void loadDoubts({ silent: true });
  }, [loadDoubts]);

  // Real-time WebSocket connection & event handling
  const handleRealtimeEvent = useCallback(
    (event: WebSocketEvent) => {
      if (event.type === "new_reply") {
        void loadDoubts({ silent: true });
        if (onNewNotification) onNewNotification();
        if (inspectingDoubt && inspectingDoubt.id === event.doubt_id) {
          void getDoubt(event.doubt_id).then((res) => {
            if (res?.doubt) setInspectingDetail(res.doubt);
          });
        }
        if (event.author_role === "teacher") {
          onNotify(
            "Teacher Replied!",
            "Your teacher posted an answer to your doubt.",
            "success"
          );
        }
      } else if (event.type === "doubt_status_changed") {
        void loadDoubts({ silent: true });
        if (onNewNotification) onNewNotification();
        if (inspectingDoubt && inspectingDoubt.id === event.doubt_id) {
          void getDoubt(event.doubt_id).then((res) => {
            if (res?.doubt) setInspectingDetail(res.doubt);
          });
        }
      }
    },
    [inspectingDoubt, loadDoubts, onNotify, onNewNotification]
  );

  const { isConnected: wsConnected } = useClassroomRealtime({
    classroomId: realtimeClassroomId,
    onEvent: handleRealtimeEvent,
    onPoll: handlePollDoubts,
    pollingFallbackMs: 5000,
  });

  useEffect(() => {
    if (onRealtimeStatusChange) {
      onRealtimeStatusChange(wsConnected);
    }
  }, [wsConnected, onRealtimeStatusChange]);

  // If directed to inspect a specific doubt ID (e.g. from notification click)
  useEffect(() => {
    if (inspectDoubtId) {
      void getDoubt(inspectDoubtId).then((res) => {
        if (res?.doubt) {
          const mapped = mapBackendDoubtToDemoDoubt(res.doubt);
          setInspectingDoubt(mapped);
          setInspectingDetail(res.doubt);
          onTabChange("doubts");
        }
      });
    }
  }, [inspectDoubtId, onTabChange]);

  useEffect(() => {
    void loadClassrooms();
    void loadDoubts();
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
    if (isLiveMode && liveDoubts.length > 0) return [...localDrafts, ...liveDoubts];
    return [...localDrafts, ...DEMO_STUDENT_DOUBTS];
  }, [localDrafts, previewMode, isLiveMode, liveDoubts]);

  const filteredDoubts = useMemo(() => {
    return allDoubts.filter((d) => {
      if (
        selectedSubject !== "All Subjects" &&
        d.subject !== selectedSubject
      ) {
        return false;
      }
      if (doubtFilter === "pending") {
        return (
          d.status === "Pending Teacher" ||
          d.status === "Answered" ||
          d.status === "Draft" ||
          d.status === "Submitted" ||
          d.status === "Follow-up"
        );
      }
      if (doubtFilter === "resolved") {
        return d.status === "Resolved";
      }
      return true;
    });
  }, [allDoubts, doubtFilter, selectedSubject]);

  const pendingCount = allDoubts.filter(
    (d) =>
      d.status === "Pending Teacher" ||
      d.status === "Answered" ||
      d.status === "Follow-up" ||
      d.status === "Submitted"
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
            {isLiveMode ? (
              <Badge tone="success">Live Database Doubts ({liveDoubts.length})</Badge>
            ) : (
              <Badge tone="brand">Demo Preview Data</Badge>
            )}
          </div>
          <p className="mt-0.5 text-xs text-ink-muted sm:text-sm">
            Active class: <strong className="text-ink">{activeClassroom.name}</strong> ({activeClassroom.teacherName})
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadDoubts()}
            loading={liveDoubtsLoading}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Refresh Doubts
          </Button>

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
                {state === "demo" ? (isLiveMode ? "Live / Demo" : "Demo Data") : state}
              </button>
            ))}
          </div>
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

          {liveDoubtsError && (
            <div className="rounded-xl border border-status-danger/30 bg-status-danger/10 p-3.5 text-xs text-status-danger flex items-center justify-between">
              <span>Failed to fetch doubts: {liveDoubtsError}</span>
              <Button size="sm" variant="outline" onClick={() => void loadDoubts()}>
                Retry
              </Button>
            </div>
          )}

          {previewMode === "loading" || liveDoubtsLoading ? (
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
                        Teacher Response:{" "}
                      </span>
                      <p className="mt-1 whitespace-pre-wrap">{doubt.teacherResponsePreview}</p>
                    </div>
                  )}

                  {doubt.status === "Answered" && (
                    <div className="mt-2 text-xs text-emerald-600 dark:text-emerald-400 font-medium flex items-center gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Teacher answered — check answer to confirm understanding or ask follow-up
                    </div>
                  )}

                  <div className="mt-4 flex justify-end">
                    <Button
                      variant={doubt.status === "Answered" ? "primary" : "outline"}
                      size="sm"
                      onClick={() => void handleOpenDoubtDetails(doubt)}
                    >
                      {doubt.status === "Answered" ? "Review & Reply" : "Inspect Details"}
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
        onClose={() => {
          setInspectingDoubt(null);
          setInspectingDetail(null);
        }}
        title="Doubt Thread Details"
        subtitle={
          inspectingDoubt
            ? `${inspectingDoubt.subject} • Status: ${inspectingDoubt.status}`
            : ""
        }
        footer={
          <Button
            variant="primary"
            onClick={() => {
              setInspectingDoubt(null);
              setInspectingDetail(null);
            }}
          >
            Close
          </Button>
        }
      >
        {inspectingDoubt && (
          <div className="space-y-4 text-sm">
            {/* Original transcript */}
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                Original Transcript ({inspectingDoubt.languageLabel})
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

            {/* Teacher-Ready Question */}
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                Teacher-Ready Question
              </p>
              <p className="mt-1 rounded-xl border border-brand/20 bg-brand-soft/50 p-3 text-ink font-medium">
                {inspectingDoubt.structuredQuestion}
              </p>
            </div>

            {/* Teacher Replies Thread Section */}
            <div className="border-t border-border pt-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-ink mb-2">
                Teacher Responses &amp; Updates
              </p>

              {inspectingLoading ? (
                <div className="py-4 text-center text-xs text-ink-muted">
                  Loading discussion thread...
                </div>
              ) : inspectingError ? (
                <div className="rounded-xl border border-status-danger/30 bg-status-danger/10 p-3 text-xs text-status-danger">
                  {inspectingError}
                </div>
              ) : inspectingDetail && inspectingDetail.replies && inspectingDetail.replies.length > 0 ? (
                <div className="space-y-3">
                  {inspectingDetail.replies.map((rep) => (
                    <div
                      key={rep.id}
                      className={`rounded-xl p-3.5 border ${
                        rep.author_role === "teacher"
                          ? "border-emerald-500/30 bg-emerald-500/10"
                          : "border-brand/30 bg-brand-soft/20"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1.5">
                        <span className="font-semibold text-xs text-ink flex items-center gap-1.5">
                          {rep.author_role === "teacher" ? "👨‍🏫 Teacher" : "🎓 " + rep.author_name}
                        </span>
                        <span className="text-[11px] text-ink-muted">
                          {formatRelativeTime(rep.created_at)}
                        </span>
                      </div>
                      <p className="text-sm text-ink whitespace-pre-wrap leading-relaxed">
                        {rep.message}
                      </p>
                    </div>
                  ))}
                </div>
              ) : inspectingDoubt.teacherResponsePreview ? (
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5">
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <span className="font-semibold text-xs text-ink">
                      👨‍🏫 Teacher
                    </span>
                  </div>
                  <p className="text-sm text-ink whitespace-pre-wrap leading-relaxed">
                    {inspectingDoubt.teacherResponsePreview}
                  </p>
                </div>
              ) : (
                <div className="rounded-xl bg-subtle p-4 text-center text-xs text-ink-muted">
                  Awaiting teacher response. Once your teacher reviews and answers this doubt, their reply will appear here.
                </div>
              )}
            </div>

            {/* Resolution Feedback & Closed-Loop Controls */}
            {isLiveMode && inspectingDoubt && (
              <div className="border-t border-border pt-4 space-y-3">
                {inspectingDoubt.status === "Answered" && (
                  <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                    <p className="font-semibold text-xs text-ink flex items-center gap-1.5">
                      <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                      Teacher has answered your question!
                    </p>
                    <p className="text-xs text-ink-muted mt-1">
                      Did this explanation resolve your doubt, or do you still need clarification?
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={handleMarkResolved}
                        loading={updatingStatus}
                        leftIcon={<Check className="h-3.5 w-3.5" />}
                      >
                        I Understood (Mark Resolved)
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setShowFollowUpInput((prev) => !prev)}
                        leftIcon={<MessageSquare className="h-3.5 w-3.5" />}
                      >
                        I Still Have a Doubt
                      </Button>
                    </div>
                  </div>
                )}

                {inspectingDoubt.status === "Resolved" && (
                  <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3.5 flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <CheckCheck className="h-4 w-4 text-emerald-500" />
                      <span className="text-xs font-medium text-ink">
                        This doubt is marked as <strong>Resolved</strong>.
                      </span>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={handleReopen}
                      loading={updatingStatus}
                      leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                    >
                      Reopen Thread
                    </Button>
                  </div>
                )}

                {/* Follow-up input form */}
                {(inspectingDoubt.status !== "Resolved" || showFollowUpInput) && (
                  <div className="rounded-xl border border-border bg-subtle/50 p-3.5 space-y-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft flex items-center gap-1.5">
                      <MessageSquare className="h-3.5 w-3.5 text-brand" />
                      Ask a Follow-up Question
                    </p>
                    <Textarea
                      id="student-followup-input"
                      placeholder="Type your follow-up or what you'd like the teacher to clarify further..."
                      value={followUpText}
                      onChange={(e) => setFollowUpText(e.target.value)}
                      rows={3}
                    />
                    <div className="flex justify-end gap-2">
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={handleSendFollowUp}
                        loading={sendingFollowUp}
                        disabled={sendingFollowUp || !followUpText.trim()}
                        leftIcon={<Send className="h-3.5 w-3.5" />}
                      >
                        Send Follow-up
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
