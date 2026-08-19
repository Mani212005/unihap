import { ScrollReveal } from "@/components/common/scroll-reveal";
import { CuratorNameForm } from "@/components/settings/curator-name-form";
import { PageSizePreference } from "@/components/settings/page-size-preference";
import { ScaleEnginePanel } from "@/components/settings/scale-engine-panel";
import { SchemaOrgPanel } from "@/components/settings/schema-org-panel";
import { SyncPanel } from "@/components/settings/sync-panel";
import { ThresholdsPanel } from "@/components/settings/thresholds-panel";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Tab, TabList, TabPanel, Tabs } from "@/components/ui/tabs";

export function SettingsView() {
  return (
    <div>
      <div className="mb-8">
        <h1 className="text-[28px] font-bold text-text-primary">Settings</h1>
        <p className="mt-1 text-sm text-text-muted">Curator preferences for this browser.</p>
      </div>

      <div className="flex max-w-lg flex-col gap-6">
        <ScrollReveal>
          <Card>
            <CardHeader>
              <CardTitle>Profile</CardTitle>
            </CardHeader>
            <CuratorNameForm />
          </Card>
        </ScrollReveal>

        <ScrollReveal delay={0.05}>
          <Card>
            <CardHeader>
              <CardTitle>Catalog Defaults</CardTitle>
            </CardHeader>
            <PageSizePreference />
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
          <Tabs defaultTabId="thresholds">
            <TabList label="System settings sections">
              <Tab id="thresholds">Thresholds &amp; LLM</Tab>
              <Tab id="scale">Scale Engine</Tab>
              <Tab id="schema-org">Schema.org Export</Tab>
              <Tab id="sync">Sheets &amp; Webhook Sync</Tab>
            </TabList>
            <TabPanel id="thresholds">
              <ThresholdsPanel />
            </TabPanel>
            <TabPanel id="scale">
              <ScaleEnginePanel />
            </TabPanel>
            <TabPanel id="schema-org">
              <SchemaOrgPanel />
            </TabPanel>
            <TabPanel id="sync">
              <SyncPanel />
            </TabPanel>
          </Tabs>
        </Card>
      </ScrollReveal>
    </div>
  );
}
