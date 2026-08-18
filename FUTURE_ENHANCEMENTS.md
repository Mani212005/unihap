# 🚀 UniHAP — Future Enhancements & Hackathon Roadmap

This document outlines upcoming feature enhancements, UI upgrades, and integration tasks for **UniHAP**. Teammates can pick up individual tasks from the sections below.

---

## 🎯 1. Modern React / Next.js Web Frontend (High Priority for Demos)
*Goal: Replace/supplement the prototype Streamlit interface with a polished, enterprise-ready web app.*

### Tasks for Teammates:
- [ ] **UI Component Library**: Build React components for catalog upload, job progress bar, and attribute cards using Tailwind CSS & Lucide icons.
- [ ] **Interactive Provenance Inspector**: A side-by-side view showing the extracted attribute next to the highlighted source text/web snippet.
- [ ] **Confidence Tier Badges**: Visual indicator tags (`Auto-Approved` [Green], `Needs Review` [Amber], `Rejected` [Red]).
- [ ] **Export Modal**: One-click export to CSV, JSON-LD, Shopify format, and Amazon A9 format.

---

## 🌐 2. Simple Hackathon Deployment (Vercel / Netlify / Render / Azure)
*Goal: Deploy UniHAP quickly without complex AWS/GCP cloud infrastructure.*

### Recommended Stack:
- **Frontend**: Deploy React app to **Vercel** or **Netlify** (Free tier, zero setup).
- **Backend API & Streamlit**: Deploy FastAPI / Python pipeline to **Render**, **Railway**, or **Azure App Service**.

### Tasks for Teammates:
- [ ] Create `render.yaml` / `vercel.json` for one-click deployment.
- [ ] Configure environment variables (`GROQ_API_KEY`, `FIRECRAWL_API_KEY`) on the hosting dashboard.
- [ ] Add CORS headers in FastAPI for local and hosted web origins.

---

## 👁️ 3. Advanced VLM Technical Drawing & Blueprint Parser (Layer 5/11)
*Goal: Extract technical specs from scanned PDF spec sheets and CAD engineering diagrams.*

### Tasks for Teammates:
- [ ] **PDF Diagram Extractor**: Automatically slice images and tables from manufacturer PDF specification sheets using `pdf2image` / `PyMuPDF`.
- [ ] **VLM Prompt Engineering**: Prompt Gemini 1.5 / LLaMA-3 Vision to extract dimensions (`Length`, `Outer Diameter`, `Voltage`, `Pin Count`) from technical blueprints into structured JSON.
- [ ] **Visual Proof Overlay**: Draw bounding boxes around the extracted numbers on the original blueprint image for user verification.

---

## 🔌 4. Enterprise Data Sync Connectors (ERP / PIM / MDM)
*Goal: Direct API sync into enterprise software systems.*

### System Explanations & Tasks:
- [ ] **SAP S/4HANA Connector (ERP)**: Build REST/OData API sync to push enriched part attributes directly into SAP Master Data.
- [ ] **Akeneo PIM Adapter (Product Info Management)**: Sync enriched descriptions, titles, and media assets straight to Akeneo e-commerce catalogs.
- [ ] **Informatica MDM Adapter (Master Data)**: Implement deduplication & data hygiene webhooks for Informatica catalog feeds.

---

## 📊 5. Industrial Benchmark Expansion (10,000 SKUs)
*Goal: Expand ground-truth evaluation suite for hackathon benchmarking.*

### Tasks for Teammates:
- [ ] Add 1,000+ benchmark rows across niche verticals: HVAC components, Electrical relays, Semiconductor ICs, and Plumbing fittings.
- [ ] Run automated accuracy evaluations (`uv run unihap eval`) and generate Markdown performance reports.
