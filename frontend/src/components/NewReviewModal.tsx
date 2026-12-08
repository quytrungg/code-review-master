import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Layers, Loader2, Play } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { api, ApiError } from "@/services/api";
import { loadModelCatalog } from "@/lib/modelCatalog";
import type { Foundation, ModelOption } from "@/types";

const PROVIDER_LABEL: Record<ModelOption["provider"], string> = {
  claude: "claude",
  openai: "openai",
  opencode: "opencode",
  "ollama-cloud": "ollama cloud",
  "ollama-local": "local",
};

/**
 * The dialog behind the reviews page's "New code review" button. Owns the catalog and the
 * create-review call; the page only owns open/close state.
 */
export function NewReviewModal({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [prUrl, setPrUrl] = useState("");
  const [model, setModel] = useState("");
  const [models, setModels] = useState<ModelOption[]>([]);
  const [foundations, setFoundations] = useState<Foundation[]>([]);
  const [foundation, setFoundation] = useState("");
  const [defaultFoundation, setDefaultFoundation] = useState("code-review");
  // Phase 64: a review can name the problem without prescribing a fix.
  const [includeFix, setIncludeFix] = useState(true);
  // Phase 65: small rule folders layered over the chosen foundation.
  const [overlays, setOverlays] = useState<string[]>([]);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCatalog = useCallback(async () => {
    setLoadingCatalog(true);
    setCatalogError(null);
    try {
      const [catalog, skills] = await Promise.all([loadModelCatalog(), api.listSkills()]);
      setModels(catalog.models);
      setFoundations(skills.foundations);
      setDefaultFoundation(skills.default);
      setFoundation((current) => current || skills.default);
      const firstUsable = catalog.models.find((option) => option.available);
      setModel((current) => current || firstUsable?.id || "");
    } catch (err) {
      setCatalogError(err instanceof ApiError ? err.message : "Could not load models and skills");
    } finally {
      setLoadingCatalog(false);
    }
  }, []);

  useEffect(() => {
    void loadCatalog();
  }, [loadCatalog]);

  async function start() {
    setStarting(true);
    setError(null);
    try {
      const review = await api.createReview(prUrl.trim(), model, foundation, includeFix, overlays);
      navigate(`/reviews/${review.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to start the review");
      setStarting(false);
    }
  }

  const selected = models.find((option) => option.id === model);
  const selectedFoundation = foundations.find((item) => item.id === foundation);
  // A set cannot be layered over itself: the base is chosen above, so it is not offered here.
  const availableSets = foundations.filter((item) => item.id !== foundation);
  const canStart = Boolean(prUrl.trim() && model && selected?.available && foundation) && !starting;

  return (
    <Modal
      title="New code review"
      description="Paste a pull-request URL. Progress streams live once the review starts."
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={starting}>
            Cancel
          </Button>
          <Button onClick={() => void start()} disabled={!canStart}>
            {starting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {starting ? "Starting…" : "Start review"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="pr-url">Pull request URL</Label>
            <Badge tone="accent">
              <Layers className="h-3 w-3" />
              {selectedFoundation?.file_count ?? 0} skill file(s)
            </Badge>
          </div>
          <Input
            id="pr-url"
            placeholder="https://github.com/owner/repo/pull/123"
            value={prUrl}
            onChange={(event) => setPrUrl(event.target.value)}
            disabled={starting}
            autoFocus
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="model">Model</Label>
          {loadingCatalog ? (
            <div className="flex h-10 items-center gap-2 text-xs text-inkMuted">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading models…
            </div>
          ) : (
            <Select
              id="model"
              value={model}
              onChange={(event) => setModel(event.target.value)}
              disabled={starting || models.length === 0}
            >
              {model === "" ? (
                <option value="">{models.length === 0 ? "No providers configured" : "Select a model"}</option>
              ) : null}
              {models.map((option) => (
                <option key={option.id} value={option.id} disabled={!option.available}>
                  {option.label} · {PROVIDER_LABEL[option.provider]}
                  {option.available ? "" : ` (${option.note ?? "unavailable"})`}
                </option>
              ))}
            </Select>
          )}
        </div>

        <div className="space-y-2">
          <Label htmlFor="foundation">Skill foundation</Label>
          <Select
            id="foundation"
            value={foundation}
            onChange={(event) => {
              const next = event.target.value;
              setFoundation(next);
              // The base moved: a set can no longer be layered over the one it just became.
              setOverlays((current) => current.filter((id) => id !== next));
            }}
            disabled={starting || foundations.length === 0}
          >
            {foundations.map((item) => (
              <option key={item.id} value={item.id}>
                {item.id}
                {item.id === defaultFoundation ? " (default)" : ""} · {item.file_count} file(s)
              </option>
            ))}
          </Select>
        </div>

        {availableSets.length > 0 ? (
          <div className="space-y-1.5">
            <Label>Additional skill sets</Label>
            <p className="text-[11px] text-inkMuted">
              Layered over the foundation and merged when the prompt is built: a set replaces a base
              file with the same path and adds the rest, so a few local rules need no copy of the
              library.
            </p>
            <div className="space-y-1 rounded-lg border border-border bg-canvas/40 px-3 py-2">
              {availableSets.map((item) => (
                <label key={item.id} className="flex cursor-pointer items-start gap-2">
                  <input
                    type="checkbox"
                    checked={overlays.includes(item.id)}
                    onChange={(event) =>
                      setOverlays((current) =>
                        event.target.checked
                          ? [...current, item.id]
                          : current.filter((id) => id !== item.id),
                      )
                    }
                    disabled={starting}
                    className="mt-0.5 h-3.5 w-3.5 cursor-pointer accent-accent"
                  />
                  <span className="text-[11px] text-ink">
                    {item.id} · {item.file_count} file(s)
                  </span>
                </label>
              ))}
            </div>
          </div>
        ) : null}

        <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-border bg-canvas/40 px-3 py-2">
          <input
            type="checkbox"
            checked={includeFix}
            onChange={(event) => setIncludeFix(event.target.checked)}
            disabled={starting}
            className="mt-0.5 h-3.5 w-3.5 cursor-pointer accent-accent"
          />
          <span className="space-y-0.5">
            <span className="block text-xs font-medium text-ink">Include fix suggestions</span>
            <span className="block text-[11px] text-inkMuted">
              When off, findings state the problem and why it matters, without proposing a fix or
              pasting code — you decide the remedy. Applies to the comments this review writes.
            </span>
          </span>
        </label>

        {catalogError ? (
          <p className="flex items-center gap-1.5 text-xs text-danger">
            <AlertTriangle className="h-3.5 w-3.5" /> {catalogError}
          </p>
        ) : models.length === 0 && !loadingCatalog ? (
          <p className="text-xs text-inkMuted">
            No models available. Add an Ollama Cloud key, a Claude key, or point at a local Ollama
            daemon in Settings, then reopen this dialog.
          </p>
        ) : null}

        {error ? (
          <div className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-xs text-danger">
            {error}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
