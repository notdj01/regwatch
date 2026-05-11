const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
    ...options,
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.message || "Request failed.");
  }
  return payload;
}

export function analyzeCompany(profile) {
  return request("/api/analyze", {
    method: "POST",
    body: JSON.stringify(profile),
  });
}

export function disputeFlag(flagId, reason) {
  return request(`/api/flags/${encodeURIComponent(flagId)}/dispute`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function getScoreHistory(companyName) {
  return request(`/api/score/history?company_name=${encodeURIComponent(companyName)}`);
}

export function getFingerprint(companyName) {
  return request(`/api/fingerprint?company_name=${encodeURIComponent(companyName)}`);
}
