import { useState } from "react";

const severityStyles = {
  CRITICAL: "border-red-300 bg-red-50 text-red-800",
  HIGH: "border-orange-300 bg-orange-50 text-orange-800",
  MEDIUM: "border-amber-300 bg-amber-50 text-amber-800",
  LOW: "border-sky-300 bg-sky-50 text-sky-800",
  INFO: "border-slate-300 bg-slate-50 text-slate-700",
};

export default function FlagCard({ flag, onDispute }) {
  const [expanded, setExpanded] = useState(false);
  const [reason, setReason] = useState("");
  const [disputing, setDisputing] = useState(false);
  const [message, setMessage] = useState("");

  async function submitDispute() {
    if (!reason.trim()) return;
    setDisputing(true);
    setMessage("");
    try {
      await onDispute(flag.id, reason.trim());
      setMessage("Dispute recorded.");
      setReason("");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setDisputing(false);
    }
  }

  const tone = severityStyles[flag.priority] ?? severityStyles.INFO;

  return (
    <article className="rounded-lg border border-slate-200 bg-white shadow-sm">
      <button
        type="button"
        onClick={() => setExpanded((value) => !value)}
        className="flex w-full items-start justify-between gap-4 p-4 text-left"
      >
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-md border px-2 py-0.5 text-xs font-semibold ${tone}`}>
              {flag.priority ?? "INFO"}
            </span>
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              {flag.status}
            </span>
            {flag.regulator ? <span className="text-xs text-slate-500">{flag.regulator}</span> : null}
          </div>
          <h3 className="mt-2 text-base font-semibold text-slate-900">{flag.title}</h3>
          <p className="mt-1 text-sm text-slate-600">{flag.summary}</p>
        </div>
        <span className="shrink-0 rounded-md border border-slate-300 px-2 py-1 text-xs font-medium text-slate-600">
          {expanded ? "Close" : "Open"}
        </span>
      </button>

      {expanded ? (
        <div className="border-t border-slate-200 p-4">
          <dl className="grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="font-medium text-slate-500">Rule</dt>
              <dd className="mt-1 text-slate-800">{flag.rule_reference ?? "Not specified"}</dd>
            </div>
            <div>
              <dt className="font-medium text-slate-500">Deadline</dt>
              <dd className="mt-1 text-slate-800">{flag.deadline ?? "Not estimated"}</dd>
            </div>
            <div>
              <dt className="font-medium text-slate-500">Confidence</dt>
              <dd className="mt-1 text-slate-800">
                {typeof flag.confidence === "number" ? `${Math.round(flag.confidence * 100)}%` : "Unknown"}
              </dd>
            </div>
          </dl>

          {flag.executive_summary ? (
            <section className="mt-4">
              <h4 className="text-sm font-semibold text-slate-900">Memo</h4>
              <p className="mt-1 text-sm text-slate-700">{flag.executive_summary}</p>
            </section>
          ) : null}

          {flag.remediation?.length ? (
            <section className="mt-4">
              <h4 className="text-sm font-semibold text-slate-900">Remediation checklist</h4>
              <ul className="mt-2 grid gap-2">
                {flag.remediation.map((item, index) => (
                  <li key={`${item}-${index}`} className="rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-700">
                    {item}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {flag.monitoring_note ? (
            <p className="mt-4 rounded-md bg-sky-50 px-3 py-2 text-sm text-sky-800">{flag.monitoring_note}</p>
          ) : null}

          {flag.precedent_note ? (
            <p className="mt-4 rounded-md bg-teal-50 px-3 py-2 text-sm text-teal-900">{flag.precedent_note}</p>
          ) : null}

          <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_auto]">
            <input
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="Reason for dispute"
              className="h-10 rounded-md border border-slate-300 px-3 text-sm outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100"
            />
            <button
              type="button"
              onClick={submitDispute}
              disabled={disputing || !reason.trim()}
              className="h-10 rounded-md border border-slate-300 px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:text-slate-400"
            >
              {disputing ? "Submitting" : "Dispute"}
            </button>
          </div>
          {message ? <p className="mt-2 text-sm text-slate-600">{message}</p> : null}
        </div>
      ) : null}
    </article>
  );
}
