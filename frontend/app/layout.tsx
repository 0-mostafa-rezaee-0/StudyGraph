import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "StudyGraph Agent",
  description: "A study-planning agent with self-checks and a human approval step.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topbar">
          <span className="brand">StudyGraph Agent</span>
          <span className="muted small">plan → generate → verify → you approve</span>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
