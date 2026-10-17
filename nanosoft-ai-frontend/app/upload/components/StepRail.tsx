"use client";

import { IconCheck } from "@tabler/icons-react";
import { WIZARD_STEPS, type WizardStepKey } from "@/app/upload/lib/constants";
import { cx } from "@/app/upload/lib/utils";

/** Sticky vertical step rail (collapses to a compact horizontal bar on small screens). */
export function StepRail({ current }: { current: WizardStepKey }) {
  const currentIndex = WIZARD_STEPS.findIndex((s) => s.key === current);

  return (
    <>
      {/* Desktop: sticky vertical rail */}
      <ol className="sticky top-8 hidden w-56 shrink-0 self-start lg:block">
        {WIZARD_STEPS.map((step, i) => {
          const done = i < currentIndex;
          const active = i === currentIndex;
          return (
            <li key={step.key} className="relative flex gap-3 pb-6 last:pb-0">
              {i < WIZARD_STEPS.length - 1 && (
                <span className={cx("absolute left-[13px] top-7 h-[calc(100%-1.75rem)] w-px", done ? "bg-primary-fill" : "bg-border-strong")} />
              )}
              <span
                className={cx(
                  "z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border text-xs font-bold",
                  done && "border-primary-fill bg-primary-fill text-primary-ink",
                  active && "border-primary-fill bg-surface text-primary ring-4 ring-ring",
                  !done && !active && "bg-surface text-muted",
                )}
              >
                {done ? <IconCheck size={14} stroke={3} /> : i + 1}
              </span>
              <div className="pt-0.5">
                <div className={cx("text-sm font-bold", active ? "text-text" : done ? "text-text" : "text-muted")}>{step.title}</div>
                <div className="text-xs text-muted">{step.hint}</div>
              </div>
            </li>
          );
        })}
      </ol>

      {/* Mobile / tablet: compact bar */}
      <div className="mb-5 lg:hidden">
        <div className="mb-2 flex items-center justify-between text-xs font-semibold text-muted">
          <span>
            Step {currentIndex + 1} of {WIZARD_STEPS.length}
          </span>
          <span className="text-text">{WIZARD_STEPS[currentIndex].title}</span>
        </div>
        <div className="flex gap-1">
          {WIZARD_STEPS.map((s, i) => (
            <span key={s.key} className={cx("h-1.5 flex-1 rounded-full", i <= currentIndex ? "bg-primary-fill" : "bg-raised")} />
          ))}
        </div>
      </div>
    </>
  );
}
