export function Footer() {
  return (
    <footer className="border-t border-border">
      <div className="mx-auto max-w-6xl px-6 py-8 text-sm text-text-muted">
        <p>© {new Date().getFullYear()} UniHAP.</p>
      </div>
    </footer>
  );
}
