export default function ConflictCard({ conflict }) {
  return (
    <article className="rounded-lg border border-violet-200 bg-violet-50 p-4 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-md border border-violet-300 bg-white px-2 py-0.5 text-xs font-semibold text-violet-800">
          CONFLICT
        </span>
        <span className="text-xs font-medium text-violet-700">{conflict.priority ?? "HIGH"}</span>
      </div>
      <h3 className="mt-2 text-base font-semibold text-violet-950">
        {conflict.title ?? `Jurisdiction conflict: ${conflict.rule_a_reference ?? "Rule A"} vs ${conflict.rule_b_reference ?? "Rule B"}`}
      </h3>
      <p className="mt-2 text-sm text-violet-900">{conflict.conflict_summary ?? conflict.summary}</p>

      <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="font-medium text-violet-700">Rule A</dt>
          <dd className="mt-1 text-violet-950">{conflict.rule_a_reference ?? conflict.rule_a?.clause ?? "Not specified"}</dd>
        </div>
        <div>
          <dt className="font-medium text-violet-700">Rule B</dt>
          <dd className="mt-1 text-violet-950">{conflict.rule_b_reference ?? conflict.rule_b?.clause ?? "Not specified"}</dd>
        </div>
      </dl>

      <div className="mt-4 rounded-md bg-white px-3 py-2 text-sm text-violet-950">
        <span className="font-semibold">Resolution: </span>
        {conflict.resolution_recommendation ?? conflict.recommended_resolution ?? "Resolution pending review."}
      </div>
    </article>
  );
}
