export type BackendStatus = "auto-approved" | "needs-review" | "rejected" | "abstained" | "pending";

export type CatalogFilterStatus = "all" | "auto-approved" | "needs-review" | "rejected";

export interface EvidenceSpanOut {
  source_url: string;
  exact_text_span: string;
  retrieval_method: string;
  confidence_score: number;
}

export interface AttributeOut {
  name: string;
  raw_value: string | null;
  normalized_value: string | null;
  uom: string | null;
  in_lov: boolean;
  status: BackendStatus;
  confidence: number;
  evidence: EvidenceSpanOut | null;
}

export interface DescriptionSetOut {
  invoice_caps: string;
  mobile: string;
  short_title: string;
  long_desc: string;
  retail_bullet_points: string[];
}

export interface ProductSummary {
  id: string;
  sku: string;
  mpn: string;
  name: string;
  brand: string;
  manufacturer: string;
  classpath: string;
  department: string;
  category_class: string;
  fine_category: string;
  confidence: number;
  status: BackendStatus;
  evidence_count: number;
  attribute_count: number;
  manufacturer_domain: string | null;
  spec_source_url: string | null;
  manufacturer_confidence: number;
  lov_conformance_pct: number;
  provenance_coverage_pct: number;
  image_count: number;
  spec_sheet_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProductDetail extends ProductSummary {
  attributes: AttributeOut[];
  descriptions: DescriptionSetOut;
  audit_trail: string[];
  approved_by: string | null;
  approval_notes: string | null;
}

export interface ProductPage {
  items: ProductSummary[];
  total: number;
  page: number;
  limit: number;
  has_next: boolean;
}

export interface TrendPoint {
  date: string;
  auto_approved_pct: number;
  total: number;
}

export interface MetricsResponse {
  total_products: number;
  auto_approved_count: number;
  auto_approved_pct: number;
  needs_review_count: number;
  needs_review_pct: number;
  rejected_count: number;
  rejected_pct: number;
  avg_confidence: number;
  avg_lov_conformance_pct: number;
  avg_provenance_coverage_pct: number;
  last_updated: string | null;
  trend: TrendPoint[];
}

export interface ApprovalRequest {
  curator: string;
  notes?: string;
}

export interface BulkActionRequest {
  product_ids: string[];
  action: "approve" | "reject";
  curator?: string;
  notes?: string;
}

export interface BulkActionResult {
  success_count: number;
  failed_count: number;
  results: ProductSummary[];
}

export interface ListProductsParams {
  page: number;
  limit: number;
  status?: CatalogFilterStatus;
  search?: string;
  sort?: string;
}

export interface AttributeCorrectionRequest {
  attribute: string;
  value: string;
  curator: string;
  notes?: string;
}

export interface DeliveryPreviewResponse {
  columns: string[];
  rows: Record<string, string>[];
  total: number;
  page: number;
  limit: number;
  has_next: boolean;
}

// --- Catalog source control (Data Source panel + pipeline re-run) -------------------

export interface CatalogSourceInfo {
  loaded: boolean;
  filename: string | null;
  is_bundled_sample: boolean;
  loaded_at: string | null;
  is_processing: boolean;
  processing_completed: number;
  processing_total: number;
  processing_failed: boolean;
  processing_error: string | null;
  total_processed: number;
  auto_approved_count: number;
  needs_review_count: number;
  rejected_count: number;
  execution_time_seconds: number;
}

// --- Taxonomy Admin --------------------------------------------------------------------

export interface TaxonomyAttributeEntry {
  label: string;
  values: string[];
  uom: string | null;
}

export interface TaxonomyCategoryEntry {
  classpath: string;
  attributes: TaxonomyAttributeEntry[];
}

export interface TaxonomyListResponse {
  categories: TaxonomyCategoryEntry[];
  total_categories: number;
  total_attributes: number;
  is_customized: boolean;
}

export interface TaxonomyAttributeInput {
  label: string;
  values: string[];
  uom?: string;
}

export interface TaxonomyCategoryInput {
  classpath: string;
  attributes: TaxonomyAttributeInput[];
}

// --- Knowledge Graph Visualizer ------------------------------------------------------

export interface TaxonomyAttributeOut {
  name: string;
  allowed_values: string[];
}

export interface TaxonomySchemaOut {
  classpath: string;
  attributes: TaxonomyAttributeOut[];
  cypher_snippet: string;
}

export interface KnowledgeGraphSchemasResponse {
  schemas: TaxonomySchemaOut[];
}

// --- Ground Truth Benchmark -----------------------------------------------------------

export interface GroundTruthBenchmarkResponse {
  ground_truth_total_rows: number;
  matched_evaluated_rows: number;
  manufacturer_accuracy_pct: number;
  department_accuracy_pct: number;
  class_accuracy_pct: number;
  fine_category_accuracy_pct: number;
  invoice_desc_compliance_pct: number;
  mobile_desc_compliance_pct: number;
  spec_url_coverage_pct: number;
}

// --- System Settings & 10x Scale Engine ------------------------------------------------

export interface SystemConfigResponse {
  auto_approve_threshold_pct: number;
  needs_review_threshold_pct: number;
  groq_primary_model: string;
  groq_fallback_models: string[];
  extraction_temperature: number;
  json_schema_mode_enforced: boolean;
  groq_api_key_configured: boolean;
  blocked_domains: string[];
  thresholds_are_configurable: boolean;
}

export interface ScaleBenchmarkRequest {
  workers: number;
}

export interface ScaleBenchmarkResponse {
  sample_size_skus: number;
  avg_latency_seconds: number;
  throughput_skus_per_sec: number;
  throughput_skus_per_hour: number;
  extrapolated_monthly_capacity: number;
  unilog_baseline_monthly: number;
  unilog_target_5x_monthly: number;
  unihap_target_10x_monthly: number;
  scale_multiple_vs_unilog_baseline: string;
  scale_multiple_vs_unilog_target: string;
  meets_10x_goal: boolean;
  records_processed: number;
}

export interface SchemaOrgPreviewResponse {
  mpn: string;
  jsonld: Record<string, unknown>;
}

// --- Live Sheets/Excel/Webhook Sync ---------------------------------------------------

export interface SyncApiKeyResponse {
  api_key: string;
}

export interface SyncSnippetsResponse {
  api_key: string;
  google_apps_script: string;
  excel_power_query: string;
}

export interface WebhookPushResponse {
  status_code: number;
  success: boolean;
  response_text: string;
}

// --- Omnichannel Content Syndication --------------------------------------------------

export type SyndicationChannel = "amazon" | "quick_commerce" | "b2b_industrial" | "d2c_shopify";

export interface AmazonPayload {
  channel: string;
  item_sku: string;
  external_product_id: string;
  external_product_id_type: string;
  item_name: string;
  brand_name: string;
  bullet_points: string[];
  technical_specifications: Record<string, string>;
  generic_keywords: string;
  main_image_url: string | null;
}

export interface QuickCommercePayload {
  channel: string;
  sku_id: string;
  mpn: string;
  display_title: string;
  brand: string;
  pack_size_badge: string;
  key_highlights: string[];
  delivery_sla_tier: string;
  shelf_life_or_storage: string;
  thumbnail_url: string | null;
}

export interface B2BIndustrialPayload {
  channel: string;
  supplier_row_id: string;
  manufacturer_part_number: string;
  canonical_manufacturer: string;
  canonical_brand: string;
  classification_path: string;
  invoice_caps_desc: string;
  technical_attribute_triplets: Array<{
    attribute_name: string;
    normalized_value: string;
    uom: string;
    in_lov: boolean;
  }>;
  unspsc_code: string | null;
  official_spec_source: string | null;
  cad_drawing_url: string | null;
  sds_sheet_url: string | null;
  compliance_standards: string[];
}

export interface D2CShopifyPayload {
  channel: string;
  handle: string;
  title: string;
  seo_title: string;
  seo_meta_description: string;
  body_html: string;
  vendor: string;
  product_type: string;
  tags: string[];
  schema_org_jsonld: Record<string, unknown>;
}

export interface AllChannelsPayload {
  mpn: string;
  canonical_manufacturer: string;
  amazon: AmazonPayload;
  quick_commerce: QuickCommercePayload;
  b2b_industrial: B2BIndustrialPayload;
  d2c_shopify: D2CShopifyPayload;
}
