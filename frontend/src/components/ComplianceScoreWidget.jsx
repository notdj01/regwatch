import { Line, LineChart, ResponsiveContainer, Tooltip, YAxis } from "recharts";

function scoreTone(score = 0) {
  if (score >= 85) return { label: "Compliant", text: "text-emerald-700", bar: "bg-emerald-600", bg: "bg-emerald-50" };
  if (score >= 65) return { label: "Monitor", text: "text-amber-700", bar: "bg-amber-500", bg: "bg-amber-50" };
  if (score >= 40) return { label: "At Risk", text: "text-orange-700", bar: "bg-orange-500", bg: "bg-orange-50" };
  return { label: "Critical", text: "text-red-700", bar: "bg-red-600", bg: "bg-red-50" };
}

export default function ComplianceScoreWidget({ score, history = [] }) {
  const value = score?.score ?? 100;
  const tone = scoreTone(value);
  const trend = history.length ? history : [{ score: value, timestamp: score?.calculated_at ?? "now" }];

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Compliance score</p>
          <div className="mt-2 flex items-end gap-2">
            <span className={`text-5xl font-semibold ${tone.text}`}>{value}</span>
            <span className="pb-2 text-sm font-semibold text-slate-500">/100</span>
          </div>
        </div>
        <span className={`rounded-md px-2.5 py-1 text-sm font-semibold ${tone.bg} ${tone.text}`}>
          {score?.label ?? tone.label}
        </span>
      </div>

      <div className="mt-4 h-2 rounded-full bg-slate-100">
        <div className={`h-2 rounded-full ${tone.bar}`} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
      </div>

      <div className="mt-4 h-16">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={trend}>
            <YAxis hide domain={[0, 100]} />
            <Tooltip
              contentStyle={{ borderRadius: 6, borderColor: "#cbd5e1", fontSize: 12 }}
              formatter={(item) => [item, "Score"]}
            />
            <Line type="monotone" dataKey="score" stroke="#0f766e" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {score?.explanation ? <p className="mt-3 text-sm text-slate-600">{score.explanation}</p> : null}
    </section>
  );
}
