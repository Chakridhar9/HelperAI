import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  EyeOff,
  Keyboard,
  Mic,
  PauseCircle,
  Sparkles,
  Square,
  Volume2,
} from "lucide-react";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { Select, Textarea } from "../ui/FormFields";

const BAR_COUNT = 24;
const IDLE_BARS = Array.from({ length: BAR_COUNT }, (_, i) =>
  14 + Math.round(Math.sin(i * 0.65) * 6)
);

export interface LocalDraftPreview {
  subject: string;
  languageLabel: string;
  text: string;
  anonymous: boolean;
}

export function VoiceCaptureShell({
  subjects,
  selectedSubject,
  onSubjectChange,
  onSaveLocalDraft,
  onNotify,
}: {
  subjects: string[];
  selectedSubject: string;
  onSubjectChange: (subject: string) => void;
  onSaveLocalDraft: (draft: LocalDraftPreview) => void;
  onNotify: (title: string, description: string, tone?: "info" | "success" | "warning" | "error") => void;
}) {
  const [mode, setMode] = useState<"voice" | "text">("voice");
  const [recordingState, setRecordingState] = useState<
    "idle" | "recording" | "preview_anim" | "stopped"
  >("idle");
  const [language, setLanguage] = useState("en-IN");
  const [bars, setBars] = useState<number[]>(IDLE_BARS);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [pauseDetected, setPauseDetected] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");
  const [anonymous, setAnonymous] = useState(true);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const silenceSinceRef = useRef<number | null>(null);

  const cleanupAudio = () => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close();
      audioCtxRef.current = null;
    }
  };

  useEffect(() => {
    return () => cleanupAudio();
  }, []);

  useEffect(() => {
    if (recordingState !== "recording" && recordingState !== "preview_anim") {
      return;
    }
    const timer = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [recordingState]);

  useEffect(() => {
    if (recordingState !== "preview_anim") return;
    let tick = 0;
    const anim = window.setInterval(() => {
      tick += 1;
      const isSimulatedPause = tick % 18 > 12;
      setPauseDetected(isSimulatedPause);
      setBars(
        Array.from({ length: BAR_COUNT }, (_, i) =>
          isSimulatedPause
            ? 12
            : 20 + Math.round(Math.abs(Math.sin(tick * 0.45 + i * 0.5)) * 68)
        )
      );
    }, 120);
    return () => window.clearInterval(anim);
  }, [recordingState]);

  const startRealMicCapture = async () => {
    setMicError(null);
    setPauseDetected(false);
    setElapsedSeconds(0);

    if (!navigator.mediaDevices?.getUserMedia) {
      setMicError(
        "Microphone capture is unavailable in this browser context. Switched option to Text Fallback."
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const audioCtx = new AudioContext();
      audioCtxRef.current = audioCtx;
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 64;
      source.connect(analyser);

      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      setRecordingState("recording");
      onNotify(
        "Microphone active",
        "Live audio level & pause detection active (Stage 4 connects STT transcription).",
        "info"
      );

      const updateWaveform = () => {
        analyser.getByteFrequencyData(dataArray);
        const nextBars = Array.from({ length: BAR_COUNT }, (_, i) => {
          const val = dataArray[i % dataArray.length] ?? 0;
          return Math.max(12, Math.min(96, Math.round((val / 255) * 100)));
        });
        setBars(nextBars);

        const avg = dataArray.reduce((a, b) => a + b, 0) / dataArray.length;
        if (avg < 8) {
          if (silenceSinceRef.current === null) {
            silenceSinceRef.current = Date.now();
          } else if (Date.now() - silenceSinceRef.current > 1800) {
            setPauseDetected(true);
          }
        } else {
          silenceSinceRef.current = null;
          setPauseDetected(false);
        }

        rafRef.current = requestAnimationFrame(updateWaveform);
      };
      rafRef.current = requestAnimationFrame(updateWaveform);
    } catch {
      cleanupAudio();
      setMicError(
        "Microphone permission was denied or no mic was detected. You can use Text Fallback or preview the waveform UI."
      );
      onNotify(
        "Microphone unavailable",
        "Use Text Fallback below to continue without a microphone.",
        "warning"
      );
    }
  };

  const stopRecording = () => {
    cleanupAudio();
    silenceSinceRef.current = null;
    setPauseDetected(false);
    setBars(IDLE_BARS);
    setRecordingState("stopped");
  };

  const toggleWaveformPreview = () => {
    if (recordingState === "preview_anim") {
      stopRecording();
      return;
    }
    cleanupAudio();
    setMicError(null);
    setElapsedSeconds(0);
    setRecordingState("preview_anim");
  };

  const formatTimer = (sec: number) => {
    const mins = Math.floor(sec / 60)
      .toString()
      .padStart(2, "0");
    const secs = (sec % 60).toString().padStart(2, "0");
    return `${mins}:${secs}`;
  };

  const handleSaveDraftPreview = () => {
    if (!draftText.trim()) {
      onNotify("Empty doubt", "Enter your question or transcript before saving a draft.", "warning");
      return;
    }
    onSaveLocalDraft({
      subject: selectedSubject === "All Subjects" ? subjects[0] || "General" : selectedSubject,
      languageLabel:
        language === "te-IN"
          ? "Telugu / Code-Mixed (Stage 4 Pending)"
          : "English",
      text: draftText.trim(),
      anonymous,
    });
    setDraftText("");
    setRecordingState("idle");
  };

  return (
    <Card className="border-brand/20 bg-surface">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold tracking-tight text-ink sm:text-xl">
              Ask Your Doubt Privately
            </h2>
            <Badge tone="brand">Voice-First</Badge>
          </div>
          <p className="mt-1 text-xs text-ink-muted sm:text-sm">
            Speak naturally in your preferred phrasing. You always review before a teacher sees anything.
          </p>
        </div>

        {/* Voice vs Text Fallback Switch */}
        <div className="inline-flex self-start rounded-xl border border-border bg-subtle p-1">
          <button
            type="button"
            onClick={() => setMode("voice")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              mode === "voice"
                ? "bg-surface text-ink shadow-sm"
                : "text-ink-muted hover:text-ink"
            }`}
          >
            <Mic className="h-3.5 w-3.5" />
            Voice
          </button>
          <button
            type="button"
            onClick={() => {
              stopRecording();
              setMode("text");
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              mode === "text"
                ? "bg-surface text-ink shadow-sm"
                : "text-ink-muted hover:text-ink"
            }`}
          >
            <Keyboard className="h-3.5 w-3.5" />
            Text Fallback
          </button>
        </div>
      </div>

      {/* Controls Row */}
      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <Select
          id="student-subject-select"
          label="Topic / Subject"
          value={selectedSubject}
          onChange={(e) => onSubjectChange(e.target.value)}
        >
          <option value="All Subjects">General / Auto-detect later</option>
          {subjects.map((subj) => (
            <option key={subj} value={subj}>
              {subj}
            </option>
          ))}
        </Select>

        <Select
          id="student-language-select"
          label="Voice Language (Provisional until Stage 4 Benchmark)"
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
        >
          <option value="en-IN">English (Indian Accent)</option>
          <option value="te-IN">Telugu / Telugu-English (Stage 4 Benchmark Pending)</option>
        </Select>
      </div>

      {mode === "voice" ? (
        <div className="mt-5 rounded-2xl border border-border bg-subtle/50 p-4 sm:p-6">
          {/* Status + Timer */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  recordingState === "recording"
                    ? "animate-pulse bg-status-danger"
                    : recordingState === "preview_anim"
                    ? "animate-pulse bg-brand"
                    : "bg-ink-soft"
                }`}
              />
              <span className="text-xs font-semibold text-ink">
                {recordingState === "recording"
                  ? "Recording via Microphone"
                  : recordingState === "preview_anim"
                  ? "Animated Waveform Preview (No Mic Audio)"
                  : recordingState === "stopped"
                  ? "Recording Stopped — Review Below"
                  : "Ready to Listen"}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {pauseDetected && (
                <Badge tone="warning">
                  <PauseCircle className="h-3.5 w-3.5" />
                  Pause detected
                </Badge>
              )}
              <span className="rounded-lg bg-surface px-2.5 py-1 font-mono text-xs font-semibold text-ink border border-border">
                {formatTimer(elapsedSeconds)}
              </span>
            </div>
          </div>

          {/* Animated Waveform */}
          <div
            aria-label="Audio waveform visualizer"
            className="mt-5 flex h-20 items-center justify-center gap-1.5 rounded-xl border border-border bg-surface px-4"
          >
            {bars.map((height, idx) => (
              <span
                key={idx}
                style={{ height: `${height}%` }}
                className={`w-1.5 rounded-full transition-all duration-100 ${
                  recordingState === "recording"
                    ? "bg-status-danger"
                    : recordingState === "preview_anim"
                    ? "bg-brand"
                    : "bg-border"
                }`}
              />
            ))}
          </div>

          {/* Permission Error Alert */}
          {micError && (
            <div
              role="alert"
              className="mt-4 flex flex-col gap-2 rounded-xl border border-amber-500/35 bg-amber-500/10 p-3.5 text-xs sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-status-warning" />
                <span className="text-ink">{micError}</span>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setMode("text")}
                className="shrink-0"
              >
                Switch to Text
              </Button>
            </div>
          )}

          {/* Recording Controls */}
          <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
            {recordingState === "recording" || recordingState === "preview_anim" ? (
              <Button variant="danger" size="lg" onClick={stopRecording}>
                <Square className="h-4 w-4 fill-current" />
                Stop Recording
              </Button>
            ) : (
              <Button variant="primary" size="lg" onClick={startRealMicCapture}>
                <Mic className="h-4 w-4" />
                Start Speaking
              </Button>
            )}

            <Button variant="outline" size="md" onClick={toggleWaveformPreview}>
              <Volume2 className="h-4 w-4" />
              {recordingState === "preview_anim"
                ? "Stop Preview"
                : "Preview Waveform"}
            </Button>
          </div>

          <p className="mt-3 text-center text-xs text-ink-soft">
            Stage 2 captures live mic levels &amp; pause detection in-browser. Speech-to-text transcription connects in Stage 4.
          </p>
        </div>
      ) : null}

      {/* Transcript Review / Text Fallback Box */}
      <div className="mt-5 space-y-3">
        <Textarea
          id="doubt-transcript-draft"
          label={
            mode === "voice"
              ? "Transcript Review / Manual Edit (Stage 2 Local Preview)"
              : "Type Your Doubt (Text Fallback)"
          }
          placeholder="Example: Sir, recursion lo base case miss aithe stack overflow enduku osthundi? Or type any question in your own words..."
          value={draftText}
          onChange={(e) => setDraftText(e.target.value)}
          hint="In Stages 4–6, spoken transcripts appear here for review, AI clarification, and explicit submission confirmation."
        />

        <div className="flex flex-col gap-3 rounded-xl border border-border bg-subtle/60 p-3.5 sm:flex-row sm:items-center sm:justify-between">
          <label className="inline-flex cursor-pointer items-center gap-2.5 text-xs sm:text-sm">
            <input
              type="checkbox"
              checked={anonymous}
              onChange={(e) => setAnonymous(e.target.checked)}
              className="h-4 w-4 rounded border-border text-brand focus:ring-brand"
            />
            <EyeOff className="h-4 w-4 text-ink-muted" />
            <span>
              <strong className="font-medium text-ink">Hide my name from teacher</strong>{" "}
              <span className="text-ink-muted">(you still keep reply access)</span>
            </span>
          </label>

          <Button variant="primary" size="md" onClick={handleSaveDraftPreview}>
            <Sparkles className="h-4 w-4" />
            Save Local Draft Preview
          </Button>
        </div>
      </div>
    </Card>
  );
}
