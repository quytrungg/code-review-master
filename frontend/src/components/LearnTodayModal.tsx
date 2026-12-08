import { useEffect, useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Label, Select } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { loadModelCatalog } from "@/lib/modelCatalog";
import { api, ApiError } from "@/services/api";
import type { Foundation, ModelOption, TodayLearning } from "@/types";

/**
 * Learn from today's reviews (phase 74).
 *
 * Collects the findings this account published today with the author's answer to each, asks the model
 * for rules and exact-match edits, and writes a suggestion file for `EH-POC/eh-skill-hub`. Applying the
 * edits is opt-in: the file is always produced, the library changes only when you say so.
 */
export function LearnTodayModal({
  foundations,
  onClose,
  onApplied,
}: {
  foundations: Foundation[];
  onClose: () => void;
  /** Called after an apply, so the page can refresh the file counts. */
  onApplied: (message: string) => void;
}) {
  const [models, setModels] = useState<ModelOption[]>([]);
  const [model, setModel] = useState("");
  const [foundation, setFoundation] = useState(
    foundations.find((item) => item.is_default)?.id ?? foundations[0]?.id ?? "code-review",
  );
  const [apply, setApply] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadingModels, setLoadingModels] = useState(true);
  const [result, setResult] = useState<TodayLearning | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    loadModelCatalog()
      .then((catalog) => {
        if (!live) return;
        setModels(catalog.models);
        setModel((current) => current || catalog.models.find((item) => item.available)?.id || "");
      })
      .catch((err) => {
        if (live) setError(err instanceof ApiError ? err.message : "Could not load models");
      })
      .finally(() => {
        if (live) setLoadingModels(false);
      });
    return () => {
      live = false;
    };
  }, []);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const learning = await api.learnToday(foundation, model, apply);
      setResult(learning);
      if (apply && learning.edits.some((edit) => edit.status === "applied")) {
        onApplied(
          `Learned from ${learning.reviewed} finding(s); ${learning.edits.length} file(s) updated.`,
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not learn from today's reviews");
    } finally {
      setBusy(false);
    }
  }

  const canRun = Boolean(model && foundation) && !busy;

  return (
    <Modal
      title="Learn from today's reviews"
      description="What reviewers said on your published findings today — accepted, declined with the reason, or no reply — turned into rules, plus a suggestion file for the shared hub skill."
      width="max-w-3xl"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Close
          </Button>
          <Button onClick={() => void run()} disabled={!canRun}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            {result ? "Run again" : "Learn"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="learn-model">Model</Label>
            <Select
              id="learn-model"
              value={model}
              onChange={(event) => setModel(event.target.value)}
              disabled={busy}
            >
              {model && !models.some((item) => item.id === model) ? (
                <option value={model}>{model}</option>
              ) : null}
              {models.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                  {option.available ? "" : ` (${option.note ?? "unavailable"})`}
                </option>
              ))}
            </Select>
            {loadingModels ? (
              <p className="text-[11px] text-inkMuted">Checking which models are available…</p>
            ) : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="learn-foundation">Improve this foundation</Label>
            <Select
              id="learn-foundation"
              value={foundation}
              onChange={(event) => setFoundation(event.target.value)}
              disabled={busy}
            >
              {foundations.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.id}
                  {item.is_default ? " (default)" : ""}
                </option>
              ))}
            </Select>
          </div>
        </div>

        <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-border bg-canvas/40 px-3 py-2">
          <input
            type="checkbox"
            checked={apply}
            onChange={(event) => setApply(event.target.checked)}
            disabled={busy}
            className="mt-0.5 h-3.5 w-3.5 cursor-pointer accent-accent"
          />
          <span className="space-y-0.5">
            <span className="block text-xs font-medium text-ink">Apply the edits to this foundation</span>
            <span className="block text-[11px] text-inkMuted">
              Off by default: you see the proposed files first. Either way the hub suggestion is written
              to <code>docs/suggestions/</code> — a file, never a pull request.
            </span>
          </span>
        </label>

        {error ? (
          <div className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-xs text-danger">
            {error}
          </div>
        ) : null}

        {result ? (
          <div className="space-y-3 rounded-xl border border-border bg-canvas/40 p-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="neutral">{result.day}</Badge>
              <Badge tone="accent">{result.reviewed} findings</Badge>
              <Badge tone="success">{result.accepted} accepted</Badge>
              <Badge tone={result.declined ? "warning" : "neutral"}>{result.declined} declined</Badge>
              {result.unanswered ? <Badge tone="neutral">{result.unanswered} no reply</Badge> : null}
            </div>

            <p className="text-[11px] text-inkMuted">
              Each count is the reviewer&apos;s own answer on the pull request — a decline is a
              <code> Declined. </code>reply with its reason, not a silence.
            </p>

            {result.verdicts.length ? (
              <div className="space-y-1">
                <p className="text-[11px] font-medium text-ink">What they said</p>
                <ul className="space-y-0.5 text-[11px] text-inkMuted">
                  {result.verdicts.map((verdict) => (
                    <li key={`${verdict.file_path}:${verdict.line_number}:${verdict.outcome}`}>
                      <span
                        className={
                          verdict.outcome === "declined" ? "text-warning" : "text-success"
                        }
                      >
                        {verdict.outcome}
                      </span>{" "}
                      <span className="font-mono text-ink">
                        {verdict.file_path}:{verdict.line_number}
                      </span>{" "}
                      — {verdict.answer}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {result.lessons.length ? (
              <div className="space-y-1">
                <p className="text-[11px] font-medium text-ink">Lessons</p>
                <ul className="list-disc space-y-1 pl-5 text-[11px] text-inkMuted">
                  {result.lessons.map((lesson, index) => (
                    <li key={index}>
                      <span className="text-ink">{lesson.rule}</span>
                      {lesson.evidence ? ` — ${lesson.evidence}` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-[11px] text-inkMuted">No lesson cleared the evidence bar today.</p>
            )}

            <div className="space-y-1">
              <p className="text-[11px] font-medium text-ink">Edits</p>
              {result.edits.length ? (
                <ul className="space-y-0.5 font-mono text-[11px] text-inkMuted">
                  {result.edits.map((edit) => (
                    <li key={edit.file}>
                      {edit.file} · {edit.status}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[11px] text-inkMuted">The library already says what today taught.</p>
              )}
            </div>

            {result.suggestion_path ? (
              <div className="space-y-1">
                <p className="text-[11px] font-medium text-ink">Hub suggestion</p>
                <code className="block truncate text-[11px] text-accent">{result.suggestion_path}</code>
                <p className="text-[11px] text-inkMuted">
                  Review it, then copy the parts you agree with into <code>EH-POC/eh-skill-hub</code> — it
                  was not pushed.
                </p>
              </div>
            ) : null}

            {result.warnings.length ? (
              <ul className="space-y-0.5 text-[11px] text-warning">
                {result.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
