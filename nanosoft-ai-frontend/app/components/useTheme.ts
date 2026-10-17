"use client";

import { useState, useEffect } from "react";
import { flushSync } from "react-dom";

export type Theme = "light" | "dark";

export function useTheme() {
  const [theme, setTheme] = useState<Theme>("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    // Check localStorage first, then system preference
    const stored = localStorage.getItem("theme") as Theme | null;
    if (stored && (stored === "light" || stored === "dark")) {
      setTheme(stored);
      document.documentElement.setAttribute("data-theme", stored);
    } else {
      const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      const initialTheme = prefersDark ? "dark" : "light";
      setTheme(initialTheme);
      document.documentElement.setAttribute("data-theme", initialTheme);
    }
  }, []);

  const toggleTheme = (origin: { x: number; y: number }) => {
    const newTheme = theme === "dark" ? "light" : "dark";
    const root = document.documentElement;
    const applyTheme = () => {
      setTheme(newTheme);
      localStorage.setItem("theme", newTheme);
      root.setAttribute("data-theme", newTheme);
    };

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion || typeof document.startViewTransition !== "function") {
      applyTheme();
      return;
    }

    const x = Math.max(0, Math.min(origin.x, window.innerWidth));
    const y = Math.max(0, Math.min(origin.y, window.innerHeight));
    const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    root.style.setProperty("--theme-reveal-x", `${x}px`);
    root.style.setProperty("--theme-reveal-y", `${y}px`);
    root.style.setProperty("--theme-reveal-radius", `${radius}px`);

    document.startViewTransition(() => {
      flushSync(applyTheme);
    });
  };

  return { theme, toggleTheme, mounted };
}

