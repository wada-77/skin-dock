"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const links = [
  { href: "/", label: "計測登録" },
  { href: "/dashboard", label: "ダッシュボード" },
  { href: "/optimizer", label: "印象最適化" },
];

export default function Nav() {
  const pathname = usePathname();
  const [mock, setMock] = useState<boolean | null>(null);

  useEffect(() => {
    api
      .health()
      .then((h) => setMock(h.use_mock))
      .catch(() => setMock(null));
  }, []);

  return (
    <nav className="nav">
      <span className="brand">🌸 パーソナル肌ドック</span>
      {links.map((l) => (
        <Link
          key={l.href}
          href={l.href}
          className={pathname === l.href ? "active" : ""}
        >
          {l.label}
        </Link>
      ))}
      <span className="spacer" />
      {mock === null ? (
        <span className="badge">API: 未接続</span>
      ) : mock ? (
        <span className="badge mock">MOCK モード</span>
      ) : (
        <span className="badge live">実API接続</span>
      )}
    </nav>
  );
}
