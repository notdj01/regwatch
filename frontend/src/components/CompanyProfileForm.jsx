import { useState } from "react";

const regionOptions = ["US", "EU", "UK", "IN", "GLOBAL"];
const sizeOptions = ["startup", "small-cap", "mid-cap", "large-cap", "enterprise"];
const riskOptions = ["low", "medium", "high"];

export default function CompanyProfileForm({ onSubmit, loading }) {
  const [form, setForm] = useState({
    company_name: "NovaPay",
    industry: "fintech",
    regions: ["US", "EU"],
    size: "mid-cap",
    risk_appetite: "medium",
  });

  function updateField(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  function toggleRegion(region) {
    setForm((current) => {
      const exists = current.regions.includes(region);
      const regions = exists
        ? current.regions.filter((item) => item !== region)
        : [...current.regions, region];
      return { ...current, regions };
    });
  }

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit(form);
  }

  return (
    <form onSubmit={handleSubmit} className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="grid gap-1">
        <label className="text-sm font-medium text-slate-700" htmlFor="company_name">
          Company
        </label>
        <input
          id="company_name"
          required
          value={form.company_name}
          onChange={(event) => updateField("company_name", event.target.value)}
          className="h-10 rounded-md border border-slate-300 px-3 text-sm outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100"
        />
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="grid gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="industry">
            Industry
          </label>
          <input
            id="industry"
            required
            value={form.industry}
            onChange={(event) => updateField("industry", event.target.value)}
            className="h-10 rounded-md border border-slate-300 px-3 text-sm outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100"
          />
        </div>

        <div className="grid gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="size">
            Size
          </label>
          <select
            id="size"
            value={form.size}
            onChange={(event) => updateField("size", event.target.value)}
            className="h-10 rounded-md border border-slate-300 px-3 text-sm outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100"
          >
            {sizeOptions.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </div>

        <div className="grid gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="risk_appetite">
            Risk appetite
          </label>
          <select
            id="risk_appetite"
            value={form.risk_appetite}
            onChange={(event) => updateField("risk_appetite", event.target.value)}
            className="h-10 rounded-md border border-slate-300 px-3 text-sm outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100"
          >
            {riskOptions.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </div>
      </div>

      <fieldset className="grid gap-2">
        <legend className="text-sm font-medium text-slate-700">Operating regions</legend>
        <div className="flex flex-wrap gap-2">
          {regionOptions.map((region) => {
            const active = form.regions.includes(region);
            return (
              <button
                type="button"
                key={region}
                onClick={() => toggleRegion(region)}
                className={`h-9 rounded-md border px-3 text-sm font-medium ${
                  active
                    ? "border-teal-600 bg-teal-50 text-teal-800"
                    : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"
                }`}
              >
                {region}
              </button>
            );
          })}
        </div>
      </fieldset>

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={loading || form.regions.length === 0}
          className="h-10 rounded-md bg-teal-700 px-4 text-sm font-semibold text-white shadow-sm hover:bg-teal-800 disabled:cursor-not-allowed disabled:bg-slate-400"
        >
          {loading ? "Running analysis" : "Run compliance check"}
        </button>
      </div>
    </form>
  );
}
