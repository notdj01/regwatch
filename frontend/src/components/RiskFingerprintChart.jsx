import { PolarAngleAxis, PolarGrid, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts";

const axisLabels = {
  financial_reporting: "Financial reporting",
  data_privacy: "Data privacy",
  aml_kyc: "AML/KYC",
  consumer_protection: "Consumer protection",
  market_conduct: "Market conduct",
  cross_border_tax: "Cross-border tax",
};

export default function RiskFingerprintChart({ fingerprint }) {
  const data = Object.entries(axisLabels).map(([key, label]) => ({
    axis: label,
    score: Number(fingerprint?.[key] ?? 0),
  }));

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Risk fingerprint</p>
          <h2 className="mt-1 text-lg font-semibold text-slate-900">
            {fingerprint?.dominant_risk_area
              ? axisLabels[fingerprint.dominant_risk_area] ?? fingerprint.dominant_risk_area
              : "Awaiting analysis"}
          </h2>
        </div>
      </div>

      <div className="mt-3 h-72">
        <ResponsiveContainer width="100%" height="100%">
          <RadarChart data={data} outerRadius="70%">
            <PolarGrid stroke="#cbd5e1" />
            <PolarAngleAxis dataKey="axis" tick={{ fill: "#475569", fontSize: 11 }} />
            <Tooltip contentStyle={{ borderRadius: 6, borderColor: "#cbd5e1", fontSize: 12 }} />
            <Radar dataKey="score" stroke="#0f766e" fill="#14b8a6" fillOpacity={0.28} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
