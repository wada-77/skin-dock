import type { Metadata } from "next";
import Nav from "@/components/Nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "パーソナル肌ドック",
  description: "日々のセルフィーから肌スコアを蓄積・統計分析する肌ドック",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ja">
      <body>
        <Nav />
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
