"use client";

import { IconArrowLeft, IconDatabase, IconMoon, IconPlus, IconSun } from "@tabler/icons-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { cx } from "@/app/upload/lib/utils";

const NAV = [
  { href: "/upload", label: "Sources", icon: IconDatabase },
  { href: "/upload/new", label: "New source", icon: IconPlus },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    setTheme((document.documentElement.getAttribute("data-theme") as "light" | "dark") || "light");
  }, []);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* ignore */
    }
  };

  const isActive = (href: string) => (href === "/upload" ? pathname === "/upload" || /^\/upload\/(?!new)/.test(pathname) : pathname === href);

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="flex shrink-0 flex-row items-center gap-2 border-b bg-sidebar px-4 py-3 md:sticky md:top-0 md:h-screen md:w-60 md:flex-col md:items-stretch md:gap-1 md:border-b-0 md:border-r md:px-3 md:py-5">
        <div className="flex items-center gap-2.5 md:mb-5 md:px-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary-fill text-sm font-extrabold text-primary-ink">N</div>
          <div className="hidden leading-tight md:block">
            <div className="text-sm font-extrabold">Nanosoft</div>
            <div className="text-xs text-muted">Source Upload</div>
          </div>
        </div>

        <nav className="flex flex-1 gap-1 md:flex-col md:flex-none">
          <Link
            href="/"
            className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold text-muted transition-colors hover:bg-raised hover:text-text"
          >
            <IconArrowLeft size={17} />
            Back to chat
          </Link>
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cx(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold transition-colors",
                isActive(href) ? "bg-primary-soft text-primary" : "text-muted hover:bg-raised hover:text-text",
              )}
            >
              <Icon size={17} />
              {label}
            </Link>
          ))}
        </nav>

        <button
          onClick={toggleTheme}
          aria-label="Toggle theme"
          className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold text-muted transition-colors hover:bg-raised hover:text-text md:mt-auto"
        >
          {theme === "dark" ? <IconSun size={17} /> : <IconMoon size={17} />}
          <span className="hidden md:inline">{theme === "dark" ? "Light mode" : "Dark mode"}</span>
        </button>
      </aside>

      <main className="min-w-0 flex-1 px-4 py-6 md:px-10 md:py-8">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>
    </div>
  );
}
