"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { confirmSemantics, discoverSource, markReviewed, runSemanticAnalysis, saveSource } from "@/lib/api";
import type { WizardStepKey } from "@/lib/constants";
import type { Source } from "@/lib/types";
import { ErrorNote, PageHeader } from "../components/ui";
import { StepRail } from "../components/StepRail";
import { ConfirmSaveScreen } from "./ConfirmSaveScreen";
import { DiscoveryReviewScreen } from "./DiscoveryReviewScreen";
import { ProgressScreen } from "./ProgressScreen";
import { SemanticReviewScreen } from "./SemanticReviewScreen";
import { SourceInputScreen } from "./SourceInputScreen";

/** Orchestrates the six-step Schema Breakdown flow. Each screen is self-contained; this only wires them together. */
export function NewSourceWizard() {
  const [step, setStep] = useState<WizardStepKey>("ingest");
  const [source, setSource] = useState<Source | null>(null);
  const [progress, setProgress] = useState({ label: "", pct: 0 });
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  const fail = (message: string, backTo: WizardStepKey) => {
    setError(message);
    setStep(backTo);
  };

  const handleIngest = async (uploaded: Source) => {
    setError("");
    setSource(uploaded);
    setStep("discover");
    try {
      const discovered = await discoverSource(uploaded);
      if (discovered.modules.length === 0) throw new Error("No modules were found in this source.");
      setSource(discovered);
      setStep("review1");
    } catch (e) {
      fail(e instanceof Error ? e.message : "Discovery failed.", "ingest");
    }
  };

  const handleReview1 = async () => {
    if (!source) return;
    setError("");
    setProgress({ label: "Starting", pct: 0 });
    setStep("analyze");
    try {
      const reviewed = await markReviewed(source);
      const analyzed = await runSemanticAnalysis(reviewed, (label, pct) => setProgress({ label, pct }));
      setSource(analyzed);
      setStep("review2");
    } catch (e) {
      fail(e instanceof Error ? e.message : "Analysis failed.", "review1");
    }
  };

  const handleReview2 = async () => {
    if (!source) return;
    setSource(await confirmSemantics(source));
    setStep("save");
  };

  const handleSave = async () => {
    if (!source) return;
    setSaving(true);
    setProgress({ label: "Starting", pct: 0 });
    try {
      const done = await saveSource(source, (label, pct) => setProgress({ label, pct }));
      setSource(done);
      setSaved(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PageHeader title="New source" subtitle="Ingest a data source, review what was discovered, then confirm the AI-generated metadata." />
      <div className="flex gap-10">
        <StepRail current={step} />
        <div className="min-w-0 flex-1">
          {error && (
            <div className="mb-4">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          <AnimatePresence mode="wait">
            <motion.div
              key={`${step}-${saving}`}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
            >
              {step === "ingest" && <SourceInputScreen onSubmit={handleIngest} />}

              {step === "discover" && (
                <ProgressScreen title="Discovering structure" subtitle="Reading modules, fields, data types and sample rows." label="Scanning source" />
              )}

              {step === "review1" && source && (
                <DiscoveryReviewScreen source={source} onChange={setSource} onContinue={handleReview1} onBack={() => setStep("ingest")} />
              )}

              {step === "analyze" && (
                <ProgressScreen title="Analyzing with AI" subtitle="Generating names, descriptions, enums, mandatory fields and relationships." label={progress.label} pct={progress.pct} />
              )}

              {step === "review2" && source && (
                <SemanticReviewScreen source={source} onChange={setSource} onConfirm={handleReview2} onBack={() => setStep("review1")} />
              )}

              {step === "save" && source &&
                (saving ? (
                  <ProgressScreen title="Saving source" subtitle="Persisting metadata and records." label={progress.label} pct={progress.pct} />
                ) : (
                  <ConfirmSaveScreen source={source} saved={saved} onSave={handleSave} onBack={() => setStep("review2")} />
                ))}
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}
