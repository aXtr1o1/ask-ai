"use client";

import { IconMoon, IconSun } from "@tabler/icons-react";
import { useTheme } from "./useTheme";

export function ThemeToggle() {
  const { theme, toggleTheme, mounted } = useTheme();

  if (!mounted) return null;

  return (
    <button
      type="button"
      onClick={(event) => {
        const bounds = event.currentTarget.getBoundingClientRect();
        const isKeyboardActivation = event.detail === 0;
        toggleTheme({
          x: isKeyboardActivation ? bounds.left + bounds.width / 2 : event.clientX,
          y: isKeyboardActivation ? bounds.top + bounds.height / 2 : event.clientY,
        });
      }}
      className="theme-toggle-btn"
      aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
    >
      {theme === "dark" ? (
        <IconSun size={17} stroke={1.7} aria-hidden="true" />
      ) : (
        <IconMoon size={17} stroke={1.7} aria-hidden="true" />
      )}
      <span>Theme: {theme === "dark" ? "Dark mode" : "Light mode"}</span>
    </button>
  );
}
