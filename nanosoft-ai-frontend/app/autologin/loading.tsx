export default function AutoLoginLoading() {
  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        background: "radial-gradient(ellipse at 50% 30%, #171717 0%, #0A0A0A 70%, #050505 100%)",
        color: "#ffffff",
        fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        padding: "24px",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          maxWidth: "420px",
          width: "100%",
          padding: "36px 28px",
          borderRadius: "20px",
          background: "rgba(25, 25, 25, 0.75)",
          border: "1px solid rgba(212, 175, 55, 0.35)",
          boxShadow: "0 20px 45px rgba(0, 0, 0, 0.6), 0 0 35px rgba(212, 175, 55, 0.12)",
          backdropFilter: "blur(14px)",
          textAlign: "center",
        }}
      >
        {/* Animated Gold Ring Spinner */}
        <div style={{ position: "relative", width: "64px", height: "64px", marginBottom: "24px" }}>
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              border: "3px solid rgba(212, 175, 55, 0.18)",
            }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              border: "3px solid transparent",
              borderTopColor: "var(--color-primary-strong)",
              borderRightColor: "var(--color-primary-strong)",
              animation: "spin 1s cubic-bezier(0.55, 0.15, 0.45, 0.85) infinite",
            }}
          />
        </div>

        <h2
          style={{
            fontSize: "20px",
            fontWeight: 600,
            color: "#ffffff",
            marginBottom: "8px",
            letterSpacing: "-0.01em",
          }}
        >
          Authenticating Workspace
        </h2>

        <p
          style={{
            fontSize: "14px",
            color: "#94a3b8",
            margin: "0 0 20px 0",
            lineHeight: 1.5,
          }}
        >
          Verifying your credentials and preparing your AI assistant...
        </p>

        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "8px",
            padding: "6px 14px",
            borderRadius: "9999px",
            background: "rgba(212, 175, 55, 0.12)",
            border: "1px solid rgba(212, 175, 55, 0.25)",
            fontSize: "12px",
            color: "var(--color-primary-strong)",
            fontWeight: 500,
          }}
        >
          <span
            style={{
              width: "6px",
              height: "6px",
              borderRadius: "50%",
              backgroundColor: "#22c55e",
              boxShadow: "0 0 8px #22c55e",
              animation: "pulse 2s infinite",
            }}
          />
          Connecting securely
        </div>
      </div>

      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
        @keyframes pulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.4; transform: scale(0.9); }
        }
      `}</style>
    </div>
  );
}
