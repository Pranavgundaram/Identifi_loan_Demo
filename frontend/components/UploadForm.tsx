"use client";

import { useState } from "react";

const MAX_CHARS = 20_000;

export default function UploadForm({
  value,
  onChange,
  onSubmit,
  disabled,
}: {
  value: string;
  onChange: (text: string) => void;
  onSubmit: (text: string) => void;
  disabled: boolean;
}) {
  const [focused, setFocused] = useState(false);

  const tooLong = value.length > MAX_CHARS;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!value.trim() || tooLong) return;
        onSubmit(value.trim());
      }}
      className={`rounded-lg border bg-[var(--panel)] p-4 transition-colors duration-200 ${
        focused ? "border-[var(--accent)]" : "border-[var(--border)]"
      }`}
    >
      <label htmlFor="uploaded_text" className="text-sm font-medium">
        Applicant details
      </label>
      <textarea
        id="uploaded_text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        disabled={disabled}
        rows={6}
        placeholder="Hi, I'd like to apply for a personal loan. I'm married with 2 dependents..."
        className="mt-2 w-full rounded-md border border-[var(--border)] bg-[var(--bg-elevated)] p-3 text-sm outline-none transition-colors focus:border-[var(--accent)] disabled:opacity-50"
      />
      <div className="mt-2 flex items-center justify-between">
        <span
          className={`text-xs transition-colors ${tooLong ? "text-red-400" : "text-[var(--muted)]"}`}
        >
          {value.length.toLocaleString()} / {MAX_CHARS.toLocaleString()} characters
        </span>
        <button
          type="submit"
          disabled={disabled || !value.trim() || tooLong}
          className="rounded-md bg-[var(--accent)] px-4 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-90 hover:shadow-md disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
        >
          Run this application
        </button>
      </div>
    </form>
  );
}
