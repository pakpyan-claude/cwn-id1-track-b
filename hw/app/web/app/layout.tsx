/**
 * B07 · root layout: แถบหัว (โลโก้ · เมนูตามบทบาท · ออกจากระบบ) + build-stamp ท้ายทุกหน้า
 */
import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { can } from "../lib/rules";
import { buildStamp } from "./api/_lib/data";
import BuildStamp from "./_components/BuildStamp";
import { ROLE_TH, currentSession } from "./_lib/page";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "VoiceOfCustomer",
  description: "แยกความรู้สึกข้อความลูกค้า · pos · neu · neg · q",
  icons: { icon: "/logo.png" },
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const session = await currentSession();
  const links: { href: string; label: string; ok: boolean }[] = session
    ? [
        { href: "/submit", label: "ส่งงาน", ok: can(session.role, "page:/submit") },
        { href: "/results", label: "ผล", ok: can(session.role, "page:/results") },
        { href: "/report", label: "รายงานรายวัน", ok: can(session.role, "page:/report") },
        { href: "/telemetry", label: "สถานะระบบ", ok: can(session.role, "page:/telemetry") },
      ]
    : [];
  return (
    <html lang="th">
      <body>
        <header className="topbar">
          <a href="/" className="brand">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/logo.png" alt="" width={32} height={32} />
            <span>VoiceOfCustomer</span>
          </a>
          <nav>
            {links.filter((l) => l.ok).map((l) => (
              <a key={l.href} href={l.href}>
                {l.label}
              </a>
            ))}
          </nav>
          <div className="who">
            {session ? (
              <>
                <span data-testid="current-user" data-role={session.role} data-unit={session.unit ?? ""}>
                  {session.username} · {ROLE_TH[session.role] ?? session.role}
                  {session.unit ? ` · ${session.unit}` : ""}
                </span>
                <form method="post" action="/api/auth/logout">
                  <button type="submit" data-testid="logout">
                    ออกจากระบบ
                  </button>
                </form>
              </>
            ) : (
              <a href="/login">เข้าสู่ระบบ</a>
            )}
          </div>
        </header>
        <main>{children}</main>
        <BuildStamp initial={buildStamp()} />
      </body>
    </html>
  );
}
