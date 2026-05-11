import FlagCard from "./FlagCard.jsx";

export default function FlagsTab({ flags = [], onDispute }) {
  const visibleFlags = flags.filter((flag) => flag.status !== "CONFLICT" && flag.type !== "JURISDICTION_CONFLICT");

  return (
    <div className="grid gap-3">
      {visibleFlags.length ? (
        visibleFlags.map((flag) => <FlagCard key={flag.id ?? flag.title} flag={flag} onDispute={onDispute} />)
      ) : (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No compliance flags yet.
        </div>
      )}
    </div>
  );
}
