import { useState, useEffect } from "react";
import {
  Sparkles,
  HelpCircle,
  BookOpen,
  CheckCircle2,
  AlertCircle,
  EyeOff,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  Send,
  Edit3,
} from "lucide-react";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Select } from "../ui/FormFields";
import { listClassrooms, createDoubt, type ClassroomItem, type CreateDoubtPayload } from "../../lib/api";
import { Card } from "../ui/Card";
import { Input, Textarea } from "../ui/FormFields";
import {
  analyzeDoubt,
  clarifyDoubt,
  explainConcept,
  type DoubtAnalysis,
  type ConceptExplanation,
  type TeacherReadyDoubt,
} from "../../lib/api";

interface DoubtWorkbenchProps {
  rawText: string;
  languageHint?: string;
  initialSubject?: string;
  isAnonymous: boolean;
  onAnonymousChange: (anon: boolean) => void;
  onConfirmReady: (doubt: TeacherReadyDoubt) => void;
  onNotify: (title: string, description: string, tone?: "info" | "success" | "warning" | "error") => void;
  onReset?: () => void;
}

export function DoubtWorkbench({
  rawText,
  languageHint = "auto",
  initialSubject = "General",
  isAnonymous,
  onAnonymousChange,
  onConfirmReady,
  onNotify,
  onReset,
}: DoubtWorkbenchProps) {
  // Load classrooms for submission
  const [classrooms, setClassrooms] = useState<ClassroomItem[]>([]);
  
  const [selectedClassroom, setSelectedClassroom] = useState<string>("");

  useEffect(() => {
    const fetch = async () => {

      try {
        const res = await listClassrooms();
        setClassrooms(res.classrooms);
        if (res.classrooms.length) setSelectedClassroom(res.classrooms[0].id);
      } catch (err) {
        onNotify("Classroom load failed", err instanceof Error ? err.message : "Unable to fetch classrooms", "error");
      } finally {
  
      }
    };
    void fetch();
  }, []);


  const [phase, setPhase] = useState<"idle" | "analyzing" | "analyzed" | "clarifying" | "error">("idle");
  const [analysis, setAnalysis] = useState<DoubtAnalysis | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Clarification state
  const [clarificationAnswer, setClarificationAnswer] = useState("");
  const [clarificationSkipped, setClarificationSkipped] = useState(false);

  // Optional Concept Explanation state
  const [explanationOpen, setExplanationOpen] = useState(false);
  const [explanationLoading, setExplanationLoading] = useState(false);
  const [explanation, setExplanation] = useState<ConceptExplanation | null>(null);

  // Teacher-Ready Editable fields
  const [editedTitle, setEditedTitle] = useState("");
  const [editedQuestion, setEditedQuestion] = useState("");
  const [editedSubject, setEditedSubject] = useState(initialSubject);
  const [editedTopic, setEditedTopic] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Auto-analyze when raw text is provided and not yet analyzed
  useEffect(() => {
    if (rawText.trim() && phase === "idle") {
      void handleAnalyze();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rawText]);

  const handleAnalyze = async () => {
    if (!rawText.trim()) return;
    setPhase("analyzing");
    setErrorMsg(null);
    try {
      const res = await analyzeDoubt(rawText, languageHint);
      setAnalysis(res.analysis);
      setEditedTitle(res.analysis.structured_title || "Classroom Doubt");
      setEditedQuestion(res.analysis.structured_question || rawText);
      setEditedSubject(res.analysis.subject || initialSubject);
      setEditedTopic(res.analysis.topic || "");
      setClarificationSkipped(false);
      setPhase("analyzed");

      if (res.analysis.needs_clarification) {
        onNotify(
          "Quick clarification needed",
          "Answering this quick question will help your teacher understand better.",
          "info"
        );
      } else {
        onNotify(
          "Doubt structured",
          "Your doubt has been organized into a teacher-ready question.",
          "success"
        );
      }
    } catch (err) {
      setPhase("error");
      const msg = err instanceof Error ? err.message : "Failed to analyze doubt.";
      setErrorMsg(msg);
      onNotify("Analysis failed", msg, "error");
    }
  };

  const handleClarify = async () => {
    if (!analysis || !clarificationAnswer.trim()) return;
    setPhase("clarifying");
    setErrorMsg(null);
    try {
      const res = await clarifyDoubt(
        rawText,
        analysis.clarification_question || "",
        clarificationAnswer.trim(),
        analysis
      );
      setAnalysis(res.analysis);
      setEditedTitle(res.analysis.structured_title);
      setEditedQuestion(res.analysis.structured_question);
      if (res.analysis.subject) setEditedSubject(res.analysis.subject);
      if (res.analysis.topic) setEditedTopic(res.analysis.topic);
      setClarificationAnswer("");
      setPhase("analyzed");
      onNotify("Context updated", "Your answer has been integrated into the doubt.", "success");
    } catch (err) {
      setPhase("analyzed");
      const msg = err instanceof Error ? err.message : "Failed to incorporate clarification.";
      onNotify("Clarification update failed", msg, "error");
    }
  };

  const handleExplainToggle = async () => {
    if (!explanationOpen && !explanation && analysis) {
      setExplanationLoading(true);
      try {
        const topicToExplain = analysis.topic || editedTopic || editedSubject || "Key Concept";
        const res = await explainConcept(
          topicToExplain,
          analysis.context || rawText,
          analysis.detected_language
        );
        setExplanation(res.explanation);
      } catch (err) {
        onNotify(
          "Explanation unavailable",
          err instanceof Error ? err.message : "Could not fetch concept explanation.",
          "warning"
        );
      } finally {
        setExplanationLoading(false);
      }
    }
    setExplanationOpen(!explanationOpen);
  };

  const handleConfirmAndSave = async () => {
    if (!editedTitle.trim() || !editedQuestion.trim()) {
      onNotify("Missing fields", "Title and question cannot be empty.", "warning");
      return;
    }
    if (!confirmed) {
      onNotify(
        "Confirmation required",
        "Please check the confirmation box to confirm this question represents your doubt.",
        "warning"
      );
      return;
    }
    if (!selectedClassroom) {
      onNotify("Select classroom", "Please select a classroom before submitting.", "warning");
      return;
    }

    setSubmitting(true);
    const doubtPayload: CreateDoubtPayload = {
      classroom_id: selectedClassroom,
      original_transcript: rawText,
      structured_title: editedTitle.trim(),
      structured_question: editedQuestion.trim(),
      subject: editedSubject || null,
      topic: editedTopic || null,
      subtopic: analysis?.subtopic || null,
      context_notes: analysis?.context_notes || null,
      original_language: analysis?.detected_language || "en",
      is_anonymous: isAnonymous,
    };

    try {
      const res = await createDoubt(doubtPayload);
      const teacherReady: TeacherReadyDoubt = {
        original_text: res.doubt.original_transcript,
        structured_title: res.doubt.structured_title,
        structured_question: res.doubt.structured_question,
        subject: res.doubt.subject,
        topic: res.doubt.topic,
        subtopic: res.doubt.subtopic,
        context_notes: res.doubt.context_notes,
        detected_language: res.doubt.original_language,
        confirmed_by_student: true,
        is_anonymous: res.doubt.is_anonymous,
      };
      onConfirmReady(teacherReady);
      onNotify(
        "Doubt submitted",
        "Your doubt has been sent to the teacher.",
        "success"
      );
    } catch (err) {
      onNotify(
        "Submission failed",
        err instanceof Error ? err.message : "Unable to submit doubt.",
        "error"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* 1. Processing / Loading state */}
      {phase === "analyzing" && (
        <Card>
          <div className="flex flex-col items-center justify-center py-8 text-center space-y-3">
            <div className="h-10 w-10 animate-spin rounded-full border-3 border-brand border-t-transparent" />
            <div>
              <p className="text-sm font-semibold text-ink">Understanding your doubt...</p>
              <p className="text-xs text-ink-muted">
                Extracting core concepts, identifying subject, and structuring for your teacher.
              </p>
            </div>
          </div>
        </Card>
      )}

      {/* 2. Error state with retry */}
      {phase === "error" && (
        <Card>
          <div className="flex items-start gap-3 text-status-danger">
            <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
            <div className="space-y-2 flex-1">
              <p className="text-sm font-semibold">Doubt Analysis Interrupted</p>
              <p className="text-xs text-ink-muted">{errorMsg}</p>
              <Button size="sm" variant="outline" onClick={handleAnalyze} leftIcon={<RefreshCw className="h-3.5 w-3.5" />}>
                Retry Analysis
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* 3. Analysis & Understanding Card */}
      {analysis && phase !== "analyzing" && (
        <Card>
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-brand" />
                <h4 className="text-sm font-semibold text-ink">AI Understanding</h4>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {analysis.detected_language && (
                  <Badge tone="neutral">
                    {analysis.detected_language === "te-en"
                      ? "Telugu-English"
                      : analysis.detected_language === "te"
                      ? "Telugu"
                      : "English"}
                  </Badge>
                )}
                {analysis.subject && <Badge tone="brand">{analysis.subject}</Badge>}
                {analysis.topic && <Badge tone="neutral">{analysis.topic}</Badge>}
                {analysis.ai_enhanced ? (
                  <Badge tone="success">AI Enhanced ({analysis.provider})</Badge>
                ) : (
                  <Badge tone="neutral">Deterministic Fallback</Badge>
                )}
              </div>
            </div>

            {/* Student intent summary */}
            <div className="rounded-xl bg-subtle/60 p-3 text-xs text-ink">
              <span className="font-semibold text-ink-muted uppercase tracking-wider block mb-1">
                Core Intent
              </span>
              <p>{analysis.student_intent || rawText}</p>
            </div>

            {/* Missing information warning if any */}
            {analysis.missing_information && analysis.missing_information.length > 0 && (
              <div className="text-xs text-ink-muted">
                <span className="font-medium text-status-warning">Missing context: </span>
                {analysis.missing_information.join(", ")}
              </div>
            )}
          </div>
        </Card>
      )}

      {/* 4. Intelligent Clarification Card */}
      {analysis?.needs_clarification && !clarificationSkipped && phase !== "analyzing" && (
        <Card className="border-brand/40 bg-brand-subtle/20">
          <div className="space-y-3">
            <div className="flex items-start gap-2">
              <HelpCircle className="h-5 w-5 text-brand shrink-0 mt-0.5" />
              <div>
                <h4 className="text-sm font-semibold text-ink">Quick Clarification</h4>
                <p className="text-xs text-ink-muted">
                  Answering this helps your teacher give you a targeted, accurate answer.
                </p>
              </div>
            </div>

            <div className="rounded-xl bg-surface p-3.5 border border-border space-y-2.5">
              <p className="text-sm font-medium text-ink">
                {analysis.clarification_question ||
                  "Could you provide a little more detail about what specifically feels confusing?"}
              </p>

              {/* Suggested quick options pills */}
              {analysis.suggested_clarification_options &&
                analysis.suggested_clarification_options.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {analysis.suggested_clarification_options.map((opt) => (
                      <button
                        key={opt}
                        type="button"
                        onClick={() =>
                          setClarificationAnswer((prev) =>
                            prev ? `${prev}, ${opt}` : opt
                          )
                        }
                        className="rounded-lg border border-border bg-subtle px-2.5 py-1 text-xs text-ink hover:bg-brand hover:text-white transition-colors"
                      >
                        + {opt}
                      </button>
                    ))}
                  </div>
                )}

              <Input
                value={clarificationAnswer}
                onChange={(e) => setClarificationAnswer(e.target.value)}
                placeholder="Type your clarification here..."
                className="text-xs"
              />

              <div className="flex gap-2 pt-1">
                <Button
                  size="sm"
                  variant="primary"
                  onClick={handleClarify}
                  loading={phase === "clarifying"}
                  disabled={!clarificationAnswer.trim()}
                  leftIcon={<Send className="h-3.5 w-3.5" />}
                >
                  Update Doubt
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setClarificationSkipped(true)}
                >
                  Skip Clarification
                </Button>
              </div>
            </div>
          </div>
        </Card>
      )}

      {/* 5. Optional Concept Explanation Accordion */}
      {analysis && phase !== "analyzing" && (
        <Card>
          <div className="space-y-3">
            <button
              type="button"
              onClick={handleExplainToggle}
              className="flex w-full items-center justify-between text-left text-sm font-semibold text-ink hover:text-brand transition-colors"
            >
              <span className="flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-brand" />
                Want a quick concept explanation first?
                <span className="text-xs font-normal text-ink-muted">(Optional)</span>
              </span>
              {explanationOpen ? (
                <ChevronUp className="h-4 w-4 text-ink-muted" />
              ) : (
                <ChevronDown className="h-4 w-4 text-ink-muted" />
              )}
            </button>

            {explanationOpen && (
              <div className="pt-2 border-t border-border space-y-3">
                {explanationLoading ? (
                  <div className="py-4 text-center text-xs text-ink-muted">
                    Loading friendly concept explanation...
                  </div>
                ) : explanation ? (
                  <div className="space-y-3 text-xs text-ink">
                    <p className="whitespace-pre-line leading-relaxed">{explanation.explanation}</p>

                    {explanation.key_points && explanation.key_points.length > 0 && (
                      <div className="rounded-xl bg-subtle/70 p-3 space-y-1.5">
                        <p className="font-semibold text-ink-muted uppercase tracking-wider">
                          Key Takeaways
                        </p>
                        <ul className="list-disc list-inside space-y-1">
                          {explanation.key_points.map((pt, i) => (
                            <li key={i}>{pt}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {explanation.analogy && (
                      <div className="rounded-xl border border-brand/20 bg-brand-subtle/10 p-3">
                        <span className="font-semibold text-brand block mb-1">Intuitive Analogy</span>
                        <p className="text-ink-muted">{explanation.analogy}</p>
                      </div>
                    )}

                    {explanation.example && (
                      <div className="rounded-xl bg-subtle p-3">
                        <span className="font-semibold text-ink-muted block mb-1">Example</span>
                        <p className="font-mono text-[11px] text-ink">{explanation.example}</p>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-ink-muted">Click to generate an intuitive explanation.</p>
                )}
              </div>
            )}
          </div>
        </Card>
      )}

      {/* 6. Teacher-Ready Review & Confirmation Card */}
      {analysis && phase !== "analyzing" && (
        <Card className="border-brand/30 shadow-sm">
          <div className="space-y-4">
            <div className="flex items-center gap-2 border-b border-border pb-3">
              <Edit3 className="h-4 w-4 text-brand" />
              <h4 className="text-sm font-semibold text-ink">Teacher-Ready Doubt Review</h4>
            </div>

            {/* Original student doubt (immutable display) */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-ink-muted mb-1">
                Your Original Words
              </label>
              <div className="rounded-xl bg-subtle/50 px-3 py-2 text-xs text-ink-muted font-serif italic">
                "{rawText}"
              </div>
            </div>

            {/* Editable Title */}
            <div>
              <Input
                label="Doubt Title (what your teacher sees first)"
                value={editedTitle}
                onChange={(e) => setEditedTitle(e.target.value)}
                placeholder="Concise title for your question"
              />
            </div>

            {/* Editable Structured Question */}
            <div>
              <Textarea
                label="Structured Question (clarified and detailed)"
                value={editedQuestion}
                onChange={(e) => setEditedQuestion(e.target.value)}
                rows={5}
                hint="You are in complete control: edit freely before confirming."
              />
            </div>

            {/* Subject and Topic Tags */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Subject"
                value={editedSubject}
                onChange={(e) => setEditedSubject(e.target.value)}
              />
              <Input
                label="Topic"
                value={editedTopic}
                onChange={(e) => setEditedTopic(e.target.value)}
                placeholder="e.g. Recursion, Calculus, Mechanics"
              />
            </div>

            {/* Submission options & Confirmation */}
            <div className="rounded-xl border border-border bg-subtle/40 p-3.5 space-y-3">
              {/* Classroom selector */}
              <div className="mt-2 space-y-1.5">
                {classrooms.length > 0 ? (
                  <Select
                    label="Classroom"
                    value={selectedClassroom}
                    onChange={(e) => setSelectedClassroom(e.target.value)}
                  >
                    <option value="" disabled>Select classroom</option>
                    {classrooms.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </Select>
                ) : (
                  <div className="rounded-xl border border-status-warning/40 bg-status-warning/10 p-3 text-xs text-ink">
                    <p className="font-semibold text-status-warning">No classrooms joined yet</p>
                    <p className="mt-0.5 text-ink-muted">
                      You must join or be enrolled in a classroom from the dashboard before submitting a doubt to a teacher.
                    </p>
                  </div>
                )}
              </div>
              <div className="flex items-center gap-2">
                <input
                  id="workbench-anonymous"
                  type="checkbox"
                  checked={isAnonymous}
                  onChange={(e) => onAnonymousChange(e.target.checked)}
                  className="h-4 w-4 rounded border-border accent-brand"
                />
                <label
                  htmlFor="workbench-anonymous"
                  className="flex items-center gap-1.5 text-xs text-ink cursor-pointer"
                >
                  <EyeOff className="h-3.5 w-3.5 text-ink-muted" />
                  Submit anonymously to teacher
                  <span className="text-[11px] text-ink-muted">
                    (your name will not be shown to educators)
                  </span>
                </label>
              </div>

              {/* Student Confirmation check */}
              <div className="flex items-start gap-2 pt-1 border-t border-border">
                <input
                  id="workbench-confirm"
                  type="checkbox"
                  checked={confirmed}
                  onChange={(e) => setConfirmed(e.target.checked)}
                  className="h-4 w-4 rounded border-border accent-brand mt-0.5"
                />
                <label
                  htmlFor="workbench-confirm"
                  className="text-xs text-ink font-medium cursor-pointer"
                >
                  I have reviewed this question and confirm it represents my doubt.
                </label>
              </div>
            </div>

            {/* Action buttons */}
            <div className="flex flex-wrap gap-2 pt-1">
              <Button
                type="button"
                variant="primary"
                onClick={handleConfirmAndSave}
                loading={submitting}
                disabled={!confirmed || !selectedClassroom || !editedTitle.trim() || !editedQuestion.trim() || classrooms.length === 0}
                leftIcon={<CheckCircle2 className="h-4 w-4" />}
              >
                Confirm &amp; Ready for Teacher
              </Button>
              {onReset && (
                <Button type="button" variant="ghost" size="sm" onClick={onReset}>
                  Start Over
                </Button>
              )}
            </div>

            <p className="text-[11px] text-ink-muted">
              AI never automatically submits your question. You have final control before anything is shared.
            </p>
          </div>
        </Card>
      )}
    </div>
  );
}
