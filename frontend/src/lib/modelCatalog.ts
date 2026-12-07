import { api } from "@/services/api";
import type { ModelCatalog } from "@/types";

/**
 * One model catalogue per minute, shared by every dialog (phase 70).
 *
 * `GET /api/models` is not free: the backend probes each provider to learn what is available. Dialogs
 * were calling it on every open, so the model select sat empty for as long as the slowest probe took —
 * while the model the dialog was going to use was already known. This keeps one request in flight,
 * serves it briefly to everyone, and lets a caller force a refresh after changing a key.
 */

const TTL_MS = 60_000;

let cached: { at: number; value: ModelCatalog } | null = null;
let inFlight: Promise<ModelCatalog> | null = null;

/** The catalogue, from cache when it is fresh; callers share one request while it is loading. */
export function loadModelCatalog(force = false): Promise<ModelCatalog> {
  const fresh = cached && Date.now() - cached.at < TTL_MS;
  if (!force && fresh && cached) return Promise.resolve(cached.value);
  if (!force && inFlight) return inFlight;

  inFlight = api
    .listModels()
    .then((value) => {
      cached = { at: Date.now(), value };
      return value;
    })
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

/** Forget the catalogue — call after saving a key or testing a connection, which changes availability. */
export function invalidateModelCatalog(): void {
  cached = null;
  inFlight = null;
}
