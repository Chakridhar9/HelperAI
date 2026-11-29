import { useState, type FormEvent } from "react";
import {
  GraduationCap,
  Mic,
  Moon,
  Shield,
  Sparkles,
  Sun,
  UserCheck,
} from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Input, Select } from "../../components/ui/FormFields";
import { useAuth } from "../../context/AuthContext";
import type { HealthResponse } from "../../lib/api";

export function AuthPage({
  darkMode,
  onToggleDarkMode,
  health,
  healthError,
  onOpenPrivacy,
  onOpenSystemStatus,
  onNotify,
}: {
  darkMode: boolean;
  onToggleDarkMode: () => void;
  health: HealthResponse | null;
  healthError: string | null;
  onOpenPrivacy: () => void;
  onOpenSystemStatus: () => void;
  onNotify: (
    title: string,
    description?: string,
    tone?: "info" | "success" | "warning" | "error"
  ) => void;
}) {
  const { login, register, loginDemoStudent, loginDemoTeacher } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"student" | "teacher">("student");
  const [preferredLanguage, setPreferredLanguage] = useState("en");

  const [submitting, setSubmitting] = useState(false);
  const [demoLoading, setDemoLoading] = useState<"student" | "teacher" | null>(
    null
  );
  const [formError, setFormError] = useState<string | null>(null);

  const demoAllowed = health ? health.demo_mode_enabled : true;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        const user = await login(email.trim(), password);
        onNotify(
          `Welcome back, ${user.name}`,
          `Signed in as ${user.role}.`,
          "success"
        );
      } else {
        const user = await register({
          name: name.trim(),
          email: email.trim(),
          password,
          role,
          preferred_language: preferredLanguage,
        });
        onNotify(
          `Account created for ${user.name}`,
          user.is_verified
            ? "Ready to use."
            : "Account active. Email verification pending.",
          "success"
        );
      }
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Authentication failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemo = async (targetRole: "student" | "teacher") => {
    setFormError(null);
    setDemoLoading(targetRole);
    try {
      const user =
        targetRole === "student"
          ? await loginDemoStudent()
          : await loginDemoTeacher();
      onNotify(
        `Signed in as ${user.name}`,
        "Demo mode account — pre-verified for evaluation.",
        "info"
      );
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Demo login unavailable."
      );
    } finally {
      setDemoLoading(null);
    }
  };

  return (
    <div className="min-h-screen bg-canvas text-ink transition-colors">
      {/* Top utility bar */}
      <header className="border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand text-white shadow-sm">
              <Mic className="h-4 w-4" />
            </div>
            <div>
              <span className="text-base font-bold tracking-tight">
                HelperAI
              </span>
              <p className="hidden text-xs text-ink-muted sm:block">
                Ask without fear. Learn without limits.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onOpenSystemStatus}
              className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health?.ok
                    ? "bg-status-success"
                    : healthError
                    ? "bg-status-danger"
                    : "bg-status-warning"
                }`}
              />
              <span>
                {health?.ok
                  ? "API Connected"
                  : healthError
                  ? "API Offline"
                  : "Checking..."}
              </span>
            </button>

            <button
              type="button"
              onClick={onOpenPrivacy}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-surface px-2.5 text-xs font-medium text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <Shield className="h-4 w-4" />
              <span className="hidden sm:inline">Privacy</span>
            </button>

            <button
              type="button"
              onClick={onToggleDarkMode}
              aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-surface text-ink-muted hover:bg-subtle hover:text-ink"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      {/* Main split layout */}
      <main className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:px-6 lg:grid-cols-12 lg:items-center lg:py-16">
        {/* Left: Product value proposition */}
        <div className="space-y-6 lg:col-span-6">
          <Badge tone="brand">Voice-First Classroom Assistant</Badge>
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
            Ask without fear.{" "}
            <span className="text-brand">Learn without limits.</span>
          </h1>
          <p className="text-base leading-relaxed text-ink-muted">
            HelperAI gives students a private space to speak doubts naturally,
            clarify what they mean, and send clear, structured questions to
            teachers—anonymously whenever needed.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
              <div className="mb-2 flex h-8 w-8 items-center justify-center rounded-lg bg-brand-soft text-brand">
                <Mic className="h-4 w-4" />
              </div>
              <h2 className="text-sm font-semibold">Voice-First + Text Fallback</h2>
              <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                Speak naturally in your preferred language or type whenever a
                mic isn&apos;t convenient.
              </p>
            </div>
            <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
              <div className="mb-2 flex h-8 w-8 items-center justify-center rounded-lg bg-brand-soft text-brand">
                <Sparkles className="h-4 w-4" />
              </div>
              <h2 className="text-sm font-semibold">Student-Controlled Review</h2>
              <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                Review and edit your structured question before your teacher
                sees it—and choose anonymity anytime.
              </p>
            </div>
          </div>

          <p className="text-xs text-ink-muted">
            Audio recordings are deleted immediately after transcription.{" "}
            <button
              type="button"
              onClick={onOpenPrivacy}
              className="font-medium text-brand hover:underline"
            >
              Read privacy &amp; AI disclosure
            </button>
          </p>
        </div>

        {/* Right: Auth Card */}
        <div className="lg:col-span-6">
          <Card className="mx-auto max-w-md">
            <div className="mb-5 flex rounded-xl border border-border bg-subtle p-1">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setFormError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-sm font-medium transition-colors ${
                  mode === "login"
                    ? "bg-surface text-ink shadow-sm"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setFormError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-sm font-medium transition-colors ${
                  mode === "register"
                    ? "bg-surface text-ink shadow-sm"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Create Account
              </button>
            </div>

            {formError && (
              <div
                role="alert"
                className="mb-4 rounded-xl border border-status-danger/30 bg-status-danger/10 px-3.5 py-2.5 text-xs font-medium text-status-danger"
              >
                {formError}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === "register" && (
                <>
                  <Input
                    label="Full name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g., Ananya Rao"
                    required
                    minLength={2}
                  />

                  <div>
                    <span className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-ink-muted">
                      I am a
                    </span>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => setRole("student")}
                        className={`flex items-center justify-center gap-2 rounded-xl border px-3 py-2.5 text-sm font-medium transition-colors ${
                          role === "student"
                            ? "border-brand bg-brand-soft text-brand"
                            : "border-border bg-surface text-ink-muted hover:text-ink"
                        }`}
                      >
                        <GraduationCap className="h-4 w-4" />
                        <span>Student</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setRole("teacher")}
                        className={`flex items-center justify-center gap-2 rounded-xl border px-3 py-2.5 text-sm font-medium transition-colors ${
                          role === "teacher"
                            ? "border-brand bg-brand-soft text-brand"
                            : "border-border bg-surface text-ink-muted hover:text-ink"
                        }`}
                      >
                        <UserCheck className="h-4 w-4" />
                        <span>Teacher</span>
                      </button>
                    </div>
                  </div>
                </>
              )}

              <Input
                label="Email address"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@school.edu"
                required
              />

              <Input
                label="Password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={
                  mode === "register" ? "Minimum 8 characters" : "Enter password"
                }
                required
                minLength={mode === "register" ? 8 : 1}
              />

              {mode === "register" && (
                <div>
                  <Select
                    label="Preferred voice language"
                    value={preferredLanguage}
                    onChange={(e) => setPreferredLanguage(e.target.value)}
                  >
                    <option value="en">English</option>
                    <option value="te">Telugu (తెలుగు)</option>
                  </Select>
                  <p className="mt-1 text-[11px] text-ink-soft">
                    English &amp; Telugu are priority test languages (benchmarked in Stage 4).
                  </p>
                </div>
              )}

              <Button
                type="submit"
                variant="primary"
                className="w-full"
                loading={submitting}
                disabled={Boolean(healthError)}
              >
                {mode === "login" ? "Sign In" : "Create Account"}
              </Button>
            </form>

            {demoAllowed && (
              <div className="mt-6 border-t border-border pt-5">
                <div className="mb-3 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                    Instant Demo Access
                  </span>
                  <Badge tone="neutral">Demo Mode</Badge>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    loading={demoLoading === "student"}
                    disabled={demoLoading !== null || Boolean(healthError)}
                    onClick={() => void handleDemo("student")}
                  >
                    <GraduationCap className="h-4 w-4" />
                    Demo Student
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    loading={demoLoading === "teacher"}
                    disabled={demoLoading !== null || Boolean(healthError)}
                    onClick={() => void handleDemo("teacher")}
                  >
                    <UserCheck className="h-4 w-4" />
                    Demo Teacher
                  </Button>
                </div>
              </div>
            )}
          </Card>
        </div>
      </main>
    </div>
  );
}
