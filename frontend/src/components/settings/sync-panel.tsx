"use client";

import { KeyRound, Loader2, Send } from "lucide-react";
import { useState } from "react";
import { CodeBlock } from "@/components/common/code-block";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useGenerateSyncApiKey, usePushWebhook, useSyncSnippetsQuery } from "@/hooks/use-sync";

export function SyncPanel() {
  const snippets = useSyncSnippetsQuery();
  const generateKey = useGenerateSyncApiKey();
  const pushWebhook = usePushWebhook();
  const [webhookUrl, setWebhookUrl] = useState("");

  if (snippets.isLoading || !snippets.data) {
    return <Skeleton className="h-72 w-full" />;
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-lg border border-border bg-bg-subtle px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <KeyRound size={15} className="text-brand-text" />
            <span className="text-xs font-semibold uppercase tracking-wide text-text-muted">Active Connector API Key</span>
            <code className="rounded bg-bg px-2 py-1 font-mono text-xs text-text-primary">{snippets.data.api_key}</code>
          </div>
          <Button variant="ghost" size="sm" disabled={generateKey.isPending} onClick={() => generateKey.mutate()}>
            {generateKey.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
            Generate New Token
          </Button>
        </div>
        {generateKey.data && (
          <p className="mt-2 text-xs text-status-approved-text">
            Generated new token: <code className="font-mono">{generateKey.data.api_key}</code>. The connector snippets
            above still target the original active key shown above - use this new token in a client that authenticates
            with it directly.
          </p>
        )}
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">
          Google Sheets (Apps Script)
        </p>
        <p className="mb-2 text-xs text-text-muted">
          Extensions → Apps Script → paste this → Save. A new &ldquo;⚡ UniHAP Catalog&rdquo; menu appears in your sheet.
        </p>
        <CodeBlock code={snippets.data.google_apps_script} label="google apps script" maxHeight="14rem" />
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">
          Microsoft Excel (Power Query)
        </p>
        <p className="mb-2 text-xs text-text-muted">Data → Get Data → From Other Sources → Blank Query → Advanced Editor.</p>
        <CodeBlock code={snippets.data.excel_power_query} label="power query m-code" maxHeight="14rem" />
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">Webhook Real-Time Push</p>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            value={webhookUrl}
            onChange={(e) => setWebhookUrl(e.target.value)}
            placeholder="https://your-endpoint.example.com/webhook"
            className="min-w-[280px] flex-1"
            disabled={pushWebhook.isPending}
          />
          <Button
            variant="outline"
            disabled={pushWebhook.isPending || !webhookUrl.trim()}
            onClick={() => pushWebhook.mutate(webhookUrl.trim())}
          >
            {pushWebhook.isPending ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
            Push Live Catalog
          </Button>
        </div>
        {pushWebhook.data && (
          <p
            className={`mt-2 text-xs font-semibold ${pushWebhook.data.success ? "text-status-approved-text" : "text-status-rejected-text"}`}
          >
            {pushWebhook.data.success
              ? `Dispatch succeeded (HTTP ${pushWebhook.data.status_code}).`
              : `Dispatch failed: ${pushWebhook.data.response_text}`}
          </p>
        )}
      </div>
    </div>
  );
}
