// アップロード前のクライアント側画像チェック。
// ハードNG（errors）は送信をブロック、ソフトな問題（warnings）は注意喚起のみ。
// YouCam API のSD要件（JPEG/PNG・10MB未満・短辺480px以上・顔が画像幅の6〜8割・明るく均一・正面）に対応。

export interface ImageCheckResult {
  ok: boolean; // errors が無ければ true
  errors: string[];
  warnings: string[];
  width?: number;
  height?: number;
  brightness?: number; // 0-255 平均輝度
  faces?: number | null; // 検出顔数（非対応ブラウザは null）
  faceDetectAvailable: boolean;
}

const MAX_BYTES = 10 * 1024 * 1024;
const MIN_SHORT = 480; // SDモードの短辺最小

export async function checkImage(file: File): Promise<ImageCheckResult> {
  const errors: string[] = [];
  const warnings: string[] = [];
  let width: number | undefined;
  let height: number | undefined;
  let brightness: number | undefined;
  let faces: number | null = null;

  // 形式・サイズ（ハードNG）
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    errors.push("JPEG または PNG 形式の画像を選んでください。");
  }
  if (file.size > MAX_BYTES) {
    errors.push(
      `ファイルが大きすぎます（${(file.size / 1024 / 1024).toFixed(1)}MB）。10MB未満にしてください。`,
    );
  }

  const FaceDetector = (globalThis as any).FaceDetector;
  const faceDetectAvailable = typeof FaceDetector === "function";

  try {
    const bmp = await createImageBitmap(file);
    width = bmp.width;
    height = bmp.height;
    const short = Math.min(width, height);

    if (short < MIN_SHORT) {
      errors.push(
        `解像度が低すぎます（短辺 ${short}px）。短辺480px以上で撮影してください。`,
      );
    } else if (short < 720) {
      warnings.push("解像度がやや低めです。可能なら高画質で撮ると分析が安定します。");
    }

    // 平均輝度を縮小キャンバスから計測
    const S = 64;
    const canvas = document.createElement("canvas");
    canvas.width = S;
    canvas.height = S;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.drawImage(bmp, 0, 0, S, S);
      const data = ctx.getImageData(0, 0, S, S).data;
      let sum = 0;
      for (let i = 0; i < data.length; i += 4) {
        sum += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
      }
      brightness = sum / (data.length / 4);
      if (brightness < 60) {
        warnings.push(
          "画像が暗いようです。明るい場所で、顔に均一に光が当たるように撮影してください。",
        );
      } else if (brightness > 225) {
        warnings.push(
          "画像が明るすぎ（白飛び）の可能性があります。直射日光や強い逆光を避けてください。",
        );
      }
    }

    // 顔検出（Chromium系の実験的 FaceDetector API。非対応ブラウザはスキップ）
    if (faceDetectAvailable && width) {
      try {
        const detector = new FaceDetector({ fastMode: true, maxDetectedFaces: 5 });
        const found = await detector.detect(bmp);
        const n: number = found.length;
        faces = n;
        if (n === 0) {
          warnings.push(
            "顔を検出できませんでした。正面を向き、顔がはっきり写っているか確認してください。",
          );
        } else if (n > 1) {
          warnings.push("複数の顔が検出されました。1人だけが写るようにしてください。");
        } else {
          const ratio = (found[0].boundingBox?.width ?? 0) / width;
          if (ratio > 0 && ratio < 0.35) {
            warnings.push(
              "顔が小さく写っています。顔が画像幅の6〜8割を占めるよう近づいて撮影してください。",
            );
          }
        }
      } catch {
        /* 検出失敗は無視（任意チェックのため） */
      }
    }

    bmp.close?.();
  } catch {
    errors.push("画像を読み込めませんでした。別の画像を選んでください。");
  }

  return {
    ok: errors.length === 0,
    errors,
    warnings,
    width,
    height,
    brightness,
    faces,
    faceDetectAvailable,
  };
}
