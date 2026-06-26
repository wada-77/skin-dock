"use client";

import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { chart, tooltipStyle } from "@/lib/chartTheme";
import { checkImage, type ImageCheckResult } from "@/lib/imageCheck";
import type { OptimizeResult } from "@/lib/types";

const PARAM_LABELS: Record<string, string> = {
  lip_hue: "リップ色相",
  lip_saturation: "リップ彩度",
  blush_intensity: "チーク濃度",
  brow_definition: "眉の明瞭さ",
  contrast: "コントラスト",
};

export default function OptimizerPage() {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [trials, setTrials] = useState(60);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<OptimizeResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [check, setCheck] = useState<ImageCheckResult | null>(null);
  const [checking, setChecking] = useState(false);

  async function onPick(f: File | null) {
    setFile(f);
    setRes(null);
    setError(null);
    setCheck(null);
    if (preview) URL.revokeObjectURL(preview);
    setPreview(f ? URL.createObjectURL(f) : null);
    if (f) {
      setChecking(true);
      try {
        setCheck(await checkImage(f));
      } finally {
        setChecking(false);
      }
    }
  }

  async function run() {
    if (!file) {
      setError("最適化する顔写真を選択してください");
      return;
    }
    if (check && !check.ok) {
      setError("画像の条件を満たしていません。上の指摘を直してください。");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setRes(await api.optimize(file, trials, 0));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const proposal = res?.makeup_proposal;
  const profile = res?.face_profile;

  return (
    <>
      <h1>印象最適化エンジン（最終章）</h1>
      <p className="sub">
        いまの顔写真を入力すると、その人の顔プロファイルに合わせて印象スコアを最大化する
        メイク/スタイルのパラメータをベイズ最適化（Optuna）で探索し、
        結果を<strong>具体的なメイク提案</strong>に翻訳します。
      </p>

      <div className="grid cols-2">
        <div className="card">
          <label>最適化する顔写真（ファイル選択 / カメラ）</label>
          <input
            type="file"
            accept="image/*"
            capture="user"
            onChange={(e) => onPick(e.target.files?.[0] ?? null)}
          />
          {preview && (
            <img
              src={preview}
              alt="顔写真"
              style={{
                marginTop: 12,
                width: "100%",
                maxHeight: 300,
                objectFit: "cover",
                borderRadius: 10,
                border: "1px solid var(--border)",
              }}
            />
          )}

          {checking && (
            <p className="note" style={{ marginTop: 10 }}>
              画像をチェック中…
            </p>
          )}
          {check && !checking && (
            <div style={{ marginTop: 10, display: "grid", gap: 8 }}>
              {check.errors.map((e) => (
                <div key={e} className="note" style={{ color: "var(--bad)", borderColor: "#5a2a2a" }}>
                  ⛔ {e}
                </div>
              ))}
              {check.warnings.map((w) => (
                <div key={w} className="note" style={{ color: "var(--warn)", borderColor: "#4a3f1a" }}>
                  ⚠️ {w}
                </div>
              ))}
              {check.ok && check.warnings.length === 0 && (
                <div className="note" style={{ color: "var(--good)", borderColor: "#1f4a2f" }}>
                  ✅ 画像の条件チェックOK
                </div>
              )}
            </div>
          )}

          <label>試行回数（trials）</label>
          <select
            value={trials}
            onChange={(e) => setTrials(Number(e.target.value))}
          >
            {[30, 60, 100, 150].map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <div className="row" style={{ marginTop: 16 }}>
            <button
              onClick={run}
              disabled={busy || checking || (!!check && !check.ok)}
            >
              {busy ? "探索中…" : "この写真で最適化＆メイク提案"}
            </button>
          </div>
          {error && (
            <p className="note" style={{ marginTop: 12, color: "var(--bad)" }}>
              {error}
            </p>
          )}
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0 }}>あなたへのメイク提案</h2>
          {!proposal ? (
            <p className="muted">
              顔写真を入れて最適化を実行すると、ここに似合うメイクが提案されます。
            </p>
          ) : (
            <>
              <div className="row" style={{ gap: 10, marginBottom: 10 }}>
                <span className="pill sig">{profile?.personal_color}</span>
                <span className="pill nsig">{proposal.look}</span>
                <span className="pill nsig">印象スコア {res?.best_score}</span>
              </div>
              <p className="muted" style={{ fontSize: 13 }}>
                {proposal.summary}
              </p>
            </>
          )}
        </div>
      </div>

      {proposal?.ai_advice && (
        <div
          className="card"
          style={{ marginTop: 14, borderColor: "var(--accent)" }}
        >
          <div className="row" style={{ gap: 8, alignItems: "center" }}>
            <span style={{ fontSize: 18 }}>💄</span>
            <b>AIスタイリストからのアドバイス</b>
            <span className="pill nsig" style={{ marginLeft: "auto" }}>
              Claude
            </span>
          </div>
          <p style={{ fontSize: 14, lineHeight: 1.7, whiteSpace: "pre-wrap", marginBottom: 0 }}>
            {proposal.ai_advice}
          </p>
        </div>
      )}
      {proposal && !proposal.ai_advice && proposal.ai_enabled === false && (
        <p className="note" style={{ marginTop: 12 }}>
          💡 <code>ANTHROPIC_API_KEY</code> を設定すると、顔写真と最適パラメータから
          Claude がパーソナルなメイク提案文も生成します（任意）。
        </p>
      )}

      {proposal && (
        <>
          <h2>提案メイク（部位別）</h2>
          <div className="grid cols-3">
            {proposal.items.map((it) => (
              <div className="card" key={it.part}>
                <div className="row" style={{ alignItems: "center", gap: 12 }}>
                  {it.hex ? (
                    <span
                      title={it.hex}
                      style={{
                        width: 34,
                        height: 34,
                        borderRadius: 8,
                        background: it.hex,
                        border: "1px solid var(--border)",
                        flex: "0 0 auto",
                      }}
                    />
                  ) : (
                    <span style={{ fontSize: 22, flex: "0 0 auto" }}>✨</span>
                  )}
                  <div>
                    <div className="muted" style={{ fontSize: 12 }}>
                      {it.part}
                    </div>
                    <b>{it.title}</b>
                    {it.hex && (
                      <span
                        className="muted"
                        style={{ fontSize: 11, marginLeft: 6 }}
                      >
                        {it.hex}
                      </span>
                    )}
                  </div>
                </div>
                <p style={{ fontSize: 13, marginTop: 10, marginBottom: 0 }}>
                  {it.advice}
                </p>
              </div>
            ))}
          </div>
        </>
      )}

      {res && (
        <>
          <h2>収束過程と探索されたパラメータ</h2>
          <div className="card">
            <p className="muted" style={{ marginTop: 0, fontSize: 13 }}>
              {res.method} / {res.n_trials} trials ・ 到達した最良スコア{" "}
              <b style={{ color: "var(--good)" }}>{res.best_score}</b>
            </p>
            <div style={{ width: "100%", height: 280 }}>
              <ResponsiveContainer>
                <LineChart
                  data={res.history}
                  margin={{ top: 8, right: 16, bottom: 8, left: -8 }}
                >
                  <CartesianGrid stroke={chart.grid} strokeDasharray="3 3" />
                  <XAxis dataKey="trial" tick={{ fill: chart.axis, fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fill: chart.axis, fontSize: 11 }} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Line type="monotone" dataKey="score" name="各試行スコア"
                    stroke={chart.raw} dot={false} strokeWidth={1.5} />
                  <Line type="stepAfter" dataKey="best" name="ベストスコア"
                    stroke={chart.best} dot={false} strokeWidth={2.8} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <table style={{ marginTop: 12 }}>
              <thead>
                <tr>
                  <th>パラメータ</th>
                  <th>探索で発見した値</th>
                </tr>
              </thead>
              <tbody>
                {Object.keys(res.best_params).map((k) => (
                  <tr key={k}>
                    <td>{PARAM_LABELS[k] ?? k}</td>
                    <td>
                      <b>{res.best_params[k]}</b>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="note" style={{ marginTop: 12 }}>
              ※ 顔プロファイル推定と目的関数は本アプリ内のモックです（写真ごとに最適解が変わります）。
              実APIに差し替える場合は、バックエンド <code>optimizer._face_profile_from_image()</code>
              （顔分析API）と <code>optimizer._impression_score()</code>
              （params→試着→顔分析→印象スコア）を置換します。
            </p>
          </div>
        </>
      )}
    </>
  );
}
