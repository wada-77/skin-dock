// Recharts はリテラル色を要求するため、ライトテーマ用の色を一箇所に集約。
// globals.css のパレットと合わせる。
export const chart = {
  grid: "#f6dde3",
  axis: "#ab97a0",
  tooltipBg: "#ffffff",
  tooltipBorder: "#f6dde3",
  text: "#5b4750",
  raw: "#f3c2d1", // 実測（淡い）
  ma: "#f178a0", // 移動平均（アクセント）
  intervention: "#e7972f", // 介入ライン（アンバー）
  best: "#43c39b", // ベストスコア（ミント）
};

export const tooltipStyle = {
  background: chart.tooltipBg,
  border: `1px solid ${chart.tooltipBorder}`,
  borderRadius: 14,
  color: chart.text,
  boxShadow: "0 6px 18px rgba(241,120,160,0.16)",
};
