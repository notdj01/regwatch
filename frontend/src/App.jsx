import { useMemo, useState } from "react";

import { analyzeCompany, disputeFlag, getScoreHistory } from "./api/client.js";
import CompanyProfileForm from "./components/CompanyProfileForm.jsx";
import ComplianceScoreWidget from "./components/ComplianceScoreWidget.jsx";
import ConflictsTab from "./components/ConflictsTab.jsx";
import DataFreshnessPanel from "./components/DataFreshnessPanel.jsx";
import FlagsTab from "./components/FlagsTab.jsx";
import RiskFingerprintChart from "./components/RiskFingerprintChart.jsx";

function conflictItems(result) {
  const conflicts = result?.conflicts ?? [];
  const conflictFlags = (result?.flags ?? []).filter(
    (flag) => flag.status === "CONFLICT" || flag.type === "JURISDICTION_CONFLICT",
  );
  return conflictFlags.length ? conflictFlags : conflicts;
}

export default function App() {
  const [activeTab, setActiveTab] = useState("flags");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [scoreHistory, setScoreHistory] = useState([]);

  const conflicts = useMemo(() => conflictItems(result), [result]);

  async function handleAnalyze(profile) {
    setLoading(true);
    setError("");
    try {
      const analysis = await analyzeCompany(profile);
      setResult(analysis);
      setActiveTab("flags");

      try {
        const history = await getScoreHistory(profile.company_name);
        setScoreHistory(history.history ?? []);
      } catch {
        setScoreHistory([]);
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleDispute(flagId, reason) {
    await disputeFlag(flagId, reason);
    setResult((current) => {
      if (!current) return current;
      return {
        ...current,
        flags: current.flags.map((flag) =>
          flag.id === flagId ? { ...flag, status: "DISPUTED" } : flag,
        ),
      };
    });
  }

  return (
    <main className="min-h-screen bg-slate-50">
      <div className="mx-auto grid w-full max-w-7xl gap-5 px-4 py-5 sm:px-6 lg:px-8">
        <header className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-teal-700">RegWatch</p>
            <h1 className="mt-1 text-2xl font-semibold text-slate-950">Compliance intelligence dashboard</h1>
          </div>
          {result?.cached_result ? (
            <span className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
              Cached result
            </span>
          ) : null}
        </header>

        <CompanyProfileForm onSubmit={handleAnalyze} loading={loading} />

        {error ? (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>
        ) : null}

        <section className="grid gap-5 lg:grid-cols-2">
          <ComplianceScoreWidget score={result?.compliance_score} history={scoreHistory} />
          <RiskFingerprintChart fingerprint={result?.risk_fingerprint} />
        </section>

        <DataFreshnessPanel freshness={result?.data_freshness} />

        <section className="grid gap-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
              <button
                type="button"
                onClick={() => setActiveTab("flags")}
                className={`h-9 rounded-md px-3 text-sm font-semibold ${
                  activeTab === "flags" ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Flags
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("conflicts")}
                className={`h-9 rounded-md px-3 text-sm font-semibold ${
                  activeTab === "conflicts" ? "bg-violet-700 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Conflicts
              </button>
            </div>
            {result?.summary ? (
              <p className="text-sm text-slate-500">
                {result.summary.relevant_items ?? 0} relevant of {result.summary.total_items_scanned ?? 0} scanned
              </p>
            ) : null}
          </div>

          {activeTab === "flags" ? (
            <FlagsTab flags={result?.flags ?? []} onDispute={handleDispute} />
          ) : (
            <ConflictsTab conflicts={conflicts} />
          )}
        </section>
      </div>
    </main>
  );
}
