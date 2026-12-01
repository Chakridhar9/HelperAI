import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, RefreshCw, Server } from "lucide-react";
import {
  AppShell,
  type StudentNavTab,
  type TeacherNavTab,
} from "./components/layout/AppShell";
import { Badge } from "./components/ui/Badge";
import { Button } from "./components/ui/Button";
import { Modal } from "./components/ui/Modal";
import { PrivacyModal } from "./components/ui/PrivacyModal";
import { CardSkeleton, ErrorState } from "./components/ui/States";
import {
  ToastViewport,
  type ToastItem,
  type ToastTone,
} from "./components/ui/Toast";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AuthPage } from "./features/auth/AuthPage";
import { StudentDashboardShell } from "./features/student/StudentDashboardShell";
import { TeacherDashboardShell } from "./features/teacher/TeacherDashboardShell";
import { fetchHealth, type HealthResponse } from "./lib/api";

function AppContent() {
  const { user, loading: authLoading, logout } = useAuth();
  const [darkMode, setDarkMode] = useState(false);
  const [studentTab, setStudentTab] = useState<StudentNavTab>("ask");
  const [teacherTab, setTeacherTab] = useState<TeacherNavTab>("queue");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [privacyOpen, setPrivacyOpen] = useState(false);
  const [statusModalOpen, setStatusModalOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [isRealtimeConnected, setIsRealtimeConnected] = useState<boolean>(false);
  const [notificationTrigger, setNotificationTrigger] = useState<number>(0);
  const [inspectDoubtId, setInspectDoubtId] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  const notify = useCallback(
    (
      title: string,
      description?: string,
      tone: ToastTone = "info"
    ) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, title, description, tone }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 4200);
    },
    []
  );

  const handleNewNotification = useCallback(() => {
    setNotificationTrigger((n) => n + 1);
  }, []);

  const loadHealth = async () => {
    setHealthLoading(true);
    setHealthError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setHealthError(
        err instanceof Error
          ? err.message
          : "Unable to connect to HelperAI backend."
      );
    } finally {
      setHealthLoading(false);
    }
  };

  useEffect(() => {
    void loadHealth();
  }, []);

  const handleLogout = () => {
    logout();
    notify("Signed out", "Your session has been cleared.", "info");
  };

  return (
    <>
      {authLoading ? (
        <div className="mx-auto max-w-2xl px-4 py-16">
          <CardSkeleton />
        </div>
      ) : !user ? (
        <AuthPage
          darkMode={darkMode}
          onToggleDarkMode={() => setDarkMode((prev) => !prev)}
          health={health}
          healthError={healthError}
          onOpenPrivacy={() => setPrivacyOpen(true)}
          onOpenSystemStatus={() => setStatusModalOpen(true)}
          onNotify={notify}
        />
      ) : (
        <AppShell
          user={user}
          onLogout={handleLogout}
          studentTab={studentTab}
          onStudentTabChange={setStudentTab}
          teacherTab={teacherTab}
          onTeacherTabChange={setTeacherTab}
          darkMode={darkMode}
          onToggleDarkMode={() => setDarkMode((prev) => !prev)}
          health={health}
          healthError={healthError}
          onOpenPrivacy={() => setPrivacyOpen(true)}
          onOpenSystemStatus={() => setStatusModalOpen(true)}
          onOpenDoubt={(doubtId) => {
            setInspectDoubtId(doubtId);
            if (user.role === "student") {
              setStudentTab("doubts");
            } else {
              setTeacherTab("queue");
            }
          }}
          isRealtimeConnected={isRealtimeConnected}
          notificationTrigger={notificationTrigger}
        >
          {healthError && (
            <div className="mb-5">
              <ErrorState
                title="Backend API offline"
                message={`${healthError} Confirm the FastAPI service on port 8000 is running.`}
                onRetry={loadHealth}
              />
            </div>
          )}

          {user.role === "student" ? (
            <StudentDashboardShell
              activeTab={studentTab}
              onTabChange={setStudentTab}
              onNotify={notify}
              onRealtimeStatusChange={setIsRealtimeConnected}
              onNewNotification={handleNewNotification}
              inspectDoubtId={inspectDoubtId}
            />
          ) : (
            <TeacherDashboardShell
              activeTab={teacherTab}
              onNotify={notify}
              onRealtimeStatusChange={setIsRealtimeConnected}
              onNewNotification={handleNewNotification}
              inspectDoubtId={inspectDoubtId}
            />
          )}
        </AppShell>
      )}

      <PrivacyModal
        open={privacyOpen}
        privacyNotice={
          health?.privacy_notice ||
          "Audio uploads are processed transiently and deleted immediately after transcription."
        }
        onClose={() => setPrivacyOpen(false)}
      />

      <Modal
        open={statusModalOpen}
        onClose={() => setStatusModalOpen(false)}
        title="Backend & Provider Runtime Status"
        subtitle="Live response from GET /api/v1/health"
        icon={<Server className="h-5 w-5" />}
        footer={
          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={loadHealth}
              loading={healthLoading}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            <Button
              variant="primary"
              onClick={() => setStatusModalOpen(false)}
            >
              Close
            </Button>
          </div>
        }
      >
        {healthError ? (
          <ErrorState message={healthError} onRetry={loadHealth} />
        ) : health ? (
          <div className="space-y-2.5 text-xs sm:text-sm">
            <div className="flex items-center justify-between rounded-xl bg-subtle p-3">
              <span className="text-ink-muted">API &amp; Database</span>
              <Badge tone={health.ok ? "success" : "danger"}>
                <CheckCircle2 className="h-3.5 w-3.5" />
                {health.status} ({health.database.dialect})
              </Badge>
            </div>
            <div className="flex items-center justify-between rounded-xl bg-subtle p-3">
              <span className="text-ink-muted">Speech-to-Text</span>
              <span className="font-mono text-xs text-ink">
                {health.capabilities.voice_stt}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-xl bg-subtle p-3">
              <span className="text-ink-muted">AI Structuring</span>
              <span className="font-mono text-xs text-ink">
                {health.capabilities.ai_structuring}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-xl bg-subtle p-3">
              <span className="text-ink-muted">Telugu / Code-Mixing</span>
              <span className="font-mono text-xs text-ink">
                {health.capabilities.multilingual_telugu_english}
              </span>
            </div>
          </div>
        ) : (
          <p className="text-sm text-ink-muted">Checking backend status...</p>
        )}
      </Modal>

      <ToastViewport
        toasts={toasts}
        onDismiss={(id) =>
          setToasts((prev) => prev.filter((item) => item.id !== id))
        }
      />
    </>
  );
}

export function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}

export default App;
