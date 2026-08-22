import { ProcessingStatusBanner } from "@/components/common/processing-status-banner";
import { SkipLink } from "@/components/common/skip-link";
import { AuthGate } from "@/components/layout/auth-gate";
import { Footer } from "@/components/layout/footer";
import { Sidebar } from "@/components/layout/sidebar";

export function PageShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-bg md:flex-row">
      <SkipLink />
      <AuthGate>
        <Sidebar />
        <div className="flex min-h-screen flex-1 flex-col">
          <main id="main-content" className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">
            <ProcessingStatusBanner />
            {children}
          </main>
          <Footer />
        </div>
      </AuthGate>
    </div>
  );
}
