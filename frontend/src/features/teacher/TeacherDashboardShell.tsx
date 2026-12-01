import { useEffect, useMemo, useState, useCallback, type FormEvent } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  Copy,
  EyeOff,
  Filter,
  Inbox,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  User,
  Users,
} from "lucide-react";
import {
  DEMO_CLASSROOMS,
  DEMO_STUDENT_DOUBTS,
  type DemoDoubtItem,
} from "../../data/demoShellData";
import type { TeacherNavTab } from "../../components/layout/AppShell";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Input, Select, Textarea } from "../../components/ui/FormFields";
import { CardSkeleton, EmptyState } from "../../components/ui/States";
import {
  addClassroomSubject,
  createClassroom,
  listClassrooms,
  listDoubts,
  postDoubtReply,
  type ClassroomItem,
  type DoubtItem,
} from "../../lib/api";
import { useClassroomRealtime, WebSocketEvent } from "../../lib/useClassroomRealtime";

const PRIORITY_TONE = {
  Urgent: "danger",
  Normal: "neutral",
} as const;

const STATUS_TONE = {
  Draft: "neutral",
  Submitted: "brand",
  "Pending Teacher": "warning",
  Answered: "brand",
  "Follow-up": "warning",
  Resolved: "success",
} as const;

export function TeacherDashboardShell({
  activeTab,
  onNotify,
  onRealtimeStatusChange,
  onNewNotification,
  inspectDoubtId,
}: {
  activeTab: TeacherNavTab;
  onNotify: (title: string, description: string, tone?: "info" | "success" | "warning" | "error") => void;
  onRealtimeStatusChange?: (connected: boolean) => void;
  onNewNotification?: () => void;
  inspectDoubtId?: string | null;
}) {
  const [doubts, setDoubts] = useState<DemoDoubtItem[]>(DEMO_STUDENT_DOUBTS);
  const [liveDoubts, setLiveDoubts] = useState<DemoDoubtItem[]>([]);
  const [doubtsLoading, setDoubtsLoading] = useState(false);
  const [doubtsError, setDoubtsError] = useState<string | null>(null);
  const [isLiveMode, setIsLiveMode] = useState(false);
  const [statusFilter, setStatusFilter] = useState<
    "all" | "Pending Teacher" | "Answered" | "Resolved"
  >("all");
  const [subjectFilter, setSubjectFilter] = useState("All Subjects");
  const [priorityFilter, setPriorityFilter] = useState<"all" | "Urgent" | "Normal">(
    "all"
  );
  const [searchQuery, setSearchQuery] = useState("");
  const [previewState, setPreviewState] = useState<"demo" | "empty" | "loading">(
    "demo"
  );
  const [selectedDoubtId, setSelectedDoubtId] = useState<string>(
    DEMO_STUDENT_DOUBTS[0].id
  );
  const [replyDraft, setReplyDraft] = useState("");
  const [submittingReply, setSubmittingReply] = useState(false);

  const [liveClassrooms, setLiveClassrooms] = useState<ClassroomItem[]>([]);
  const [newClassName, setNewClassName] = useState("");
  const [newClassDesc, setNewClassDesc] = useState("");
  const [creatingClass, setCreatingClass] = useState(false);
  const [subjectInputs, setSubjectInputs] = useState<Record<string, string>>({});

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
    let mappedStatus: DemoDoubtItem["status"] = "Pending Teacher";
    if (d.status === "ANSWERED") mappedStatus = "Answered";
    else if (d.status === "RESOLVED") mappedStatus = "Resolved";
    else if (d.status === "OPEN") mappedStatus = "Follow-up";
    else if (d.status === "SUBMITTED") mappedStatus = "Pending Teacher";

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
      studentDisplayName: d.is_anonymous ? "Anonymous Student" : d.student_name,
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
      setDoubtsLoading(true);
    }
    setDoubtsError(null);
    try {
      const res = await listDoubts();
      if (res && Array.isArray(res.doubts) && res.doubts.length > 0) {
        const mapped = res.doubts.map(mapBackendDoubtToDemoDoubt);
        setLiveDoubts(mapped);
        setIsLiveMode(true);
        setSelectedDoubtId((prev) => {
          if (mapped.some((item) => item.id === prev)) return prev;
          return mapped[0].id;
        });
      } else {
        setLiveDoubts([]);
        setIsLiveMode(false);
      }
    } catch (err) {
      if (!silent) {
        const msg = err instanceof Error ? err.message : "Failed to load live doubts";
        setDoubtsError(msg);
      }
      // Keep existing doubts intact
    } finally {
      if (!silent) {
        setDoubtsLoading(false);
      }
    }
  }, []);

  const loadClassrooms = async () => {
    try {
      const res = await listClassrooms();
      setLiveClassrooms(res.classrooms);
    } catch {
      // Keep UI functional
    }
  };

  const activeClassroomId = useMemo(() => {
    if (liveClassrooms.length > 0) return liveClassrooms[0].id;
    return null;
  }, [liveClassrooms]);

  const handlePollDoubts = useCallback(() => {
    void loadDoubts({ silent: true });
  }, [loadDoubts]);

  // Real-time WebSocket connection & event handling
  const handleRealtimeEvent = useCallback(
    (event: WebSocketEvent) => {
      if (event.type === "new_doubt") {
        void loadDoubts({ silent: true });
        if (onNewNotification) onNewNotification();
        onNotify(
          "New Student Doubt!",
          `A student submitted: "${event.title || 'New doubt'}"`,
          "info"
        );
      } else if (event.type === "new_reply" || event.type === "doubt_status_changed") {
        void loadDoubts({ silent: true });
        if (onNewNotification) onNewNotification();
      }
    },
    [loadDoubts, onNotify, onNewNotification]
  );

  const { isConnected: wsConnected } = useClassroomRealtime({
    classroomId: activeClassroomId,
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
      setSelectedDoubtId(inspectDoubtId);
    }
  }, [inspectDoubtId]);

  useEffect(() => {
    void loadClassrooms();
    void loadDoubts();
  }, []);

  const handleCreateClassroom = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = newClassName.trim();
    if (!trimmed) return;
    setCreatingClass(true);
    try {
      const created = await createClassroom({
        name: trimmed,
        description: newClassDesc.trim(),
      });
      setNewClassName("");
      setNewClassDesc("");
      await loadClassrooms();
      onNotify(
        "Classroom created",
        `${created.name} is ready. Join code: ${created.code}`,
        "success"
      );
    } catch (err) {
      onNotify(
        "Could not create classroom",
        err instanceof Error ? err.message : "Failed to create classroom.",
        "error"
      );
    } finally {
      setCreatingClass(false);
    }
  };

  const handleAddSubject = async (classroomId: string) => {
    const raw = (subjectInputs[classroomId] || "").trim();
    if (!raw) return;
    try {
      await addClassroomSubject(classroomId, raw);
      setSubjectInputs((prev) => ({ ...prev, [classroomId]: "" }));
      await loadClassrooms();
      onNotify("Subject added", `Added "${raw}".`, "success");
    } catch (err) {
      onNotify(
        "Could not add subject",
        err instanceof Error ? err.message : "Failed to add subject.",
        "error"
      );
    }
  };

  const allSubjects = useMemo(
    () => Array.from(new Set(DEMO_CLASSROOMS.flatMap((c) => c.subjects))),
    []
  );

  const effectiveDoubts = useMemo(() => {
    if (previewState === "empty") return [];
    if (isLiveMode && liveDoubts.length > 0) return liveDoubts;
    return doubts;
  }, [previewState, isLiveMode, liveDoubts, doubts]);

  const visibleDoubts = useMemo(() => {
    if (previewState === "empty") return [];
    return effectiveDoubts.filter((d) => {
      if (statusFilter !== "all") {
        if (statusFilter === "Pending Teacher") {
          if (d.status !== "Pending Teacher" && d.status !== "Follow-up") return false;
        } else if (d.status !== statusFilter) {
          return false;
        }
      }
      if (subjectFilter !== "All Subjects" && d.subject !== subjectFilter) {
        return false;
      }
      if (priorityFilter !== "all" && d.priority !== priorityFilter) {
        return false;
      }
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hay = `${d.structuredQuestion} ${d.originalTranscript} ${d.subject}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [effectiveDoubts, previewState, priorityFilter, searchQuery, statusFilter, subjectFilter]);

  const activeDoubt =
    visibleDoubts.find((d) => d.id === selectedDoubtId) || visibleDoubts[0] || null;

  const pendingCount = effectiveDoubts.filter(
    (d) => d.status === "Pending Teacher" || d.status === "Follow-up"
  ).length;
  const answeredCount = effectiveDoubts.filter((d) => d.status === "Answered").length;
  const resolvedCount = effectiveDoubts.filter((d) => d.status === "Resolved").length;

  const handleInsertAiDraft = () => {
    if (!activeDoubt) return;
    if (!activeDoubt.aiDraftSuggestion) {
      onNotify(
        "No AI suggestion on this sample",
        "Real AI response suggestions unlock in Stage 7 once Stage 5 LLM evaluation passes.",
        "info"
      );
      return;
    }
    setReplyDraft(activeDoubt.aiDraftSuggestion);
    onNotify(
      "AI draft inserted for your review",
      "Edit as needed. HelperAI never sends AI responses automatically.",
      "info"
    );
  };

  const handlePreviewApproveReply = async () => {
    if (!activeDoubt) return;
    const text = replyDraft.trim();
    if (!text) {
      onNotify("Empty response", "Write or edit a teacher reply before approving.", "warning");
      return;
    }

    if (isLiveMode && liveDoubts.some((d) => d.id === activeDoubt.id)) {
      setSubmittingReply(true);
      try {
        const res = await postDoubtReply(activeDoubt.id, text);
        setReplyDraft("");
        await loadDoubts();
        onNotify(
          "Teacher Response Sent",
          `Response saved to database. Doubt status updated to ${res.updated_status}.`,
          "success"
        );
      } catch (err) {
        onNotify(
          "Failed to send response",
          err instanceof Error ? err.message : "Error sending teacher response.",
          "error"
        );
      } finally {
        setSubmittingReply(false);
      }
      return;
    }

    // Fallback for static mock sample doubts
    setDoubts((prev) =>
      prev.map((item) =>
        item.id === activeDoubt.id
          ? {
              ...item,
              status: "Answered",
              teacherResponsePreview: text,
            }
          : item
      )
    );
    setReplyDraft("");
    onNotify(
      "Sample reply updated",
      "Demo sample doubt updated in preview mode.",
      "success"
    );
  };

  const handleCopyCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      onNotify("Join code copied", `Classroom code ${code} copied to clipboard.`, "success");
    } catch {
      onNotify("Clipboard unavailable", `Share classroom code manually: ${code}`, "info");
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight text-ink sm:text-2xl">
              Teacher Operations Console
            </h1>
            {isLiveMode ? (
              <Badge tone="success">Live Database Doubts ({liveDoubts.length})</Badge>
            ) : (
              <Badge tone="brand">Demo Preview Data</Badge>
            )}
          </div>
          <p className="mt-0.5 text-xs text-ink-muted sm:text-sm">
            Review structured student doubts, inspect original speech context, and approve teacher responses.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadDoubts()}
            loading={doubtsLoading}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Refresh Queue
          </Button>

          <div className="inline-flex self-start rounded-xl border border-border bg-subtle p-1 text-xs">
            {(["demo", "empty", "loading"] as const).map((state) => (
              <button
                key={state}
                type="button"
                onClick={() => setPreviewState(state)}
                className={`rounded-lg px-2.5 py-1 font-medium capitalize transition-colors ${
                  previewState === state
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

      {/* Overview Metric Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-muted">Demo Classrooms</span>
            <Users className="h-4 w-4 text-brand" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">{DEMO_CLASSROOMS.length}</p>
          <p className="mt-1 text-xs text-ink-soft">Sample classes loaded</p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-muted">Needs Response</span>
            <Clock className="h-4 w-4 text-status-warning" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">{pendingCount}</p>
          <p className="mt-1 text-xs text-ink-soft">New doubts &amp; student follow-ups</p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-muted">Answered</span>
            <CheckCircle2 className="h-4 w-4 text-brand" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">{answeredCount}</p>
          <p className="mt-1 text-xs text-ink-soft">Awaiting student confirmation</p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-muted">Resolved</span>
            <CheckCircle2 className="h-4 w-4 text-status-success" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">{resolvedCount}</p>
          <p className="mt-1 text-xs text-ink-soft">Confirmed understood</p>
        </Card>
      </div>

      {activeTab === "queue" && (
        <div className="space-y-4">
          {/* Filter Bar */}
          <Card className="p-4">
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Input
                id="teacher-search"
                label="Search doubts"
                placeholder="Search question or topic..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <Select
                id="teacher-status-filter"
                label="Status"
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as typeof statusFilter)
                }
              >
                <option value="all">All Statuses</option>
                <option value="Pending Teacher">Pending Teacher</option>
                <option value="Answered">Answered</option>
                <option value="Resolved">Resolved</option>
              </Select>
              <Select
                id="teacher-subject-filter"
                label="Subject"
                value={subjectFilter}
                onChange={(e) => setSubjectFilter(e.target.value)}
              >
                <option value="All Subjects">All Subjects</option>
                {allSubjects.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </Select>
              <Select
                id="teacher-priority-filter"
                label="Priority"
                value={priorityFilter}
                onChange={(e) =>
                  setPriorityFilter(e.target.value as typeof priorityFilter)
                }
              >
                <option value="all">All Priorities</option>
                <option value="Urgent">Urgent Only</option>
                <option value="Normal">Normal</option>
              </Select>
            </div>
          </Card>

          {doubtsError && (
            <div className="rounded-xl border border-status-danger/30 bg-status-danger/10 p-3.5 text-xs text-status-danger flex items-center justify-between">
              <span>Failed to fetch live doubts: {doubtsError}</span>
              <Button size="sm" variant="outline" onClick={() => void loadDoubts()}>
                Retry
              </Button>
            </div>
          )}

          {previewState === "loading" || doubtsLoading ? (
            <div className="grid gap-4 lg:grid-cols-12">
              <div className="space-y-3 lg:col-span-5">
                <CardSkeleton />
                <CardSkeleton />
              </div>
              <div className="lg:col-span-7">
                <CardSkeleton />
              </div>
            </div>
          ) : visibleDoubts.length === 0 ? (
            <EmptyState
              icon={<Inbox className="h-6 w-6" />}
              title="No incoming doubts match this filter"
              description="Adjust your filters or switch back to Demo Data to inspect the incoming doubt queue and answer shell."
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setPreviewState("demo");
                    setStatusFilter("all");
                    setSubjectFilter("All Subjects");
                    setPriorityFilter("all");
                    setSearchQuery("");
                  }}
                >
                  <Filter className="h-4 w-4" />
                  Reset Filters
                </Button>
              }
            />
          ) : (
            <div className="grid gap-5 lg:grid-cols-12">
              {/* Left List */}
              <div className="space-y-3 lg:col-span-5">
                {visibleDoubts.map((item) => {
                  const isSelected = activeDoubt?.id === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setSelectedDoubtId(item.id);
                        setReplyDraft("");
                      }}
                      className={`w-full rounded-2xl border p-4 text-left transition-all ${
                        isSelected
                          ? "border-brand bg-brand-soft/40 shadow-sm"
                          : "border-border bg-surface hover:border-border-strong"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone={STATUS_TONE[item.status]}>{item.status}</Badge>
                          <Badge tone={PRIORITY_TONE[item.priority]}>
                            {item.priority}
                          </Badge>
                        </div>
                        <span className="text-[11px] text-ink-soft">
                          {item.createdAtLabel}
                        </span>
                      </div>

                      <p className="mt-2.5 line-clamp-2 text-sm font-semibold text-ink">
                        {item.structuredQuestion}
                      </p>

                      <div className="mt-3 flex items-center justify-between text-xs text-ink-muted">
                        <span>{item.subject}</span>
                        <span className="inline-flex items-center gap-1">
                          {item.anonymous ? (
                            <>
                              <EyeOff className="h-3.5 w-3.5" />
                              Anonymous Student
                            </>
                          ) : (
                            <>
                              <User className="h-3.5 w-3.5" />
                              {item.studentDisplayName}
                            </>
                          )}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Right Answer Shell */}
              {activeDoubt && (
                <Card className="lg:col-span-7 space-y-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={STATUS_TONE[activeDoubt.status]}>
                          {activeDoubt.status}
                        </Badge>
                        <Badge tone={PRIORITY_TONE[activeDoubt.priority]}>
                          {activeDoubt.priority} Priority
                        </Badge>
                        <Badge tone="neutral">{activeDoubt.subject}</Badge>
                      </div>
                      <p className="mt-2 text-xs text-ink-muted">
                        Submitted by{" "}
                        <strong className="text-ink">
                          {activeDoubt.anonymous
                            ? "Anonymous Student (identity masked by server)"
                            : activeDoubt.studentDisplayName}
                        </strong>{" "}
                        • {activeDoubt.createdAtLabel}
                      </p>
                    </div>
                  </div>

                  {/* Structured + Original + Translation */}
                  <div className="space-y-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                        Structured Teacher-Ready Question
                      </p>
                      <p className="mt-1.5 rounded-xl border border-brand/20 bg-brand-soft/40 p-3.5 text-sm font-medium text-ink">
                        {activeDoubt.structuredQuestion}
                      </p>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                          Original Transcript ({activeDoubt.languageLabel})
                        </p>
                        <p className="mt-1.5 rounded-xl bg-subtle p-3 text-xs leading-relaxed text-ink">
                          {activeDoubt.originalTranscript}
                        </p>
                      </div>
                      <div>
                        <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                          English Translation
                        </p>
                        <p className="mt-1.5 rounded-xl bg-subtle p-3 text-xs leading-relaxed text-ink-muted">
                          {activeDoubt.translation ||
                            "Original question is already in English."}
                        </p>
                      </div>
                    </div>
                  </div>

                  {activeDoubt.status === "Resolved" && (
                    <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 flex items-center gap-2.5 text-xs text-emerald-700 dark:text-emerald-400">
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />
                      <span>
                        Student confirmed understanding and marked this doubt as <strong>Resolved</strong>. You may still post further clarification if needed.
                      </span>
                    </div>
                  )}

                  {activeDoubt.status === "Follow-up" && (
                    <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 flex items-center gap-2.5 text-xs text-amber-700 dark:text-amber-400">
                      <AlertCircle className="h-4 w-4 shrink-0 text-amber-500" />
                      <span>
                        Student posted a follow-up question. Please review the thread and reply below.
                      </span>
                    </div>
                  )}

                  {/* Conversation Thread */}
                  {activeDoubt.replies && activeDoubt.replies.length > 0 ? (
                    <div className="space-y-3 border-t border-border pt-4">
                      <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                        Conversation Thread ({activeDoubt.replies.length} {activeDoubt.replies.length === 1 ? "message" : "messages"})
                      </p>
                      <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                        {activeDoubt.replies.map((rep) => (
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
                                {rep.author_role === "teacher"
                                  ? "👨‍🏫 Teacher (You)"
                                  : "🎓 " + (activeDoubt.anonymous ? "Anonymous Student" : rep.author_name || "Student")}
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
                    </div>
                  ) : activeDoubt.teacherResponsePreview ? (
                    <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-3.5 text-xs sm:text-sm">
                      <p className="font-semibold text-status-success">
                        Approved Teacher Response
                      </p>
                      <p className="mt-1 text-ink whitespace-pre-wrap">
                        {activeDoubt.teacherResponsePreview}
                      </p>
                    </div>
                  ) : null}

                  {/* Teacher Answer Interface */}
                  <div className="space-y-3 border-t border-border pt-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-ink">
                        Teacher Response Composer
                      </span>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={handleInsertAiDraft}
                      >
                        <Sparkles className="h-3.5 w-3.5 text-brand" />
                        Insert AI Draft Suggestion
                      </Button>
                    </div>

                    <Textarea
                      id="teacher-reply-composer"
                      placeholder="Write your explanation or insert and edit an AI suggestion. AI drafts are never sent automatically."
                      value={replyDraft}
                      onChange={(e) => setReplyDraft(e.target.value)}
                      hint={isLiveMode ? "Submitting stores your response in the database and marks the doubt as Answered." : "Sample preview mode."}
                    />

                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span className="inline-flex items-center gap-1.5 text-xs text-ink-soft">
                        <AlertCircle className="h-3.5 w-3.5" />
                        Explicit teacher approval required
                      </span>
                      <Button
                        variant="primary"
                        size="md"
                        onClick={handlePreviewApproveReply}
                        loading={submittingReply}
                        disabled={submittingReply || !replyDraft.trim()}
                      >
                        <Send className="h-4 w-4" />
                        Approve &amp; Send Reply
                      </Button>
                    </div>
                  </div>
                </Card>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === "classrooms" && (
        <div className="space-y-5">
          {/* Create new classroom */}
          <Card>
            <h2 className="text-base font-semibold text-ink">
              Create a New Classroom
            </h2>
            <p className="mt-0.5 text-xs text-ink-muted">
              Students join privately using the generated 6-character code.
            </p>
            <form
              onSubmit={handleCreateClassroom}
              className="mt-4 grid gap-3 sm:grid-cols-12 sm:items-end"
            >
              <div className="sm:col-span-5">
                <Input
                  label="Classroom name"
                  value={newClassName}
                  onChange={(e) => setNewClassName(e.target.value)}
                  placeholder="e.g., CS201 Data Structures"
                  required
                  minLength={2}
                />
              </div>
              <div className="sm:col-span-5">
                <Input
                  label="Description (optional)"
                  value={newClassDesc}
                  onChange={(e) => setNewClassDesc(e.target.value)}
                  placeholder="e.g., Fall 2026 Section A"
                />
              </div>
              <div className="sm:col-span-2">
                <Button
                  type="submit"
                  variant="primary"
                  className="w-full"
                  loading={creatingClass}
                >
                  <Plus className="h-4 w-4" />
                  Create
                </Button>
              </div>
            </form>
          </Card>

          {liveClassrooms.length > 0 && (
            <div className="space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                Your Live Classrooms ({liveClassrooms.length})
              </h3>
              <div className="grid gap-4 md:grid-cols-2">
                {liveClassrooms.map((cls) => (
                  <Card key={cls.id} className="border-brand/40">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h2 className="text-base font-semibold text-ink">
                          {cls.name}
                        </h2>
                        <p className="mt-0.5 text-xs text-ink-muted">
                          {cls.member_count} enrolled students •{" "}
                          {cls.subjects.length} subjects
                        </p>
                      </div>
                      <Badge tone="success">Live Class</Badge>
                    </div>

                    <div className="mt-4 flex flex-wrap gap-1.5">
                      {cls.subjects.length > 0 ? (
                        cls.subjects.map((subj) => (
                          <Badge key={subj.id} tone="brand">
                            {subj.name}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-xs text-ink-soft">
                          No subjects yet — add one below.
                        </span>
                      )}
                    </div>

                    <div className="mt-3 flex gap-2">
                      <input
                        type="text"
                        value={subjectInputs[cls.id] || ""}
                        onChange={(e) =>
                          setSubjectInputs((prev) => ({
                            ...prev,
                            [cls.id]: e.target.value,
                          }))
                        }
                        placeholder="Add subject (e.g., Recursion)"
                        className="flex-1 rounded-xl border border-border bg-surface px-3 py-1.5 text-xs text-ink placeholder:text-ink-soft focus:border-brand focus:outline-none"
                      />
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => void handleAddSubject(cls.id)}
                      >
                        Add
                      </Button>
                    </div>

                    <div className="mt-4 flex items-center justify-between rounded-xl border border-border bg-subtle/60 px-3.5 py-2.5">
                      <div>
                        <span className="text-[11px] text-ink-soft">
                          Joining Code
                        </span>
                        <p className="font-mono text-sm font-bold text-ink">
                          {cls.code}
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleCopyCode(cls.code)}
                      >
                        <Copy className="h-3.5 w-3.5" />
                        Copy Code
                      </Button>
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
              {DEMO_CLASSROOMS.map((cls) => (
                <Card key={cls.id}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h2 className="text-base font-semibold text-ink">{cls.name}</h2>
                      <p className="mt-0.5 text-xs text-ink-muted">
                        {cls.studentCount} demo students • {cls.subjects.length} subjects
                      </p>
                    </div>
                    <Badge tone="neutral">Demo Class</Badge>
                  </div>

                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {cls.subjects.map((subj) => (
                      <Badge key={subj} tone="brand">
                        {subj}
                      </Badge>
                    ))}
                  </div>

                  <div className="mt-5 flex items-center justify-between rounded-xl border border-border bg-subtle/60 px-3.5 py-2.5">
                    <div>
                      <span className="text-[11px] text-ink-soft">Joining Code</span>
                      <p className="font-mono text-sm font-bold text-ink">{cls.code}</p>
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleCopyCode(cls.code)}
                    >
                      <Copy className="h-3.5 w-3.5" />
                      Copy Code
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === "insights" && (
        <Card>
          <EmptyState
            icon={<Activity className="h-6 w-6" />}
            title="No real classroom insights yet"
            description="HelperAI derives similarity groups, common misconceptions, and suggested revision topics strictly from real persisted student submissions. Demo preview samples are intentionally excluded from analytics, and multilingual clustering remains provisional until Stage 9 validation."
          />
        </Card>
      )}
    </div>
  );
}
