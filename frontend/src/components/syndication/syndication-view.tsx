"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { ErrorState } from "@/components/common/error-state";
import { NoCatalogEmptyState } from "@/components/common/no-catalog-empty-state";
import { ScrollReveal } from "@/components/common/scroll-reveal";
import {
  AmazonChannelPanel,
  B2BIndustrialChannelPanel,
  D2CShopifyChannelPanel,
  QuickCommerceChannelPanel,
} from "@/components/syndication/syndication-channel-panels";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tab, TabList, TabPanel, Tabs } from "@/components/ui/tabs";
import { useProductsQuery } from "@/hooks/use-products";
import { useAllChannelsQuery } from "@/hooks/use-syndication";
import { downloadBlob } from "@/lib/api";

export function SyndicationView() {
  const products = useProductsQuery({ page: 1, limit: 100, sort: "confidence_desc" });
  const [productId, setProductId] = useState<string | null>(null);
  const activeId = productId ?? products.data?.items[0]?.id ?? null;
  const channels = useAllChannelsQuery(activeId);

  function handleDownload() {
    if (!channels.data) return;
    const blob = new Blob([JSON.stringify(channels.data, null, 2)], { type: "application/json" });
    downloadBlob(blob, `syndication_${channels.data.mpn}.json`);
  }

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-[32px] font-bold text-text-primary">Omnichannel Syndication</h1>
        <p className="mt-1 text-sm text-text-muted">
          Adapts 12-layer enriched product data into channel-tailored specs for Amazon, Quick Commerce, B2B
          Industrial, and Shopify D2C.
        </p>
      </div>

      {products.isError ? (
        <ErrorState
          title="Can't reach the UniHAP API"
          description="Start the backend so there are products to syndicate."
          hint="uv run unihap api"
        />
      ) : products.isLoading || !products.data ? (
        <Skeleton className="h-96 w-full" />
      ) : products.data.total === 0 ? (
        <NoCatalogEmptyState description="Upload a catalog to generate Amazon, Quick Commerce, B2B Industrial, and Shopify D2C syndication payloads." />
      ) : (
        <div className="flex flex-col gap-6">
          <ScrollReveal>
            <Card>
              <CardContent className="flex flex-wrap items-center justify-between gap-4 py-5">
                <div className="flex min-w-[280px] flex-1 flex-col gap-1.5">
                  <label htmlFor="syndication-product" className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                    Select Product to Syndicate
                  </label>
                  <Select id="syndication-product" value={activeId ?? ""} onChange={(e) => setProductId(e.target.value)}>
                    {products.data.items.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.mpn} - {p.manufacturer} ({p.name})
                      </option>
                    ))}
                  </Select>
                </div>
                <Button variant="outline" disabled={!channels.data} onClick={handleDownload}>
                  <Download size={15} />
                  Download Full Syndication JSON
                </Button>
              </CardContent>
            </Card>
          </ScrollReveal>

          {channels.isLoading || !channels.data ? (
            <Skeleton className="h-96 w-full" />
          ) : (
            <ScrollReveal delay={0.05}>
              <Card>
                <CardHeader>
                  <CardTitle>{channels.data.mpn}</CardTitle>
                </CardHeader>
                <CardContent className="pt-0">
                  <Tabs defaultTabId="amazon">
                    <TabList label="Syndication channels">
                      <Tab id="amazon">Amazon Marketplace (A9)</Tab>
                      <Tab id="quick_commerce">Quick Commerce</Tab>
                      <Tab id="b2b_industrial">B2B Industrial Supply</Tab>
                      <Tab id="d2c_shopify">D2C Brand Store</Tab>
                    </TabList>
                    <TabPanel id="amazon">
                      <AmazonChannelPanel data={channels.data.amazon} />
                    </TabPanel>
                    <TabPanel id="quick_commerce">
                      <QuickCommerceChannelPanel data={channels.data.quick_commerce} />
                    </TabPanel>
                    <TabPanel id="b2b_industrial">
                      <B2BIndustrialChannelPanel data={channels.data.b2b_industrial} />
                    </TabPanel>
                    <TabPanel id="d2c_shopify">
                      <D2CShopifyChannelPanel data={channels.data.d2c_shopify} />
                    </TabPanel>
                  </Tabs>
                </CardContent>
              </Card>
            </ScrollReveal>
          )}
        </div>
      )}
    </div>
  );
}
