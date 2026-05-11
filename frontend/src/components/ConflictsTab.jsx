import ConflictCard from "./ConflictCard.jsx";

export default function ConflictsTab({ conflicts = [] }) {
  return (
    <div className="grid gap-3">
      {conflicts.length ? (
        conflicts.map((conflict, index) => (
          <ConflictCard key={conflict.id ?? `${conflict.rule_a_reference}-${index}`} conflict={conflict} />
        ))
      ) : (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No jurisdiction conflicts detected.
        </div>
      )}
    </div>
  );
}
