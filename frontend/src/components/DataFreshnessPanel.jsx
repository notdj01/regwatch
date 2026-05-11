function toneForStatus(status = "") {
  const normalized = status.toLowerCase();
  if (normalized.includes("stale") || normalized.includes("cached") || normalized.includes("timeout")) {
    return "border-amber-200 bg-amber-50 text-amber-800";
  }
  if (normalized.includes("failed") || normalized.includes("http_") || normalized.includes("parse")) {
    return "border-red-200 bg-red-50 text-red-800";
  }
  return "border-emerald-200 bg-emerald-50 text-emerald-800";
}

export default function DataFreshnessPanel({ freshness = {} }) {
  const entries = Object.entries(freshness);

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm font-medium text-slate-500">Data freshness</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {entries.length ? (
          entries.map(([source, status]) => (
            <div key={source} className={`rounded-md border px-3 py-2 text-sm ${toneForStatus(status)}`}>
              <div className="font-semibold">{source}</div>
              <div className="mt-1 break-words text-xs">{status}</div>
            </div>
          ))
        ) : (
          <p className="text-sm text-slate-500">No source status yet.</p>
        )}
      </div>
    </section>
  );
}
