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
    // The chat's global CSS locks html/body (overflow: hidden), so the upload pages scroll inside
    // their own full-height container instead of the document.
    <div className="schema-upload h-screen overflow-y-auto">
      <AppShell>{children}</AppShell>
    </div>
  );
}
