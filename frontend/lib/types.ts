// 肌スコア項目の単一情報源（★差し替え集約点）。
// バックエンド backend/concerns.py の CONCERNS と必ず一致させること。

export interface Concern {
  key: string; // DB列名・JSONキー（正規キー）
  label: string; // 表示用ラベル
  dstAction: string; // YouCam API の dst_actions
}

export const CONCERNS: Concern[] = [
  { key: "wrinkle", label: "シワ", dstAction: "wrinkle" },
  { key: "pore", label: "毛穴", dstAction: "pore" },
  { key: "texture", label: "キメ", dstAction: "texture" },
  { key: "acne", label: "ニキビ", dstAction: "acne" },
  { key: "redness", label: "赤み", dstAction: "redness" },
  { key: "oiliness", label: "皮脂", dstAction: "oiliness" },
  { key: "moisture", label: "うるおい", dstAction: "moisture" },
  { key: "dark_circle", label: "くま", dstAction: "dark_circle_v2" },
  { key: "age_spot", label: "シミ", dstAction: "age_spot" },
  { key: "radiance", label: "ハリ・ツヤ", dstAction: "radiance" },
  { key: "firmness", label: "弾力", dstAction: "firmness" },
  { key: "eye_bag", label: "目袋", dstAction: "eye_bag" },
  { key: "droopy_upper_eyelid", label: "上まぶたのたるみ", dstAction: "droopy_upper_eyelid" },
  { key: "droopy_lower_eyelid", label: "下まぶたのたるみ", dstAction: "droopy_lower_eyelid" },
  { key: "tear_trough", label: "目の下の溝（ゴルゴ）", dstAction: "tear_trough" },
];

// 肌タイプ（カテゴリ判定）のクラス→日本語ラベル
export const SKIN_TYPE_CLASS_JA: Record<string, string> = {
  Normal: "普通肌",
  Oily: "脂性肌",
  Dry: "乾燥肌",
  Combination: "混合肌",
  Redness: "赤み肌",
  "Dry & Redness": "乾燥＋赤み",
  "Oily & Redness": "脂性＋赤み",
  "Combination & Redness": "混合＋赤み",
};

export const CONCERN_KEYS = CONCERNS.map((c) => c.key);
export const LABELS: Record<string, string> = Object.fromEntries(
  CONCERNS.map((c) => [c.key, c.label]),
);

export interface Measurement {
  id: number;
  date: string;
  product_label: string | null;
  overall_score: number | null;
  skin_age: number | null;
  created_at?: string;
  [concernKey: string]: number | string | null | undefined;
}

export interface TimeseriesPoint {
  date: string;
  value: number;
  ma: number | null;
}

export interface InterventionMark {
  date: string;
  from: string;
  to: string;
}

export interface Timeseries {
  concern: string;
  label: string;
  window: number;
  points: TimeseriesPoint[];
  interventions: InterventionMark[];
}

export interface InterventionResult {
  concern: string;
  label: string;
  available: boolean;
  reason?: string;
  split_date?: string;
  product_from?: string | null;
  product_to?: string | null;
  n_before?: number;
  n_after?: number;
  mean_before?: number;
  mean_after?: number;
  delta?: number;
  t_stat?: number;
  p_value?: number;
  significant?: boolean;
  improved?: boolean;
  cohens_d?: number;
  effect_size_label?: string;
}

export interface OptimizeHistoryPoint {
  trial: number;
  score: number;
  best: number;
}

export interface FaceProfile {
  undertone: "warm" | "cool";
  depth: "light" | "deep";
  personal_color: string;
  brightness: number;
  source: string;
}

export interface MakeupItem {
  part: string;
  title: string;
  hex: string | null;
  advice: string;
}

export interface MakeupProposal {
  personal_color: string;
  look: string;
  summary: string;
  items: MakeupItem[];
  ai_advice?: string | null;
  ai_enabled?: boolean;
}

export interface OptimizeResult {
  method: string;
  n_trials: number;
  best_score: number;
  best_params: Record<string, number>;
  history: OptimizeHistoryPoint[];
  face_profile: FaceProfile;
  makeup_proposal: MakeupProposal;
}
