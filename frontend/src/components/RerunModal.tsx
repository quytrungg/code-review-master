import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Label, Select } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { api, ApiError } from "@/services/api";
import { loadModelCatalog } from "@/lib/modelCatalog";
import type { CodeReviewDetail, ModelOption } from "@/types";

/**
 * Start a re-run with a deliberate model choice (phase 66).
 *
 * Without this, a re-run silently spent the source review's model. The dialog defaults to that model
 * — the common case is "same again" — but lets the reviewer spend more or less, and carries the audit
 * switch for the findings the previous review declined.
 */
export function RerunModal({
  review,
  onClose,
  onStarted,
}: {
  review: CodeReviewDetail;
  onClose: () => void;
  /** Called with the new review's id once the backend accepted the re-run. */
  onStarted: (reviewId: number) => void;
}) {
  const [models, setModels] = useState<ModelOption[]>([]);
  const [model, setModel] = useState(review.model_used ?? "");
  const [audit, setAudit] = useState(true);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    // Phase 70: a cached catalogue, so opening the dialog is instant; the request is shared with any
    // other dialog that wants it at the same time.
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
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, []);

  const selected = models.find((item) => item.id === model);
  // The review's own model is already known, so a slow catalogue must not block starting: the API
  // validates the id (422) and the dialog shows the message if it cannot be spent.
  const canStart = Boolean(model) && (loading || Boolean(selected?.available)) && !busy;

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const created = await api.rerunReview(review.id, { model, auditDeclines: audit });
      onStarted(created.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start the review again");
      setBusy(false);
    }
  }

  return (
    <Modal
      title="Review this pull request again"
      description="A new review of the same pull request, linked to this one. This review is left as it is."
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => void start()} disabled={!canStart}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
            Start review
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <div className="space-y-2">
          <Label htmlFor="rerun-model">Model</Label>
          <Select
            id="rerun-model"
            value={model}
            onChange={(event) => setModel(event.target.value)}
            disabled={busy}
          >
            {/* The review's model is shown even before the catalogue arrives, so the select is never
                blank on a slow probe. */}
            {model && !models.some((option) => option.id === model) ? (
              <option value={model}>{model}</option>
            ) : null}
            {models.map((option) => (
              <option key={option.id} value={option.id}>
                {option.label}
                {option.available ? "" : ` (${option.note ?? "unavailable"})`}
              </option>
            ))}
          </Select>
          <p className="text-[11px] text-inkMuted">
            {loading
              ? "Checking which models are available… you can start with this one already."
              : "Defaults to the model this review used. The re-run spends on this one instead."}
          </p>
        </div>

        <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-border bg-canvas/40 px-3 py-2">
          <input
            type="checkbox"
            checked={audit}
            onChange={(event) => setAudit(event.target.checked)}
            disabled={busy}
            className="mt-0.5 h-3.5 w-3.5 cursor-pointer accent-accent"
          />
          <span className="space-y-0.5">
            <span className="block text-xs font-medium text-ink">Re-check declined findings</span>
            <span className="block text-[11px] text-inkMuted">
              For every finding this review declined, the new one says whether the decline was right,
              should be reopened, or is unclear. Accepted findings and files no longer in the diff are
              skipped.
            </span>
          </span>
        </label>

        {error ? (
          <div className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-xs text-danger">
            {error}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
