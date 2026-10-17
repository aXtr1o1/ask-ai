import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { AppShell } from "./components/AppShell";

export const metadata: Metadata = {
  title: "Schema Breakdown | Ask AI",
  description: "Upload data sources and review their schemas for Ask AI.",
};

export default function UploadLayout({ children }: { children: ReactNode }) {
  return (
    <div className="schema-upload">
      <AppShell>{children}</AppShell>
    </div>
  );
}
