"use client";

import { ScaleEnginePanel } from "@/components/settings/scale-engine-panel";
import { SchemaOrgPanel } from "@/components/settings/schema-org-panel";
import { SyncPanel } from "@/components/settings/sync-panel";
import { ThresholdsPanel } from "@/components/settings/thresholds-panel";
import { Tab, TabList, TabPanel, Tabs } from "@/components/ui/tabs";
import { useRole } from "@/hooks/use-role";

export function SystemSettingsTabs() {
  const { isAdmin } = useRole();

  return (
    <Tabs key={isAdmin ? "admin" : "normal"} defaultTabId="thresholds">
      <TabList label="System settings sections">
        <Tab id="thresholds">Thresholds &amp; LLM</Tab>
        <Tab id="scale">Scale Engine</Tab>
        <Tab id="schema-org">Schema.org Export</Tab>
        {isAdmin && <Tab id="sync">Sheets &amp; Webhook Sync</Tab>}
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
      {isAdmin && (
        <TabPanel id="sync">
          <SyncPanel />
        </TabPanel>
      )}
    </Tabs>
  );
}
