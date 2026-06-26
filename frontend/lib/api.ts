// Python バックエンド (FastAPI) 呼び出し。
import type {
  InterventionResult,
  Measurement,
  OptimizeResult,
  Timeseries,
} from "./types";

// 既定は 127.0.0.1（IPv4）。Windowsで localhost が IPv6(::1) に解決されて
// バックエンド(127.0.0.1待ち受け)に繋がらない事故を避ける。
const BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || "http://127.0.0.1:8000";

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}

async function postJSON<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}

export interface HealthInfo {
  ok: boolean;
  use_mock: boolean;
  n_measurements: number;
}

export const api = {
  base: BASE,

  health: () => getJSON<HealthInfo>("/health"),

  listMeasurements: () =>
    getJSON<{ measurements: Measurement[] }>("/measurements").then(
      (r) => r.measurements,
    ),

  createMeasurement: async (form: FormData): Promise<Measurement> => {
    const res = await fetch(`${BASE}/measurements`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) {
      let msg = `${res.status}`;
      try {
        const body = await res.json();
        if (body?.detail) msg = body.detail; // FastAPI のエラーメッセージ
      } catch {
        /* ignore */
      }
      throw new Error(msg);
    }
    return res.json();
  },

  timeseries: (concern: string, window = 7) =>
    getJSON<Timeseries>(
      `/analysis/timeseries?concern=${encodeURIComponent(concern)}&window=${window}`,
    ),

  intervention: (concern: string) =>
    getJSON<InterventionResult>(
      `/analysis/intervention?concern=${encodeURIComponent(concern)}`,
    ),

  summary: () =>
    getJSON<{ results: InterventionResult[]; n_concerns: number }>(
      "/analysis/summary",
    ),

  seed: (seed = 42) => postJSON<{ seeded: number }>("/seed", { seed }),

  optimize: async (
    image: File | null,
    n_trials = 60,
    seed = 0,
  ): Promise<OptimizeResult> => {
    const form = new FormData();
    if (image) form.append("image", image);
    form.append("n_trials", String(n_trials));
    form.append("seed", String(seed));
    const res = await fetch(`${BASE}/optimize`, { method: "POST", body: form });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    return res.json();
  },
};
