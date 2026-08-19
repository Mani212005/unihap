"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";

interface CodeBlockProps {
  code: string;
  label?: string;
  className?: string;
  maxHeight?: string;
}

export function CodeBlock({ code, label, className, maxHeight = "24rem" }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className={cn("relative rounded-lg border border-border bg-bg-subtle", className)}>
      <div className="flex items-center justify-between border-b border-border px-3.5 py-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-text-muted">{label ?? "Code"}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold text-text-muted transition-colors hover:bg-bg hover:text-brand-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40"
        >
          {copied ? <Check size={13} className="text-status-approved-text" /> : <Copy size={13} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-auto p-3.5 font-mono text-xs leading-relaxed text-text-primary" style={{ maxHeight }}>
        <code>{code}</code>
      </pre>
    </div>
  );
}
