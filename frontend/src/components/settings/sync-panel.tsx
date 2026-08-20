"use client";

import { Copy, ExternalLink, KeyRound, Loader2, RefreshCw, Send } from "lucide-react";
import { useState } from "react";
import { CodeBlock } from "@/components/common/code-block";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { Button } from "@/components/ui/button";
import { Disclosure, DisclosureButton, DisclosurePanel } from "@/components/ui/disclosure";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { Skeleton } from "@/components/ui/skeleton";
import { useLocalStorageString } from "@/hooks/use-local-storage";
import { useFetchSyncScript, useGenerateSyncApiKey, usePushWebhook, useSyncTokenDisplay } from "@/hooks/use-sync";
import { SETTINGS_DEFAULTS, SETTINGS_KEYS } from "@/lib/settings";

function maskToken(last4: string) {
  return `unihap_live_${"•".repeat(12)}${last4}`;
}

export function SyncPanel() {
  const { last4, hasToken, setLast4 } = useSyncTokenDisplay();
  const [targetSheet, setTargetSheet] = useLocalStorageString(SETTINGS_KEYS.syncTargetSheet, SETTINGS_DEFAULTS.syncTargetSheet);
  const [revealedToken, setRevealedToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [connected, setConnected] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState("");

  const generateKey = useGenerateSyncApiKey();
  const fetchScript = useFetchSyncScript();
  const pushWebhook = usePushWebhook();
  const announce = useLiveAnnouncer();

  function handleGenerateToken() {
    generateKey.mutate(undefined, {
      onSuccess: (result) => {
        setLast4(result.api_key.slice(-4));
        setRevealedToken(result.api_key);
      },
    });
  }

  async function handleCopyToken() {
    if (!revealedToken) return;
    await navigator.clipboard.writeText(revealedToken);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  function handleConnect() {
    setConnected(false);
    fetchScript.mutate(undefined, {
      // The connector script needs a live token embedded to function, so its value
      // legitimately leaves the client here - but only inside the secondary "view/download
      // script" action below, never as a standalone display. This intentionally does not
      // touch the masked "Live API Token" panel above: the backend's default-key lookup
      // (used to embed a token in the script) and "Generate Token" (which always mints a
      // new one) aren't guaranteed to agree on the same key, so conflating the two here
      // would risk showing a masked value that doesn't match what's in the script.
      onSuccess: () => {
        setConnected(true);
        announce(`Connector script generated for ${targetSheet.trim() || "your sheet"}.`);
      },
    });
  }

  function downloadScript() {
    if (!fetchScript.data) return;
    const blob = new Blob([fetchScript.data.google_apps_script], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "unihap_apps_script.gs";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-lg border border-border bg-bg-subtle px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <KeyRound size={15} className="text-brand-text" />
            <span className="text-xs font-semibold uppercase tracking-wide text-text-muted">Live API Token</span>
            <code className="rounded bg-bg px-2 py-1 font-mono text-xs text-text-primary">
              {hasToken ? maskToken(last4) : "Not generated yet"}
            </code>
          </div>
          <Button variant="ghost" size="sm" disabled={generateKey.isPending} onClick={handleGenerateToken}>
            {generateKey.isPending ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
            {hasToken ? "Generate New Token" : "Generate Token"}
          </Button>
        </div>
        <p className="mt-2 text-xs text-text-faint">
          Shown in full exactly once, right after generation. After that only this masked form is kept.
        </p>
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">Google Sheets Connection</p>
        <p className="mb-3 text-xs text-text-muted">Point a sheet at the live catalog, then paste the generated script into it once.</p>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            value={targetSheet}
            onChange={(e) => setTargetSheet(e.target.value)}
            placeholder="Target sheet name or URL"
            className="min-w-[240px] flex-1"
          />
          <Button variant="primary" disabled={fetchScript.isPending} onClick={handleConnect}>
            {fetchScript.isPending ? <Loader2 size={15} className="animate-spin" /> : <ExternalLink size={15} />}
            Connect &amp; Generate Script
          </Button>
        </div>

        {connected && fetchScript.data && (
          <div className="mt-3 rounded-lg border border-status-approved/30 bg-status-approved-bg px-4 py-3">
            <p className="text-xs font-semibold text-status-approved-text">
              Script ready for {targetSheet.trim() || "your sheet"}. Extensions → Apps Script → paste → Save to finish setup.
            </p>
            <Disclosure>
              <DisclosureButton className="mt-2 text-xs font-semibold text-brand-text">View / download script</DisclosureButton>
              <DisclosurePanel className="pt-3">
                <div className="flex flex-col gap-3">
                  <CodeBlock code={fetchScript.data.google_apps_script} label="google apps script" maxHeight="14rem" />
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={downloadScript}>
                      Download .gs file
                    </Button>
                  </div>
                  <div>
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">Microsoft Excel (Power Query)</p>
                    <CodeBlock code={fetchScript.data.excel_power_query} label="power query m-code" maxHeight="10rem" />
                  </div>
                </div>
              </DisclosurePanel>
            </Disclosure>
          </div>
        )}

        {fetchScript.isPending && <Skeleton className="mt-3 h-10 w-full" />}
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

      <Modal open={revealedToken !== null} onClose={() => setRevealedToken(null)} title="New live API token">
        <p className="text-sm text-text-muted">
          This will not be shown again — copy it now. Only a masked version will be visible after you close this.
        </p>
        <div className="mt-4 flex items-center gap-2 rounded-lg border border-border bg-bg-subtle px-3 py-2.5">
          <code className="flex-1 overflow-x-auto font-mono text-sm text-text-primary">{revealedToken}</code>
          <button
            type="button"
            onClick={handleCopyToken}
            aria-label="Copy token"
            className="flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-md text-text-muted transition-colors hover:bg-bg hover:text-brand-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40"
          >
            <Copy size={15} />
          </button>
        </div>
        {copied && <p className="mt-2 text-xs font-semibold text-status-approved-text">Copied to clipboard.</p>}
        <Button className="mt-5 w-full" onClick={() => setRevealedToken(null)}>
          I&apos;ve copied it, close
        </Button>
      </Modal>
    </div>
  );
}
