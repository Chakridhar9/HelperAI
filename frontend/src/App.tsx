import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Mic,
  Moon,
  RefreshCw,
  Shield,
  Sun,
  Users,
} from "lucide-react";
import { Badge } from "./components/ui/Badge";
import { Card } from "./components/ui/Card";
import { PrivacyModal } from "./components/ui/PrivacyModal";
import { fetchHealth, type HealthResponse } from "./lib/api";

export function App() {
  const [darkMode, setDarkMode] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [privacyOpen, setPrivacyOpen] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  const loadHealth = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(
        err instanceof Error
          ? err.message
          : "Failed to connect to the HelperAI backend."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadHealth();
  }, []);

  const configuredProviders = (group: Record<string, string> | undefined) =>
    group
      ? Object.entries(group).filter(([, state]) => state === "configured")
      : [];

  const sttConfigured = configuredProviders(health?.providers.stt);
  const llmConfigured = configuredProviders(health?.providers.llm);

  return (
    <div className="min-h-screen bg-canvas text-ink transition-colors">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand text-white shadow-sm">
              <Mic className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-bold tracking-tight">HelperAI</span>
                <Badge tone="brand">Stage 1 Foundation</Badge>
              </div>
              <p className="text-xs text-ink-muted">
                Ask without fear. Learn without limits.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPrivacyOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-surface px-3 py-2 text-xs font-medium text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <Shield className="h-4 w-4" />
              <span className="hidden sm:inline">Privacy</span>
            </button>
            <button
              type="button"
              onClick={() => setDarkMode((prev) => !prev)}
              aria-label="Toggle color theme"
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-surface text-ink-muted hover:bg-subtle hover:text-ink"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
        <section className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="neutral">Voice-first Classroom Doubt Assistant</Badge>
            {health?.demo_mode_enabled && (
              <Badge tone="brand">Demo / Keyless Startup Ready</Badge>
            )}
          </div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
            Turn spoken classroom doubts into clear, teacher-ready questions.
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-ink-muted sm:text-base">
            HelperAI gives students a private space to speak naturally, clarify meaning
            step by step, review translations, and submit with confidence—while keeping
            teachers in full control of classroom answers.
          </p>
        </section>

        <div className="grid gap-5 md:grid-cols-2">
          <Card>
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold">Backend System Status</h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Live check from <code className="font-mono">/api/v1/health</code>
                </p>
              </div>
              <button
                type="button"
                onClick={loadHealth}
                disabled={loading}
                className="inline-flex items-center gap-1.5 rounded-xl border border-border px-3 py-1.5 text-xs font-medium text-ink-muted hover:bg-subtle hover:text-ink disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>

            {loading && (
              <div className="mt-5 rounded-xl border border-border bg-subtle/60 p-4 text-sm text-ink-muted">
                Checking backend and database connectivity...
              </div>
            )}

            {!loading && error && (
              <div className="mt-5 rounded-xl border border-red-500/30 bg-red-500/10 p-4">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-status-danger" />
                  <div className="space-y-1 text-sm">
                    <p className="font-semibold text-status-danger">
                      Backend connection failed
                    </p>
                    <p className="text-xs text-ink-muted">{error}</p>
                  </div>
                </div>
              </div>
            )}

            {!loading && health && (
              <div className="mt-5 space-y-3 text-sm">
                <div className="flex items-center justify-between rounded-xl bg-subtle/70 px-3.5 py-2.5">
                  <span className="text-ink-muted">API & Database</span>
                  <Badge tone={health.ok ? "success" : "danger"}>
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {health.status} ({health.database.dialect})
                  </Badge>
                </div>

                <div className="flex items-center justify-between rounded-xl bg-subtle/70 px-3.5 py-2.5">
                  <span className="text-ink-muted">Speech-to-Text Providers</span>
                  <Badge tone={sttConfigured.length > 0 ? "success" : "warning"}>
                    {sttConfigured.length > 0
                      ? `${sttConfigured.map(([k]) => k).join(", ")} configured`
                      : "Unconfigured (Text fallback ready)"}
                  </Badge>
                </div>

                <div className="flex items-center justify-between rounded-xl bg-subtle/70 px-3.5 py-2.5">
                  <span className="text-ink-muted">AI Reasoning Providers</span>
                  <Badge tone={llmConfigured.length > 0 ? "success" : "warning"}>
                    {llmConfigured.length > 0
                      ? `${llmConfigured.map(([k]) => k).join(", ")} configured`
                      : "Unconfigured (Deterministic fallback)"}
                  </Badge>
                </div>

                <div className="flex items-center justify-between rounded-xl bg-subtle/70 px-3.5 py-2.5">
                  <span className="text-ink-muted">Environment</span>
                  <span className="font-mono text-xs text-ink">{health.environment}</span>
                </div>
              </div>
            )}
          </Card>

          <Card>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
                <Users className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold">Validated Build Progression</h2>
                <p className="text-xs text-ink-muted">
                  Features unlock only after empirical verification
                </p>
              </div>
            </div>

            <ul className="mt-5 space-y-2.5 text-sm">
              <li className="flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5">
                <span>1. Core API, DB Migrations & Design System</span>
                <Badge tone="success">Active</Badge>
              </li>
              <li className="flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5">
                <span>2. Auth, Demo Accounts & Classrooms</span>
                <Badge tone="neutral">Stage 3</Badge>
              </li>
              <li className="flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5">
                <span>3. Voice Capture & Telugu/English Benchmarks</span>
                <Badge tone="warning">Pending Stage 4</Badge>
              </li>
              <li className="flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5">
                <span>4. AI Clarification, Teacher Board & Follow-ups</span>
                <Badge tone="neutral">Stages 5–8</Badge>
              </li>
            </ul>
          </Card>
        </div>
      </main>

      <PrivacyModal
        open={privacyOpen}
        privacyNotice={
          health?.privacy_notice ||
          "Audio uploads are processed transiently and deleted immediately after transcription."
        }
        onClose={() => setPrivacyOpen(false)}
      />
    </div>
  );
}

export default App;
