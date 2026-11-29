import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  EyeOff,
  Keyboard,
  Loader2,
  Mic,
  MicOff,
  Play,
  RefreshCw,
  Square,
  Volume2,
  X,
} from "lucide-react";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { Select, Textarea } from "../ui/FormFields";
import { ApiClientError, transcribeAudio, type TranscriptionResponse } from "../../lib/api";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------
const BAR_COUNT = 24;
const MAX_RECORD_SECONDS = 120;
const SILENCE_THRESHOLD_MS = 1800;
const SILENCE_RMS_THRESHOLD = 8;
const IDLE_BARS: number[] = Array.from({ length: BAR_COUNT }, (_, i) =>
  14 + Math.round(Math.sin(i * 0.65) * 6)
);

const LANGUAGE_OPTIONS = [
  { value: "auto", label: "Auto-detect" },
  { value: "en-IN", label: "English (India)" },
  { value: "te-IN", label: "Telugu (తెలుగు)" },
  { value: "hi-IN", label: "Hindi (हिंदी)" },
];

type RecordingPhase =
  | "idle"
  | "requesting_mic"
  | "recording"
  | "stopped"
  | "transcribing"
  | "done"
  | "error";

export interface LocalDraftPreview {
  subject: string;
  languageLabel: string;
  text: string;
  anonymous: boolean;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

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
  onNotify: (
    title: string,
    description: string,
    tone?: "info" | "success" | "warning" | "error"
  ) => void;
}) {
  // ---- UI state ----
  const [mode, setMode] = useState<"voice" | "text">("voice");
  const [phase, setPhase] = useState<RecordingPhase>("idle");
  const [language, setLanguage] = useState("auto");
  const [bars, setBars] = useState<number[]>(IDLE_BARS);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [pauseDetected, setPauseDetected] = useState(false);

  // ---- Mic / error state ----
  const [micError, setMicError] = useState<string | null>(null);
  const [transcriptionResult, setTranscriptionResult] =
    useState<TranscriptionResponse | null>(null);
  const [transcriptionError, setTranscriptionError] = useState<string | null>(
    null
  );

  // ---- Transcript editing ----
  const [editedTranscript, setEditedTranscript] = useState("");
  const [anonymous, setAnonymous] = useState(true);

  // ---- Text fallback ----
  const [textInput, setTextInput] = useState("");

  // ---- Refs ----
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const silenceSinceRef = useRef<number | null>(null);
  const recordedBlobRef = useRef<Blob | null>(null);
  const audioPlaybackRef = useRef<HTMLAudioElement | null>(null);
  const timerRef = useRef<number | null>(null);

  // ---- Cleanup ----
  const cleanupAudio = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close();
      audioCtxRef.current = null;
    }
    if (audioPlaybackRef.current) {
      audioPlaybackRef.current.pause();
      audioPlaybackRef.current.src = "";
    }
  }, []);

  useEffect(() => {
    return () => cleanupAudio();
  }, [cleanupAudio]);

  // ---- Waveform idle animation when done/error ----
  useEffect(() => {
    if (phase !== "idle" && phase !== "error") return;
    setBars(IDLE_BARS);
  }, [phase]);

  // ---- Recording timer ----
  useEffect(() => {
    if (phase !== "recording") return;
    timerRef.current = window.setInterval(() => {
      setElapsedSeconds((prev) => {
        if (prev + 1 >= MAX_RECORD_SECONDS) {
          void stopRecording();
          return prev + 1;
        }
        return prev + 1;
      });
    }, 1000);
    return () => {
      if (timerRef.current !== null) clearInterval(timerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  // ---- Core recording logic ----
  const startRecording = async () => {
    setMicError(null);
    setTranscriptionResult(null);
    setTranscriptionError(null);
    setEditedTranscript("");
    setPauseDetected(false);
    setElapsedSeconds(0);
    chunksRef.current = [];
    recordedBlobRef.current = null;

    // Check browser support
    if (!navigator.mediaDevices?.getUserMedia) {
      setMicError(
        "Microphone access is not supported in this browser or context. " +
          "On iOS, use Safari. Switch to text input below."
      );
      setPhase("error");
      return;
    }

    setPhase("requesting_mic");

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
    } catch (err) {
      const e = err as Error;
      if (
        e.name === "NotAllowedError" ||
        e.name === "PermissionDeniedError"
      ) {
        setMicError(
          "Microphone permission was denied. " +
            "Please allow microphone access in your browser settings, then try again."
        );
      } else if (e.name === "NotFoundError" || e.name === "DevicesNotFoundError") {
        setMicError(
          "No microphone found on this device. Use text input to describe your doubt."
        );
      } else {
        setMicError(
          `Microphone unavailable: ${e.message || e.name}. Try refreshing or use text input.`
        );
      }
      setPhase("error");
      return;
    }

    streamRef.current = stream;

    // Web Audio analyser for waveform + silence detection
    const audioCtx = new AudioContext();
    audioCtxRef.current = audioCtx;
    const source = audioCtx.createMediaStreamSource(stream);
    const analyser = audioCtx.createAnalyser();
    analyser.fftSize = 64;
    source.connect(analyser);
    const dataArray = new Uint8Array(analyser.frequencyBinCount);

    // MediaRecorder (prefer webm/opus, fall back to whatever the browser offers)
    const mimeType = getSupportedMimeType();
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : {});
    mediaRecorderRef.current = recorder;

    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunksRef.current.push(e.data);
    };

    recorder.onstop = () => {
      const blob = new Blob(chunksRef.current, {
        type: mimeType || recorder.mimeType || "audio/webm",
      });
      recordedBlobRef.current = blob;
    };

    recorder.start(500); // collect in 500ms chunks
    setPhase("recording");

    // Waveform animation + silence detection
    const drawWaveform = () => {
      analyser.getByteFrequencyData(dataArray);
      const nextBars = Array.from({ length: BAR_COUNT }, (_, i) => {
        const val = dataArray[i % dataArray.length] ?? 0;
        return Math.max(10, Math.min(100, Math.round((val / 255) * 100)));
      });
      setBars(nextBars);

      const avg = dataArray.reduce((a, b) => a + b, 0) / dataArray.length;
      if (avg < SILENCE_RMS_THRESHOLD) {
        if (silenceSinceRef.current === null) {
          silenceSinceRef.current = Date.now();
        } else if (Date.now() - silenceSinceRef.current > SILENCE_THRESHOLD_MS) {
          setPauseDetected(true);
        }
      } else {
        silenceSinceRef.current = null;
        setPauseDetected(false);
      }

      rafRef.current = requestAnimationFrame(drawWaveform);
    };
    rafRef.current = requestAnimationFrame(drawWaveform);
  };

  const stopRecording = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (mediaRecorderRef.current?.state !== "inactive") {
      mediaRecorderRef.current?.stop();
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close();
      audioCtxRef.current = null;
    }
    setBars(IDLE_BARS);
    setPauseDetected(false);
    setPhase("stopped");
  }, []);

  const retryRecording = () => {
    cleanupAudio();
    setPhase("idle");
    setTranscriptionResult(null);
    setTranscriptionError(null);
    setEditedTranscript("");
    recordedBlobRef.current = null;
    chunksRef.current = [];
  };

  const playbackRecording = () => {
    const blob = recordedBlobRef.current;
    if (!blob) return;
    if (audioPlaybackRef.current) {
      audioPlaybackRef.current.pause();
    }
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audioPlaybackRef.current = audio;
    audio.play().catch(() => {
      onNotify("Playback failed", "Cannot play audio in this browser.", "warning");
    });
    audio.onended = () => URL.revokeObjectURL(url);
  };

  const submitForTranscription = async () => {
    const blob = recordedBlobRef.current;
    if (!blob) {
      setTranscriptionError("No audio recording found. Please record again.");
      return;
    }

    setPhase("transcribing");
    setTranscriptionError(null);

    const ext = blob.type.includes("webm")
      ? "webm"
      : blob.type.includes("ogg")
      ? "ogg"
      : blob.type.includes("mp4")
      ? "mp4"
      : "webm";
    const filename = `doubt_recording.${ext}`;

    // Map language hint for API (strip suffix for auto)
    const langHint = language === "auto" ? "auto" : language;

    try {
      const result = await transcribeAudio(blob, filename, langHint);
      setTranscriptionResult(result);
      setEditedTranscript(result.transcript);
      setPhase("done");
      if (result.low_confidence) {
        onNotify(
          "Low confidence transcription",
          result.confidence_warning ||
            "Please carefully review and edit the transcript before proceeding.",
          "warning"
        );
      }
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.message
          : err instanceof Error
          ? err.message
          : "Transcription request failed.";

      setTranscriptionError(message);
      setPhase("stopped");
      onNotify("Transcription failed", message, "error");
    }
  };

  const saveAsDraft = () => {
    const text =
      mode === "text" ? textInput.trim() : editedTranscript.trim();
    if (!text) {
      onNotify("Nothing to save", "Enter or record a doubt first.", "warning");
      return;
    }
    const langLabel =
      LANGUAGE_OPTIONS.find((l) => l.value === language)?.label ?? language;
    onSaveLocalDraft({ subject: selectedSubject, languageLabel: langLabel, text, anonymous });
    onNotify(
      "Draft saved",
      "Your doubt has been saved locally. Submit it from My Doubts.",
      "success"
    );
  };

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60)
      .toString()
      .padStart(2, "0");
    const s = (secs % 60).toString().padStart(2, "0");
    return `${m}:${s}`;
  };

  const confidencePct =
    transcriptionResult?.confidence !== null &&
    transcriptionResult?.confidence !== undefined
      ? Math.round(transcriptionResult.confidence * 100)
      : null;

  // ---- Render ----
  return (
    <div className="space-y-4">
      {/* Mode toggle */}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setMode("voice")}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-sm font-medium transition-colors ${
            mode === "voice"
              ? "border-brand bg-brand text-white"
              : "border-border bg-surface text-ink-muted hover:text-ink"
          }`}
        >
          <Mic className="h-4 w-4" />
          Voice
        </button>
        <button
          type="button"
          onClick={() => setMode("text")}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-sm font-medium transition-colors ${
            mode === "text"
              ? "border-brand bg-brand text-white"
              : "border-border bg-surface text-ink-muted hover:text-ink"
          }`}
        >
          <Keyboard className="h-4 w-4" />
          Text Fallback
        </button>
      </div>

      {/* Controls row */}
      <div className="flex flex-wrap gap-3">
        {subjects.length > 0 && (
          <div className="w-40">
            <Select
              label="Subject"
              value={selectedSubject}
              onChange={(e) => onSubjectChange(e.target.value)}
              className="text-sm"
            >
              <option value="All Subjects">All Subjects</option>
              {subjects.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </div>
        )}
        {mode === "voice" && (
          <div className="w-44">
            <Select
              label="Language"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="text-sm"
            >
              {LANGUAGE_OPTIONS.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </Select>
          </div>
        )}
      </div>

      {/* ---- VOICE MODE ---- */}
      {mode === "voice" && (
        <Card>
          {/* Waveform */}
          <div
            aria-label="Audio waveform visualizer"
            className="relative flex h-24 w-full items-end justify-center gap-[2px] overflow-hidden rounded-xl bg-subtle px-3 py-3"
          >
            {bars.map((h, i) => (
              <span
                key={i}
                className={`w-[3px] rounded-full transition-all duration-75 ${
                  phase === "recording"
                    ? pauseDetected
                      ? "bg-status-warning"
                      : "bg-brand"
                    : phase === "transcribing"
                    ? "bg-brand/60 animate-pulse"
                    : "bg-border"
                }`}
                style={{ height: `${Math.max(8, Math.min(100, h))}%` }}
              />
            ))}
            {/* Overlay indicators */}
            {phase === "recording" && (
              <div className="absolute left-3 top-2 flex items-center gap-1.5">
                <span className="h-2 w-2 animate-ping rounded-full bg-status-danger" />
                <span className="text-xs font-semibold text-status-danger">
                  REC {formatTime(elapsedSeconds)}
                </span>
              </div>
            )}
            {phase === "transcribing" && (
              <div className="absolute inset-0 flex items-center justify-center bg-surface/70">
                <Loader2 className="h-6 w-6 animate-spin text-brand" />
                <span className="ml-2 text-sm font-medium text-brand">
                  Transcribing…
                </span>
              </div>
            )}
          </div>

          {/* Pause hint */}
          {phase === "recording" && pauseDetected && (
            <div className="mt-2 flex items-center gap-1.5 text-xs text-status-warning">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>Pause detected — tap Stop when you&apos;re done.</span>
            </div>
          )}

          {/* Mic error */}
          {micError && (
            <div
              role="alert"
              className="mt-3 flex items-start gap-2 rounded-xl border border-status-danger/30 bg-status-danger/10 px-3 py-2.5 text-xs text-status-danger"
            >
              <MicOff className="mt-0.5 h-4 w-4 shrink-0" />
              <p>{micError}</p>
            </div>
          )}

          {/* Action buttons */}
          <div className="mt-4 flex flex-wrap gap-2">
            {(phase === "idle" || phase === "error") && (
              <Button
                type="button"
                variant="primary"
                onClick={() => void startRecording()}
                leftIcon={<Mic className="h-4 w-4" />}
              >
                Start Recording
              </Button>
            )}

            {phase === "requesting_mic" && (
              <Button type="button" variant="primary" disabled>
                <Loader2 className="h-4 w-4 animate-spin" />
                Requesting microphone…
              </Button>
            )}

            {phase === "recording" && (
              <Button
                type="button"
                variant="danger"
                onClick={stopRecording}
                leftIcon={<Square className="h-4 w-4" />}
              >
                Stop Recording
              </Button>
            )}

            {phase === "stopped" && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={playbackRecording}
                  leftIcon={<Play className="h-4 w-4" />}
                >
                  Play Back
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  onClick={() => void submitForTranscription()}
                  leftIcon={<Volume2 className="h-4 w-4" />}
                >
                  Transcribe
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={retryRecording}
                  leftIcon={<RefreshCw className="h-4 w-4" />}
                >
                  Re-record
                </Button>
              </>
            )}

            {phase === "done" && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={retryRecording}
                leftIcon={<RefreshCw className="h-4 w-4" />}
              >
                Re-record
              </Button>
            )}
          </div>

          {/* Duration / status badge */}
          {elapsedSeconds > 0 && phase !== "idle" && (
            <div className="mt-2 flex gap-1.5">
              <Badge tone="neutral">{formatTime(elapsedSeconds)} recorded</Badge>
              {phase === "done" && transcriptionResult?.fallback_used && (
                <Badge tone="warning">Fallback provider used</Badge>
              )}
            </div>
          )}

          {/* Transcription error */}
          {transcriptionError && (
            <div
              role="alert"
              className="mt-4 rounded-xl border border-status-danger/30 bg-status-danger/10 px-3.5 py-3 text-xs text-status-danger"
            >
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="font-semibold">Transcription failed</p>
                  <p className="mt-0.5">{transcriptionError}</p>
                  <p className="mt-1 text-ink-muted">
                    You can play back your recording, try again, or switch to
                    text input below.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* ---- Transcript review panel ---- */}
          {phase === "done" && transcriptionResult && (
            <div className="mt-5 space-y-3 border-t border-border pt-5">
              {/* Confidence / warning */}
              {transcriptionResult.low_confidence ? (
                <div className="flex items-start gap-2 rounded-xl border border-status-warning/40 bg-status-warning/10 px-3.5 py-3 text-xs text-status-warning">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <p className="font-semibold">Review carefully — low confidence</p>
                    <p className="mt-0.5">
                      {transcriptionResult.confidence_warning ||
                        "Please review and edit the transcript before continuing."}
                    </p>
                  </div>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-xs text-status-success">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>
                    Transcription complete
                    {confidencePct !== null
                      ? ` — ${confidencePct}% confidence`
                      : ""}
                    {" "}via{" "}
                    <span className="font-medium">{transcriptionResult.provider}</span>
                    {" "}({transcriptionResult.latency_ms}ms)
                  </span>
                </div>
              )}

              {/* Detected language */}
              {transcriptionResult.detected_language && (
                <p className="text-xs text-ink-muted">
                  Detected language:{" "}
                  <span className="font-medium">
                    {transcriptionResult.detected_language}
                  </span>
                </p>
              )}

              {/* Editable transcript — student is always in control */}
              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-ink-muted">
                  Your transcript — review &amp; edit
                </label>
                <Textarea
                  value={editedTranscript}
                  onChange={(e) => setEditedTranscript(e.target.value)}
                  rows={4}
                  placeholder="Your transcribed doubt appears here. Edit freely before saving."
                  hint="Your teacher will see the final version. Edit to fix any errors."
                />
              </div>

              {/* Privacy indicator */}
              <p className="rounded-xl bg-subtle/60 px-3 py-2 text-xs text-ink-muted">
                🔒 {transcriptionResult.privacy_note}
              </p>
            </div>
          )}
        </Card>
      )}

      {/* ---- TEXT FALLBACK MODE ---- */}
      {mode === "text" && (
        <Card>
          <div className="space-y-3">
            <p className="text-sm text-ink-muted">
              Describe your doubt in writing. You can still choose to send it
              anonymously.
            </p>
            <Textarea
              label="Your doubt"
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              rows={5}
              placeholder="e.g., I don't understand how recursion works in binary trees..."
              hint="Be as specific as possible — mention the topic, what confused you, and what you expected."
            />
          </div>
        </Card>
      )}

      {/* ---- Submission controls (shared) ---- */}
      {((mode === "voice" && phase === "done" && editedTranscript.trim()) ||
        (mode === "text" && textInput.trim())) && (
        <Card>
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <input
                id="anonymous-toggle"
                type="checkbox"
                checked={anonymous}
                onChange={(e) => setAnonymous(e.target.checked)}
                className="h-4 w-4 rounded border-border accent-brand"
              />
              <label
                htmlFor="anonymous-toggle"
                className="flex items-center gap-1.5 text-sm text-ink"
              >
                <EyeOff className="h-4 w-4 text-ink-muted" />
                Submit anonymously
                <span className="text-xs text-ink-muted">
                  (your name is hidden from the teacher)
                </span>
              </label>
            </div>

            <div className="flex gap-2">
              <Button
                type="button"
                variant="primary"
                onClick={saveAsDraft}
              >
                Save Draft
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  if (mode === "text") {
                    setTextInput("");
                  } else {
                    retryRecording();
                  }
                }}
                leftIcon={<X className="h-4 w-4" />}
              >
                Clear
              </Button>
            </div>

            <p className="text-xs text-ink-soft">
              Saving as a draft stores it locally. Full submission to your
              teacher activates in Stage 6.
            </p>
          </div>
        </Card>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function getSupportedMimeType(): string | null {
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  for (const type of candidates) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(type)) {
      return type;
    }
  }
  return null;
}
