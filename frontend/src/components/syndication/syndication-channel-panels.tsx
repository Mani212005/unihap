import { CodeBlock } from "@/components/common/code-block";
import { Badge } from "@/components/ui/badge";
import type {
  AmazonPayload,
  B2BIndustrialPayload,
  D2CShopifyPayload,
  QuickCommercePayload,
} from "@/types";

export function AmazonChannelPanel({ data }: { data: AmazonPayload }) {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Item Title</p>
        <p className="mt-1 text-base font-semibold text-text-primary">{data.item_name}</p>
        <p className="mt-1 text-xs text-text-muted">
          Brand: <span className="font-mono text-text-primary">{data.brand_name}</span> · SKU:{" "}
          <span className="font-mono text-text-primary">{data.item_sku}</span> · MPN:{" "}
          <span className="font-mono text-text-primary">{data.external_product_id}</span>
        </p>
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">5 Key Feature Bullet Points</p>
        <ul className="flex flex-col gap-2">
          {data.bullet_points.map((b, i) => (
            <li key={i} className="flex items-start gap-2 text-sm text-text-primary">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-brand" />
              {b}
            </li>
          ))}
        </ul>
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">Technical Details</p>
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-sm">
            <tbody>
              {Object.entries(data.technical_specifications).map(([k, v]) => (
                <tr key={k} className="border-b border-border last:border-0">
                  <td className="w-1/3 bg-bg-subtle px-3 py-2 font-medium text-text-muted">{k}</td>
                  <td className="px-3 py-2 text-text-primary">{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <p className="text-xs text-text-faint">
        <span className="font-semibold text-text-muted">Backend Search Terms:</span> {data.generic_keywords}
      </p>
    </div>
  );
}

export function QuickCommerceChannelPanel({ data }: { data: QuickCommercePayload }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row">
      <div className="flex-1">
        <h3 className="text-lg font-semibold text-text-primary">{data.display_title}</h3>
        <p className="mt-1 text-xs text-text-muted">
          Brand: <span className="font-mono text-text-primary">{data.brand}</span> · Pack Size:{" "}
          <span className="font-mono text-text-primary">{data.pack_size_badge}</span>
        </p>
        <Badge tone="approved" className="mt-2">
          {data.delivery_sla_tier}
        </Badge>
        <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-text-muted">Highlights</p>
        <ul className="mt-2 flex flex-col gap-1.5">
          {data.key_highlights.map((h, i) => (
            <li key={i} className="text-sm text-text-primary">
              • {h}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-text-faint">{data.shelf_life_or_storage}</p>
      </div>
      {data.thumbnail_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={data.thumbnail_url}
          alt="Verified product asset"
          className="h-44 w-44 rounded-lg border border-border object-cover"
          onError={(e) => {
            e.currentTarget.style.display = "none";
          }}
        />
      )}
    </div>
  );
}

export function B2BIndustrialChannelPanel({ data }: { data: B2BIndustrialPayload }) {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className="text-sm text-text-primary">
          <span className="font-semibold">UNSPSC Code:</span>{" "}
          <span className="font-mono">{data.unspsc_code ?? "Unknown - not verified upstream"}</span>
        </p>
        <p className="mt-1 text-sm text-text-primary">
          <span className="font-semibold">Invoice CAPS:</span>{" "}
          <span className="font-mono">{data.invoice_caps_desc}</span>
        </p>
        <p className="mt-1 text-sm text-text-primary">
          <span className="font-semibold">Classpath:</span> {data.classification_path}
        </p>
      </div>

      <div className="flex flex-wrap gap-3 text-xs">
        {data.cad_drawing_url ? (
          <a href={data.cad_drawing_url} target="_blank" rel="noopener noreferrer" className="text-brand-text hover:underline">
            CAD Drawing ↗
          </a>
        ) : (
          <span className="text-text-faint">CAD Drawing - not verified</span>
        )}
        {data.sds_sheet_url ? (
          <a href={data.sds_sheet_url} target="_blank" rel="noopener noreferrer" className="text-brand-text hover:underline">
            Safety Data Sheet (SDS) ↗
          </a>
        ) : (
          <span className="text-text-faint">Safety Data Sheet (SDS) - not verified</span>
        )}
      </div>

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">
          252-Column Technical Triplets
        </p>
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-bg-subtle text-left text-xs font-semibold uppercase tracking-wide text-text-muted">
                <th className="px-3 py-2">Attribute</th>
                <th className="px-3 py-2">Value</th>
                <th className="px-3 py-2">UOM</th>
                <th className="px-3 py-2">In LOV</th>
              </tr>
            </thead>
            <tbody>
              {data.technical_attribute_triplets.map((t) => (
                <tr key={t.attribute_name} className="border-b border-border last:border-0">
                  <td className="px-3 py-2 text-text-primary">{t.attribute_name}</td>
                  <td className="px-3 py-2 text-text-primary">{t.normalized_value}</td>
                  <td className="px-3 py-2 text-text-muted">{t.uom}</td>
                  <td className="px-3 py-2">{t.in_lov ? "✅" : "⚠️"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function D2CShopifyChannelPanel({ data }: { data: D2CShopifyPayload }) {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">SEO Title</p>
        <p className="mt-1 text-sm text-text-primary">{data.seo_title}</p>
      </div>
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">SEO Meta Description</p>
        <p className="mt-1 text-sm text-text-primary">{data.seo_meta_description}</p>
      </div>
      <p className="text-xs text-text-muted">
        Product Type: <span className="font-mono text-text-primary">{data.product_type}</span> · Handle:{" "}
        <span className="font-mono text-text-primary">{data.handle}</span>
      </p>
      <div className="flex flex-wrap gap-1.5">
        {data.tags.map((t) => (
          <Badge key={t} tone="neutral">
            {t}
          </Badge>
        ))}
      </div>
      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-muted">Rich HTML Description</p>
        <CodeBlock code={data.body_html} label="html" />
      </div>
    </div>
  );
}
