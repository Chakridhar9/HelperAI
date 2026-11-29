import { ShieldCheck } from "lucide-react";
import { Button } from "./Button";
import { Modal } from "./Modal";

export function PrivacyModal({
  open,
  privacyNotice,
  onClose,
}: {
  open: boolean;
  privacyNotice: string;
  onClose: () => void;
}) {
  return (
    <Modal
      open={open}
      title="Voice Privacy & AI Disclosure"
      subtitle="Transparent data handling policy"
      icon={<ShieldCheck className="h-5 w-5" />}
      onClose={onClose}
      footer={
        <Button variant="primary" onClick={onClose}>
          Understood
        </Button>
      }
    >
      <div className="space-y-3 text-sm leading-relaxed text-ink-muted">
        <p>{privacyNotice}</p>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>
            <strong className="text-ink">Audio deletion by default:</strong> Voice
            recordings are processed transiently for transcription and deleted
            immediately afterward.
          </li>
          <li>
            <strong className="text-ink">Student-selectable anonymity:</strong>{" "}
            Anonymous doubts hide your name and email from teachers while keeping
            access inside your account so you can receive replies and follow up.
          </li>
          <li>
            <strong className="text-ink">External AI minimization:</strong> Only the
            necessary audio or question text is sent to configured AI providers—never
            account credentials or personal identifiers.
          </li>
        </ul>
      </div>
    </Modal>
  );
}
