export default function HomePage() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-24">
      <h1 className="text-3xl font-semibold tracking-tight">iajuridica</h1>
      <p className="mt-4 text-neutral-600 dark:text-neutral-400">
        Fundação técnica em pé. Fase 0 — scaffold do monorepo.
      </p>
      <p className="mt-6 text-sm text-neutral-500">
        Health check do backend: <code className="rounded bg-neutral-100 px-1.5 py-0.5 dark:bg-neutral-800">GET /api/health</code>
      </p>
    </main>
  );
}
