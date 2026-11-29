import type {
  InputHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

const FIELD_BASE =
  "w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-soft transition-colors focus:border-brand focus:outline-none disabled:cursor-not-allowed disabled:opacity-60";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export function Input({
  label,
  hint,
  error,
  id,
  className = "",
  ...rest
}: InputProps) {
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-xs font-semibold text-ink">
          {label}
        </label>
      )}
      <input
        id={id}
        className={`${FIELD_BASE} ${error ? "border-status-danger" : ""} ${className}`}
        {...rest}
      />
      {error ? (
        <p className="text-xs text-status-danger">{error}</p>
      ) : (
        hint && <p className="text-xs text-ink-soft">{hint}</p>
      )}
    </div>
  );
}

export interface TextareaProps
  extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export function Textarea({
  label,
  hint,
  error,
  id,
  className = "",
  ...rest
}: TextareaProps) {
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-xs font-semibold text-ink">
          {label}
        </label>
      )}
      <textarea
        id={id}
        className={`${FIELD_BASE} min-h-[104px] resize-y ${error ? "border-status-danger" : ""} ${className}`}
        {...rest}
      />
      {error ? (
        <p className="text-xs text-status-danger">{error}</p>
      ) : (
        hint && <p className="text-xs text-ink-soft">{hint}</p>
      )}
    </div>
  );
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
}

export function Select({
  label,
  id,
  className = "",
  children,
  ...rest
}: SelectProps) {
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-xs font-semibold text-ink">
          {label}
        </label>
      )}
      <select id={id} className={`${FIELD_BASE} ${className}`} {...rest}>
        {children}
      </select>
    </div>
  );
}
