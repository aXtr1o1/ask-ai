"use client";

import React from "react";
import { IconDatabase, IconSparkles, IconLock } from "@tabler/icons-react";

interface MigrationLoadingOverlayProps {
  theme?: "dark" | "light";
  clientName?: string;
  userName?: string;
}

export default function MigrationLoadingOverlay({
  theme = "dark",
  clientName,
  userName,
}: MigrationLoadingOverlayProps) {
  const isDark = theme === "dark";

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 99999,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: isDark ? "rgba(10, 10, 10, 0.94)" : "rgba(252, 231, 243, 0.92)",
        backdropFilter: "blur(18px)",
        WebkitBackdropFilter: "blur(18px)",
        padding: "20px",
        fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
      }}
    >
      <div
        style={{
          position: "relative",
          maxWidth: "480px",
          width: "100%",
          padding: "40px 32px",
          borderRadius: "24px",
          background: isDark
            ? "linear-gradient(145deg, rgba(26, 26, 26, 0.9) 0%, rgba(15, 15, 15, 0.95) 100%)"
            : "linear-gradient(145deg, rgba(255, 255, 255, 0.95) 0%, rgba(250, 248, 245, 0.98) 100%)",
          border: isDark
            ? "1px solid rgba(212, 175, 55, 0.4)"
            : "1px solid rgba(212, 175, 55, 0.45)",
          boxShadow: isDark
            ? "0 25px 50px -12px rgba(0, 0, 0, 0.8), 0 0 40px rgba(212, 175, 55, 0.15)"
            : "0 25px 50px -12px rgba(175, 140, 80, 0.25), 0 0 30px rgba(212, 175, 55, 0.15)",
          textAlign: "center",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
        }}
      >
        {/* Animated Icon Ring */}
        <div
          style={{
            position: "relative",
            width: "80px",
            height: "80px",
            marginBottom: "24px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {/* Outer Pulsing Glow */}
          <div
            style={{
              position: "absolute",
              inset: "-8px",
              borderRadius: "50%",
              background: "radial-gradient(circle, rgba(212, 175, 55, 0.3) 0%, transparent 70%)",
              animation: "goldPulse 2.5s ease-in-out infinite",
            }}
          />

          {/* Rotating Spinner Ring */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              border: "3px solid transparent",
              borderTopColor: "var(--color-primary-strong)",
              borderRightColor: "var(--color-primary-strong)",
              borderBottomColor: "rgba(212, 175, 55, 0.2)",
              animation: "spin 1.2s cubic-bezier(0.5, 0.1, 0.5, 0.9) infinite",
            }}
          />

          {/* Center Icon */}
          <div
            style={{
              width: "56px",
              height: "56px",
              borderRadius: "50%",
              background: isDark ? "rgba(35, 35, 35, 0.9)" : "rgba(245, 240, 230, 0.9)",
              border: "1px solid rgba(212, 175, 55, 0.3)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "var(--color-primary-strong)",
              boxShadow: "0 4px 12px rgba(0, 0, 0, 0.2)",
            }}
          >
            <IconDatabase size={28} stroke={1.75} />
          </div>
        </div>

        {/* Heading */}
        <h2
          style={{
            fontSize: "22px",
            fontWeight: 700,
            color: isDark ? "#ffffff" : "#1f2937",
            margin: "0 0 10px 0",
            letterSpacing: "-0.02em",
          }}
        >
          Initial Setup in Progress
        </h2>

        {/* Subtitle / Description */}
        <p
          style={{
            fontSize: "14px",
            lineHeight: 1.6,
            color: isDark ? "#94a3b8" : "#4b5563",
            margin: "0 0 24px 0",
            maxWidth: "380px",
          }}
        >
          We are synchronizing your organization&apos;s assets, facilities, bookings, and records for the first time.
        </p>

        {/* Status Chip */}
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "10px",
            padding: "8px 18px",
            borderRadius: "9999px",
            background: isDark ? "rgba(212, 175, 55, 0.14)" : "rgba(212, 175, 55, 0.2)",
            border: "1px solid rgba(212, 175, 55, 0.4)",
            fontSize: "13px",
            fontWeight: 600,
            color: isDark ? "var(--color-primary-strong)" : "var(--color-primary-strong)",
            marginBottom: "24px",
          }}
        >
          <span
            style={{
              width: "8px",
              height: "8px",
              borderRadius: "50%",
              backgroundColor: "#22c55e",
              boxShadow: "0 0 10px #22c55e",
              animation: "greenPulse 1.8s infinite",
            }}
          />
          Syncing records with SmartFM...
        </div>

        {/* Lock note */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            fontSize: "12px",
            color: isDark ? "#64748b" : "#6b7280",
            background: isDark ? "rgba(255, 255, 255, 0.03)" : "rgba(0, 0, 0, 0.03)",
            padding: "8px 16px",
            borderRadius: "12px",
            border: isDark ? "1px solid rgba(255, 255, 255, 0.06)" : "1px solid rgba(0, 0, 0, 0.06)",
          }}
        >
          <IconLock size={15} stroke={1.8} style={{ color: "var(--color-primary-strong)" }} />
          <span>Chat access will unlock automatically as soon as setup completes</span>
        </div>
      </div>

      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
        @keyframes goldPulse {
          0%, 100% { transform: scale(1); opacity: 0.5; }
          50% { transform: scale(1.15); opacity: 0.8; }
        }
        @keyframes greenPulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.3; transform: scale(0.85); }
        }
      `}</style>
    </div>
  );
}
