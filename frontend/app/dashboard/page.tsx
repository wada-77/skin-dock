"use client";

import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { chart, tooltipStyle } from "@/lib/chartTheme";
import {
  CONCERNS,
  type InterventionResult,
  type Timeseries,
} from "@/lib/types";

export default function DashboardPage() {
  const [concern, setConcern] = useState("pore");
  const [window, setWindow] = useState(7);
  const [ts, setTs] = useState<Timeseries | null>(null);
  const [ageTs, setAgeTs] = useState<Timeseries | null>(null);
  const [summary, setSummary] = useState<InterventionResult[]>([]);
  const [count, setCount] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .health()
      .then((h) => setCount(h.n_measurements))
      .catch(() => setCount(null));
    api
      .summary()
      .then((s) => setSummary(s.results))
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    setError(null);
    api
      .timeseries(concern, window)
      .then(setTs)
      .catch((e) => setError(String(e)));
  }, [concern, window]);

  useEffect(() => {
    api
      .timeseries("skin_age", window)
      .then(setAgeTs)
      .catch(() => setAgeTs(null));
  }, [window]);

  const current = summary.find((s) => s.concern === concern);

  if (count === 0) {
    return (
      <>
        <h1>ダッシュボード</h1>
        <p className="note">
          データがありません。「計測登録」ページの「デモ用ダミーデータ投入」を実行するか、
          セルフィーを登録してください。
        </p>
      </>
    );
  }

  return (
    <>
      <h1>継続計測ダッシュボード</h1>
      <p className="sub">
        スコアの時系列と、製品切替（介入）前後の有意差検定の結果を表示します。
        {count != null && ` 蓄積データ: ${count} 日分`}
      </p>

      {error && <p className="note" style={{ color: "var(--bad)" }}>{error}</p>}

      <div className="row" style={{ marginBottom: 8 }}>
        <div style={{ minWidth: 200 }}>
          <label>スコア項目</label>
          <select value={concern} onChange={(e) => setConcern(e.target.value)}>
            {CONCERNS.map((c) => (
              <option key={c.key} value={c.key}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
        <div style={{ minWidth: 160 }}>
          <label>移動平均ウィンドウ（日）</label>
          <select
            value={window}
            onChange={(e) => setWindow(Number(e.target.value))}
          >
            {[3, 5, 7, 14].map((w) => (
              <option key={w} value={w}>
                {w}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>
          {ts?.label ?? concern} の推移（実測 + {window}日移動平均）
        </h2>
        <div style={{ width: "100%", height: 340 }}>
          <ResponsiveContainer>
            <LineChart
              data={ts?.points ?? []}
              margin={{ top: 8, right: 16, bottom: 8, left: -8 }}
            >
              <CartesianGrid stroke={chart.grid} strokeDasharray="3 3" />
              <XAxis
                dataKey="date"
                tick={{ fill: chart.axis, fontSize: 11 }}
                minTickGap={48}
              />
              <YAxis
                domain={[40, 100]}
                tick={{ fill: chart.axis, fontSize: 11 }}
              />
              <Tooltip contentStyle={tooltipStyle} />
              <Line
                type="monotone"
                dataKey="value"
                name="実測"
                stroke={chart.raw}
                dot={false}
                strokeWidth={1.5}
              />
              <Line
                type="monotone"
                dataKey="ma"
                name={`${window}日移動平均`}
                stroke={chart.ma}
                dot={false}
                strokeWidth={2.8}
                connectNulls
              />
              {ts?.interventions.map((iv) => (
                <ReferenceLine
                  key={iv.date}
                  x={iv.date}
                  stroke={chart.intervention}
                  strokeDasharray="4 3"
                  label={{
                    value: `介入: ${iv.to}`,
                    fill: chart.intervention,
                    fontSize: 11,
                    position: "insideTopRight",
                  }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>

        {current?.available && (
          <div className="note" style={{ marginTop: 14 }}>
            <b>{current.label}</b>: 「{current.product_from}」→「{current.product_to}
            」への切替（{current.split_date}）前後で、平均 {current.mean_before} →{" "}
            {current.mean_after}（
            <span className={current.improved ? "delta up" : "delta down"}>
              {current.delta! > 0 ? "+" : ""}
              {current.delta}
            </span>
            ）。p = {current.p_value}、Cohen's d = {current.cohens_d}（効果量:
            {current.effect_size_label}）。{" "}
            <span className={current.significant ? "pill sig" : "pill nsig"}>
              {current.significant ? "有意 (p<0.05)" : "有意差なし"}
            </span>
          </div>
        )}
      </div>

      {ageTs && ageTs.points.length > 0 && (
        <div className="card" style={{ marginTop: 16 }}>
          <h2 style={{ marginTop: 0 }}>
            肌年齢の推移（実測 + {window}日移動平均）
          </h2>
          <div style={{ width: "100%", height: 300 }}>
            <ResponsiveContainer>
              <LineChart
                data={ageTs.points}
                margin={{ top: 8, right: 16, bottom: 8, left: -8 }}
              >
                <CartesianGrid stroke={chart.grid} strokeDasharray="3 3" />
                <XAxis
                  dataKey="date"
                  tick={{ fill: chart.axis, fontSize: 11 }}
                  minTickGap={48}
                />
                <YAxis
                  domain={["dataMin - 2", "dataMax + 2"]}
                  tick={{ fill: chart.axis, fontSize: 11 }}
                  reversed
                />
                <Tooltip contentStyle={tooltipStyle} />
                <Line
                  type="monotone"
                  dataKey="value"
                  name="肌年齢(実測)"
                  stroke={chart.raw}
                  dot={false}
                  strokeWidth={1.5}
                />
                <Line
                  type="monotone"
                  dataKey="ma"
                  name={`${window}日移動平均`}
                  stroke={chart.ma}
                  dot={false}
                  strokeWidth={2.8}
                  connectNulls
                />
                {ageTs.interventions.map((iv) => (
                  <ReferenceLine
                    key={iv.date}
                    x={iv.date}
                    stroke={chart.intervention}
                    strokeDasharray="4 3"
                    label={{
                      value: `介入: ${iv.to}`,
                      fill: chart.intervention,
                      fontSize: 11,
                      position: "insideTopRight",
                    }}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="note" style={{ marginTop: 12 }}>
            グラフは上にいくほど肌年齢が若い（＝改善）向きに表示しています。総合スコアから推定した参考値です。
          </p>
        </div>
      )}

      <h2>介入効果サマリー（効果の大きい順）</h2>
      <div className="grid cols-3">
        {summary.map((r) => (
          <div className="card" key={r.concern}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <b>{r.label}</b>
              <span className={r.significant ? "pill sig" : "pill nsig"}>
                {r.significant ? "有意" : "n.s."}
              </span>
            </div>
            <div
              className="row"
              style={{ gap: 18, marginTop: 10, alignItems: "baseline" }}
            >
              <div className="metric">
                <span
                  className="big"
                  style={{
                    color: r.improved ? "var(--good)" : "var(--bad)",
                    fontSize: 24,
                  }}
                >
                  {r.delta! > 0 ? "+" : ""}
                  {r.delta}
                </span>
                <span className="lbl">平均スコア変化</span>
              </div>
              <div className="metric">
                <span className="big" style={{ fontSize: 24 }}>
                  {r.cohens_d}
                </span>
                <span className="lbl">Cohen's d</span>
              </div>
            </div>
            <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
              p = {r.p_value} ・ {r.mean_before} → {r.mean_after} ・ 効果量:{" "}
              {r.effect_size_label}
            </p>
          </div>
        ))}
      </div>
    </>
  );
}
