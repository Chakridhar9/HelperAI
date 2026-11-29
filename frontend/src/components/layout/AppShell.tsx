import type { ReactNode } from "react";
import {
  Activity,
  GraduationCap,
  LayoutDashboard,
  Mic,
  Moon,
  Shield,
  Sun,
  UserCheck,
} from "lucide-react";
import type { HealthResponse } from "../../lib/api";
import { Badge } from "../ui/Badge";

export type WorkspaceRole = "student" | "teacher";
export type StudentNavTab = "ask" | "doubts" | "classrooms";
export type TeacherNavTab = "queue" | "classrooms" | "insights";

export function AppShell({
  role,
  onRoleChange,
  studentTab,
  onStudentTabChange,
  teacherTab,
  onTeacherTabChange,
  darkMode,
  onToggleDarkMode,
  health,
  healthError,
  onOpenPrivacy,
  onOpenSystemStatus,
  children,
}: {
  role: WorkspaceRole;
  onRoleChange: (role: WorkspaceRole) => void;
  studentTab: StudentNavTab;
  onStudentTabChange: (tab: StudentNavTab) => void;
  teacherTab: TeacherNavTab;
  onTeacherTabChange: (tab: TeacherNavTab) => void;
  darkMode: boolean;
  onToggleDarkMode: () => void;
  health: HealthResponse | null;
  healthError: string | null;
  onOpenPrivacy: () => void;
  onOpenSystemStatus: () => void;
  children: ReactNode;
}) {
  const navItems =
    role === "student"
      ? [
          { id: "ask" as const, label: "Ask Doubt", icon: Mic },
          { id: "doubts" as const, label: "My Doubts", icon: LayoutDashboard },
          { id: "classrooms" as const, label: "Classrooms", icon: GraduationCap },
        ]
      : [
          { id: "queue" as const, label: "Doubt Queue", icon: LayoutDashboard },
          { id: "classrooms" as const, label: "Classrooms", icon: GraduationCap },
          { id: "insights" as const, label: "Insights", icon: Activity },
        ];

  const activeTab = role === "student" ? studentTab : teacherTab;
  const handleTabSelect = (id: string) => {
    if (role === "student") {
      onStudentTabChange(id as StudentNavTab);
    } else {
      onTeacherTabChange(id as TeacherNavTab);
    }
  };

  return (
    <div className="min-h-screen bg-canvas text-ink transition-colors pb-20 md:pb-0">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-3 sm:gap-3 sm:px-6">
          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand text-white shadow-sm sm:h-9 sm:w-9">
              <Mic className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="whitespace-nowrap text-sm font-bold tracking-tight sm:text-base">
                  HelperAI
                </span>
                <span className="hidden sm:inline-flex">
                  <Badge tone="warning">Stage 2 Demo Shell</Badge>
                </span>
              </div>
              <p className="hidden truncate text-xs text-ink-muted sm:block">
                Ask without fear. Learn without limits.
              </p>
            </div>
          </div>

          {/* Role Preview Switcher (Stage 2 shell navigation; real auth arrives in Stage 3) */}
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            <div
              role="group"
              aria-label="Preview workspace role"
              className="inline-flex rounded-xl border border-border bg-subtle p-0.5 sm:p-1"
            >
              <button
                type="button"
                onClick={() => onRoleChange("student")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium transition-colors sm:px-2.5 sm:py-1.5 ${
                  role === "student"
                    ? "bg-surface text-ink shadow-sm"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                <GraduationCap className="hidden h-3.5 w-3.5 sm:block" />
                <span>Student</span>
              </button>
              <button
                type="button"
                onClick={() => onRoleChange("teacher")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium transition-colors sm:px-2.5 sm:py-1.5 ${
                  role === "teacher"
                    ? "bg-surface text-ink shadow-sm"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                <UserCheck className="hidden h-3.5 w-3.5 sm:block" />
                <span>Teacher</span>
              </button>
            </div>

            <button
              type="button"
              onClick={onOpenSystemStatus}
              title="Inspect live backend status"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-muted hover:bg-subtle hover:text-ink"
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
              <span>{health?.ok ? "API Connected" : healthError ? "API Offline" : "Checking..."}</span>
            </button>

            <button
              type="button"
              onClick={onOpenPrivacy}
              aria-label="Voice privacy and AI disclosure"
              className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-surface px-2.5 text-xs font-medium text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <Shield className="h-4 w-4" />
              <span className="hidden lg:inline">Privacy</span>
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

      {/* Honest Stage 2 Demo Notice Banner */}
      <div className="border-b border-border bg-brand-soft/60">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs sm:px-6">
          <p className="text-ink-muted">
            <strong className="font-semibold text-ink">UI Shell &amp; Design System (Stage 2):</strong>{" "}
            Sample classrooms and doubts below are clearly marked{" "}
            <span className="font-semibold text-ink">Demo Preview Data</span>. Authentication, live STT/AI, and DB persistence unlock in Stages 3–8.
          </p>
          <button
            type="button"
            onClick={onOpenSystemStatus}
            className="font-medium text-brand hover:underline sm:hidden"
          >
            {health?.ok ? "API Connected" : healthError ? "API Offline" : "Status"}
          </button>
        </div>
      </div>

      {/* Desktop + Tablet Sidebar + Main Content */}
      <div className="mx-auto flex max-w-7xl gap-6 px-4 py-6 sm:px-6">
        <aside className="hidden w-56 shrink-0 md:block">
          <nav aria-label="Primary navigation" className="sticky top-24 space-y-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleTabSelect(item.id)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-brand text-white shadow-sm"
                      : "text-ink-muted hover:bg-subtle hover:text-ink"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </aside>

        <main className="min-w-0 flex-1">{children}</main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 backdrop-blur md:hidden"
      >
        <div className="grid grid-cols-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleTabSelect(item.id)}
                className={`flex flex-col items-center justify-center gap-1 py-2.5 text-[11px] font-medium ${
                  isActive ? "text-brand" : "text-ink-muted"
                }`}
              >
                <Icon className="h-5 w-5" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
