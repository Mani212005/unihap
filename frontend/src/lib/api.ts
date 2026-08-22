import type {
  AllChannelsPayload,
  AmazonPayload,
  ApprovalRequest,
  AttributeCorrectionRequest,
  B2BIndustrialPayload,
  BulkActionRequest,
  BulkActionResult,
  CatalogSourceInfo,
  D2CShopifyPayload,
  DeliveryPreviewResponse,
  GroundTruthBenchmarkResponse,
  KnowledgeGraphSchemasResponse,
  ListProductsParams,
  MetricsResponse,
  ProductDetail,
  ProductPage,
  ProductSummary,
  QuickCommercePayload,
  ScaleBenchmarkRequest,
  ScaleBenchmarkResponse,
  SchemaOrgPreviewResponse,
  SyncApiKeyResponse,
  SyncSnippetsResponse,
  SyndicationChannel,
  SystemConfigResponse,
  TaxonomyCategoryInput,
  TaxonomyListResponse,
  WebhookPushResponse,
} from "@/types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    const body = await response.text().catch(() => "");
    throw new ApiError(body || response.statusText, response.status);
  }

  return response.json() as Promise<T>;
}

async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, { method: "POST", body: formData });
  if (!response.ok) {
    const body = await response.text().catch(() => "");
    throw new ApiError(body || response.statusText, response.status);
  }
  return response.json() as Promise<T>;
}

async function apiFetchBlob(path: string): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}${path}`);
  if (!response.ok) {
    const body = await response.text().catch(() => "");
    throw new ApiError(body || response.statusText, response.status);
  }
  return response.blob();
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

export const api = {
  listProducts(params: ListProductsParams): Promise<ProductPage> {
    const query = buildQuery({
      page: params.page,
      limit: params.limit,
      status: params.status && params.status !== "all" ? params.status : undefined,
      search: params.search || undefined,
      sort: params.sort,
    });
    return apiFetch<ProductPage>(`/api/v1/products${query}`);
  },

  getProduct(id: string): Promise<ProductDetail> {
    return apiFetch<ProductDetail>(`/api/v1/products/${encodeURIComponent(id)}`);
  },

  approveProduct(id: string, body: ApprovalRequest): Promise<ProductSummary> {
    return apiFetch<ProductSummary>(`/api/v1/products/${encodeURIComponent(id)}/approve`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  rejectProduct(id: string, body: ApprovalRequest): Promise<ProductSummary> {
    return apiFetch<ProductSummary>(`/api/v1/products/${encodeURIComponent(id)}/reject`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  bulkAction(body: BulkActionRequest): Promise<BulkActionResult> {
    return apiFetch<BulkActionResult>("/api/v1/products/bulk-action", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  getMetrics(): Promise<MetricsResponse> {
    return apiFetch<MetricsResponse>("/api/v1/metrics");
  },

  correctAttribute(id: string, body: AttributeCorrectionRequest): Promise<ProductDetail> {
    return apiFetch<ProductDetail>(`/api/v1/products/${encodeURIComponent(id)}/correct`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  // --- Catalog source control ---------------------------------------------------------

  getCatalogSource(): Promise<CatalogSourceInfo> {
    return apiFetch<CatalogSourceInfo>("/api/v1/catalog/source");
  },

  resetCatalogToSample(): Promise<CatalogSourceInfo> {
    return apiFetch<CatalogSourceInfo>("/api/v1/catalog/reset", { method: "POST" });
  },

  uploadCatalog(file: File): Promise<CatalogSourceInfo> {
    const formData = new FormData();
    formData.append("file", file);
    return apiUpload<CatalogSourceInfo>("/api/v1/catalog/upload", formData);
  },

  clearCatalog(): Promise<CatalogSourceInfo> {
    return apiFetch<CatalogSourceInfo>("/api/v1/catalog/clear", { method: "POST" });
  },

  async downloadDeliveryCsv(): Promise<void> {
    const blob = await apiFetchBlob("/api/v1/catalog/export/csv");
    downloadBlob(blob, "unihap_252_column_delivery.csv");
  },

  getDeliveryPreview(params: { page: number; limit: number }): Promise<DeliveryPreviewResponse> {
    const query = buildQuery({ page: params.page, limit: params.limit });
    return apiFetch<DeliveryPreviewResponse>(`/api/v1/catalog/export/preview${query}`);
  },

  // --- Taxonomy Admin --------------------------------------------------------------------

  getTaxonomy(): Promise<TaxonomyListResponse> {
    return apiFetch<TaxonomyListResponse>("/api/v1/taxonomy");
  },

  addTaxonomyCategory(body: TaxonomyCategoryInput): Promise<TaxonomyListResponse> {
    return apiFetch<TaxonomyListResponse>("/api/v1/taxonomy/categories", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  uploadTaxonomy(file: File, mode: "replace" | "merge"): Promise<TaxonomyListResponse> {
    const formData = new FormData();
    formData.append("file", file);
    return apiUpload<TaxonomyListResponse>(`/api/v1/taxonomy/upload?mode=${mode}`, formData);
  },

  resetTaxonomy(): Promise<TaxonomyListResponse> {
    return apiFetch<TaxonomyListResponse>("/api/v1/taxonomy/reset", { method: "POST" });
  },

  // --- Knowledge Graph Visualizer -------------------------------------------------------

  getKnowledgeGraphSchemas(): Promise<KnowledgeGraphSchemasResponse> {
    return apiFetch<KnowledgeGraphSchemasResponse>("/api/v1/knowledge-graph/schemas");
  },

  // --- Ground Truth Benchmark -----------------------------------------------------------

  getGroundTruthBenchmark(): Promise<GroundTruthBenchmarkResponse> {
    return apiFetch<GroundTruthBenchmarkResponse>("/api/v1/benchmark/ground-truth");
  },

  // --- System Settings & 10x Scale Engine ------------------------------------------------

  getSystemConfig(): Promise<SystemConfigResponse> {
    return apiFetch<SystemConfigResponse>("/api/v1/settings/config");
  },

  runScaleBenchmark(body: ScaleBenchmarkRequest): Promise<ScaleBenchmarkResponse> {
    return apiFetch<ScaleBenchmarkResponse>("/api/v1/settings/scale-benchmark", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  getSchemaOrgPreview(): Promise<SchemaOrgPreviewResponse> {
    return apiFetch<SchemaOrgPreviewResponse>("/api/v1/settings/schema-org/preview");
  },

  async downloadSchemaOrgBatch(): Promise<void> {
    const blob = await apiFetchBlob("/api/v1/settings/schema-org/export");
    downloadBlob(blob, "unihap_schema_org_batch.json");
  },

  // --- Live Sheets/Excel/Webhook Sync ----------------------------------------------------

  getSyncApiKey(): Promise<SyncApiKeyResponse> {
    return apiFetch<SyncApiKeyResponse>("/api/v1/sync/api-key");
  },

  generateSyncApiKey(): Promise<SyncApiKeyResponse> {
    return apiFetch<SyncApiKeyResponse>("/api/v1/sync/api-key/generate", { method: "POST" });
  },

  getSyncSnippets(): Promise<SyncSnippetsResponse> {
    return apiFetch<SyncSnippetsResponse>("/api/v1/sync/snippets");
  },

  pushWebhook(webhookUrl: string): Promise<WebhookPushResponse> {
    return apiFetch<WebhookPushResponse>("/api/v1/sync/webhook", {
      method: "POST",
      body: JSON.stringify({ webhook_url: webhookUrl }),
    });
  },

  // --- Omnichannel Content Syndication ---------------------------------------------------

  getAllChannels(productId: string): Promise<AllChannelsPayload> {
    return apiFetch<AllChannelsPayload>(`/api/v1/syndication/${encodeURIComponent(productId)}`);
  },

  getChannel<T = AmazonPayload | QuickCommercePayload | B2BIndustrialPayload | D2CShopifyPayload>(
    productId: string,
    channel: SyndicationChannel,
  ): Promise<T> {
    return apiFetch<T>(`/api/v1/syndication/${encodeURIComponent(productId)}/${channel}`);
  },
};

export const productKeys = {
  all: ["products"] as const,
  list: (params: ListProductsParams) => ["products", "list", params] as const,
  detail: (id: string) => ["products", "detail", id] as const,
};

export const metricsKeys = {
  all: ["metrics"] as const,
};

export const catalogSourceKeys = {
  all: ["catalog-source"] as const,
};

export const deliveryPreviewKeys = {
  all: ["catalog", "export-preview"] as const,
  page: (params: { page: number; limit: number }) => ["catalog", "export-preview", params] as const,
};

export const taxonomyKeys = {
  all: ["taxonomy"] as const,
};

export const knowledgeGraphKeys = {
  all: ["knowledge-graph"] as const,
};

export const benchmarkKeys = {
  all: ["benchmark", "ground-truth"] as const,
};

export const systemConfigKeys = {
  all: ["settings", "config"] as const,
};

export const schemaOrgPreviewKeys = {
  all: ["settings", "schema-org-preview"] as const,
};

export const syndicationKeys = {
  all: (productId: string) => ["syndication", productId] as const,
};
