"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { checkImage, type ImageCheckResult } from "@/lib/imageCheck";
import { CONCERNS, SKIN_TYPE_CLASS_JA, type Measurement } from "@/lib/types";

function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
    d.getDate(),
  ).padStart(2, "0")}`;
}

export default function HomePage() {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [date, setDate] = useState(today());
  const [product, setProduct] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Measurement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [seedMsg, setSeedMsg] = useState<string | null>(null);
  const [check, setCheck] = useState<ImageCheckResult | null>(null);
  const [checking, setChecking] = useState(false);

  async function onPick(f: File | null) {
    setFile(f);
    setResult(null);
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

  async function submit() {
    if (!file) {
      setError("画像を選択してください");
      return;
    }
    if (check && !check.ok) {
      setError("画像の条件を満たしていません。上の指摘を直してください。");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("image", file);
      form.append("date", date);
      if (product) form.append("product_label", product);
      const res = await api.createMeasurement(form);
      setResult(res);
    } catch (e) {
      const msg = String(e);
      if (msg.includes("Failed to fetch")) {
        setError(
          "サーバーに接続できないか、分析に時間がかかりすぎました。バックエンドが起動しているか確認し、" +
            "顔が大きく写った明るい正面のセルフィーで再度お試しください。",
        );
      } else {
        // バックエンドからの 400「肌分析に失敗…」等はそのまま表示
        setError(msg.replace(/^Error:\s*/, "").replace(/^\d+\s+/, ""));
      }
    } finally {
      setBusy(false);
    }
  }

  async function runSeed() {
    setSeeding(true);
    setSeedMsg(null);
    try {
      const r = await api.seed(42);
      setSeedMsg(`${r.seeded} 件のダミー時系列を投入しました。ダッシュボードで確認できます。`);
    } catch (e) {
      setSeedMsg(`投入失敗: ${e}`);
    } finally {
      setSeeding(false);
    }
  }

  return (
    <>
      <h1>今日のセルフィーを登録</h1>
      <p className="sub">
        画像と撮影日・適用中の製品名を登録すると、肌分析APIでスコア化してDBに蓄積します。
      </p>

      <div className="grid cols-2">
        <div className="card">
          <label>セルフィー画像（ファイル選択 / カメラ）</label>
          <input
            type="file"
            accept="image/*"
            capture="user"
            onChange={(e) => onPick(e.target.files?.[0] ?? null)}
          />
          {preview && (
            <img
              src={preview}
              alt="preview"
              style={{
                marginTop: 12,
                width: "100%",
                maxHeight: 280,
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
                <div
                  key={e}
                  className="note"
                  style={{ color: "var(--bad)", borderColor: "#5a2a2a" }}
                >
                  ⛔ {e}
                </div>
              ))}
              {check.warnings.map((w) => (
                <div
                  key={w}
                  className="note"
                  style={{ color: "var(--warn)", borderColor: "#4a3f1a" }}
                >
                  ⚠️ {w}
                </div>
              ))}
              {check.ok && check.warnings.length === 0 && (
                <div
                  className="note"
                  style={{ color: "var(--good)", borderColor: "#1f4a2f" }}
                >
                  ✅ 画像の条件チェックOK
                  {check.faceDetectAvailable && check.faces === 1
                    ? "（顔を1つ検出）"
                    : ""}
                </div>
              )}
              {!check.faceDetectAvailable && (
                <p className="note" style={{ fontSize: 12 }}>
                  ※ このブラウザは自動の顔検出に未対応です。撮影前に確認:
                  <br />・明るい場所で、顔に均一に光が当たっている
                  <br />・正面を向き、顔がはっきり写っている
                  <br />・顔が画像幅の6〜8割を占める / 1人だけ写っている
                </p>
              )}
            </div>
          )}

          <label>撮影日</label>
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />

          <label>適用中の製品名（任意・介入ラベル）</label>
          <input
            type="text"
            placeholder="例: ビタミンC美容液"
            value={product}
            onChange={(e) => setProduct(e.target.value)}
          />

          <div className="row" style={{ marginTop: 18 }}>
            <button
              onClick={submit}
              disabled={busy || checking || (!!check && !check.ok)}
            >
              {busy ? "分析中…" : "肌分析して保存"}
            </button>
            <button className="secondary" onClick={runSeed} disabled={seeding}>
              {seeding ? "投入中…" : "デモ用ダミーデータ投入"}
            </button>
          </div>
          {error && (
            <p className="note" style={{ marginTop: 12, color: "var(--bad)" }}>
              {error}
            </p>
          )}
          {seedMsg && (
            <p className="note" style={{ marginTop: 12 }}>
              {seedMsg}
            </p>
          )}
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0 }}>分析結果</h2>
          {!result ? (
            <p className="muted">
              画像を分析するとここにスコアが表示されます。
            </p>
          ) : (
            <>
              <div className="row" style={{ gap: 28, marginBottom: 16 }}>
                <div className="metric">
                  <span className="big">{result.overall_score ?? "—"}</span>
                  <span className="lbl">総合スコア</span>
                </div>
                {result.skin_age != null && (
                  <div className="metric">
                    <span className="big">{result.skin_age}</span>
                    <span className="lbl">肌年齢</span>
                  </div>
                )}
                {result.skin_type && (
                  <div className="metric">
                    <span className="big" style={{ fontSize: 20 }}>
                      {SKIN_TYPE_CLASS_JA[result.skin_type as string] ??
                        result.skin_type}
                    </span>
                    <span className="lbl">肌タイプ</span>
                  </div>
                )}
              </div>
              <div className="grid cols-3">
                {CONCERNS.map((c) => (
                  <div className="score-chip" key={c.key}>
                    <span>{c.label}</span>
                    <b>{(result[c.key] as number | null) ?? "—"}</b>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      <p className="note" style={{ marginTop: 20 }}>
        🔒 プライバシー: 画像はローカルのバックエンドに送られ、スコア化後はDBに数値のみ保存されます（画像ファイル自体は永続保存しません）。MOCKモードでは外部送信は一切行いません。
      </p>
    </>
  );
}
