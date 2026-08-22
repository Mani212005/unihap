import { ScrollReveal } from "@/components/common/scroll-reveal";
import { AccountStatus } from "@/components/settings/account-status";
import { ColumnVisibilityPanel } from "@/components/settings/column-visibility-panel";
import { CuratorNameForm } from "@/components/settings/curator-name-form";
import { PageSizePreference } from "@/components/settings/page-size-preference";
import { SystemSettingsTabs } from "@/components/settings/system-settings-tabs";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";

export function SettingsView() {
  return (
    <div>
      <div className="mb-8">
        <h1 className="text-[28px] font-bold text-text-primary">Settings</h1>
        <p className="mt-1 text-sm text-text-muted">Curator preferences for this browser.</p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ScrollReveal>
          <Card>
            <CardHeader>
              <CardTitle>Account</CardTitle>
            </CardHeader>
            <AccountStatus />
          </Card>
        </ScrollReveal>

        <ScrollReveal delay={0.05}>
          <Card>
            <CardHeader>
              <CardTitle>Profile</CardTitle>
            </CardHeader>
            <CuratorNameForm />
          </Card>
        </ScrollReveal>

        <ScrollReveal delay={0.1}>
          <Card>
            <CardHeader>
              <CardTitle>Catalog Defaults</CardTitle>
            </CardHeader>
            <PageSizePreference />
          </Card>
        </ScrollReveal>

        <ScrollReveal delay={0.15}>
          <Card>
            <CardHeader>
              <CardTitle>Display</CardTitle>
            </CardHeader>
            <ColumnVisibilityPanel />
          </Card>
        </ScrollReveal>
      </div>

      <div className="mt-10">
        <h2 className="text-lg font-bold text-text-primary">System Configuration &amp; 10x Scale Engine</h2>
        <p className="mt-1 text-sm text-text-muted">
          Quality gating thresholds, LLM configuration, throughput benchmarking, and export tooling.
        </p>
      </div>

      <ScrollReveal delay={0.1} className="mt-4">
        <Card>
          <SystemSettingsTabs />
        </Card>
      </ScrollReveal>
    </div>
  );
}
