import { useEffect, useMemo, useState } from "react";
import { FileText, Loader2, Search } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Label, Textarea } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { api, ApiError } from "@/services/api";
import type { Foundation, SkillFileEntry, SkillPreview } from "@/types";

const MARKDOWN_CLASS =
  "space-y-2 text-xs leading-relaxed text-ink " +
  "[&_h1]:mt-3 [&_h1]:text-sm [&_h1]:font-semibold [&_h2]:mt-3 [&_h2]:text-xs [&_h2]:font-semibold " +
  "[&_h3]:mt-2 [&_h3]:font-semibold [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 " +
  "[&_code]:rounded [&_code]:bg-surfaceMuted [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono " +
  "[&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-canvas/70 [&_pre]:p-3 " +
  "[&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:border-border [&_td]:px-2 [&_td]:py-1 " +
  "[&_th]:border [&_th]:border-border [&_th]:px-2 [&_th]:py-1 [&_a]:text-accent [&_blockquote]:border-l-2 " +
  "[&_blockquote]:border-borderStrong [&_blockquote]:pl-3 [&_blockquote]:text-inkMuted";

/** Render a size, keeping the rule files' real magnitude visible (they are large). */
function size(chars: number): string {
  return chars >= 1000 ? `${(chars / 1000).toFixed(1)}k` : `${chars}`;
}

/**
 * Read the skill library without leaving the app (phase 68).
 *
 * Two questions, both previously answered in a terminal: what is in this foundation, and what would a
 * review of *these* changed files actually load (`tt` preview runs the same `load_bundle` the
 * pipeline does). Read-only — the folder stays the source of truth.
 */
export function SkillBrowser({
  foundation,
  foundations,
  onClose,
}: {
  foundation: string;
  /** Every foundation, so the preview can layer sets the way a review does. */
  foundations: Foundation[];
  onClose: () => void;
}) {
  const [tab, setTab] = useState<"files" | "preview">("files");
  const [files, setFiles] = useState<SkillFileEntry[]>([]);
  const [totalChars, setTotalChars] = useState(0);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState<string>("");
  const [raw, setRaw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadingFile, setLoadingFile] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [pathsInput, setPathsInput] = useState("");
  const [overlays, setOverlays] = useState<string[]>([]);
  const [preview, setPreview] = useState<SkillPreview | null>(null);

  useEffect(() => {
    let live = true;
    setBusy(true);
    api
      .getSkillFiles(foundation)
      .then((result) => {
        if (!live) return;
        setFiles(result.files);
        setTotalChars(result.total_chars);
        const first = result.files.find((item) => item.path === "SKILL.md") ?? result.files[0];
        if (first) void openFile(first.path);
      })
      .catch((err) => live && setError(err instanceof ApiError ? err.message : "Could not list files"))
      .finally(() => live && setBusy(false));
    return () => {
      live = false;
    };
    // `openFile` is stable enough for this one-shot load; re-running on it would refetch in a loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [foundation]);

  async function openFile(path: string) {
    setSelected(path);
    setLoadingFile(true);
    setError(null);
    try {
      const file = await api.getSkillFile(foundation, path);
      setContent(file.content);
    } catch (err) {
      setContent("");
      setError(err instanceof ApiError ? err.message : "Could not read that file");
    } finally {
      setLoadingFile(false);
    }
  }

  async function runPreview() {
    const paths = pathsInput
      .split(/[\n,]/)
      .map((line) => line.trim())
      .filter(Boolean);
    setBusy(true);
    setError(null);
    try {
      setPreview(await api.previewSkillBundle(foundation, paths, overlays));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not build the preview");
    } finally {
      setBusy(false);
    }
  }

  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return needle ? files.filter((item) => item.path.toLowerCase().includes(needle)) : files;
  }, [files, filter]);

  const selectedChars = files.find((item) => item.path === selected)?.chars ?? 0;
  const sets = foundations.filter((item) => item.id !== foundation);

  return (
    <Modal
      title={`Skill library — ${foundation}`}
      description="Read the rules that decide a review, and preview what a review of given files would load."
      width="max-w-5xl"
      onClose={onClose}
      footer={
        <>
          <span className="mr-auto text-[11px] text-inkMuted">
            {files.length} file(s) · {size(totalChars)} characters · read-only
          </span>
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </>
      }
    >
      <div className="flex items-center gap-1.5 text-xs">
        {(["files", "preview"] as const).map((value) => (
          <button
            key={value}
            type="button"
            onClick={() => setTab(value)}
            className={`rounded-full border px-3 py-1 transition-colors ${
              tab === value
                ? "border-accent/40 bg-accent/12 text-accent"
                : "border-border text-inkMuted hover:text-ink"
            }`}
          >
            {value === "files" ? "Files" : "Prompt preview"}
          </button>
        ))}
      </div>

      {error ? (
        <div className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-xs text-danger">
          {error}
        </div>
      ) : null}

      {tab === "files" ? (
        <div className="grid gap-3 md:grid-cols-[17rem_1fr]">
          <div className="space-y-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted" />
              <input
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                placeholder="Filter paths…"
                className="w-full rounded-lg border border-border bg-canvas/70 py-1.5 pl-7 pr-2 text-xs text-ink placeholder:text-inkMuted focus:border-accent focus:outline-none"
              />
            </div>
            <ul className="max-h-[26rem] space-y-0.5 overflow-y-auto pr-1">
              {busy && files.length === 0 ? (
                <li className="flex items-center gap-1.5 p-2 text-xs text-inkMuted">
                  <Loader2 className="h-3 w-3 animate-spin" /> Loading…
                </li>
              ) : null}
              {visible.map((item) => (
                <li key={item.path}>
                  <button
                    type="button"
                    onClick={() => void openFile(item.path)}
                    className={`flex w-full items-center gap-1.5 rounded-md px-2 py-1 text-left font-mono text-[11px] transition-colors ${
                      selected === item.path
                        ? "bg-accent/12 text-accent"
                        : "text-inkMuted hover:bg-surfaceMuted hover:text-ink"
                    }`}
                    title={item.path}
                  >
                    <FileText className="h-3 w-3 shrink-0" />
                    <span className="min-w-0 flex-1 truncate">{item.path}</span>
                    <span className="shrink-0 tabular-nums opacity-70">{size(item.chars)}</span>
                  </button>
                </li>
              ))}
              {!busy && visible.length === 0 ? (
                <li className="p-2 text-xs text-inkMuted">No file matches that filter.</li>
              ) : null}
            </ul>
          </div>

          <div className="flex min-h-[26rem] flex-col rounded-xl border border-border bg-canvas/40">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2">
              <code className="min-w-0 truncate text-[11px] text-inkMuted">
                {selected ?? "Select a file"}
                {selected ? ` · ${size(selectedChars)} chars` : ""}
              </code>
              <div className="flex items-center gap-1.5">
                {(["rendered", "raw"] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setRaw(value === "raw")}
                    className={`rounded-md border px-2 py-0.5 text-[11px] ${
                      (value === "raw") === raw
                        ? "border-accent/40 bg-accent/12 text-accent"
                        : "border-border text-inkMuted hover:text-ink"
                    }`}
                  >
                    {value === "raw" ? "Raw" : "Rendered"}
                  </button>
                ))}
              </div>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-3">
              {loadingFile ? (
                <p className="flex items-center gap-1.5 text-xs text-inkMuted">
                  <Loader2 className="h-3 w-3 animate-spin" /> Reading…
                </p>
              ) : raw ? (
                <pre className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-ink">
                  {content}
                </pre>
              ) : (
                <div className={MARKDOWN_CLASS}>
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="preview-paths">Changed file paths</Label>
            <Textarea
              id="preview-paths"
              value={pathsInput}
              onChange={(event) => setPathsInput(event.target.value)}
              rows={3}
              placeholder={"apps/hr-web-app/src/modules/reports/ReportCanvas/index.tsx\napp/models/report.rb"}
            />
            <p className="text-[11px] text-inkMuted">
              One per line. The preview runs the same loader a review does, so the file list, the order
              and the budget are what the model would actually read.
            </p>
          </div>

          {sets.length > 0 ? (
            <div className="space-y-1">
              <Label>Sets layered over this foundation</Label>
              <div className="flex flex-wrap gap-2">
                {sets.map((item) => (
                  <label
                    key={item.id}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-border px-2.5 py-1 text-[11px] text-inkMuted"
                  >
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
                      className="h-3 w-3 cursor-pointer accent-accent"
                    />
                    {item.id}
                  </label>
                ))}
              </div>
            </div>
          ) : null}

          <Button size="sm" onClick={() => void runPreview()} disabled={busy}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
            Build preview
          </Button>

          {preview ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge tone={preview.chars > preview.budget * 0.95 ? "warning" : "accent"}>
                  {preview.chars.toLocaleString()} / {preview.budget.toLocaleString()} chars
                </Badge>
                <Badge tone="neutral">{preview.included.length} included</Badge>
                <Badge tone={preview.skipped.length ? "warning" : "neutral"}>
                  {preview.skipped.length} over budget
                </Badge>
              </div>
              <div className="grid gap-2 md:grid-cols-2">
                <div>
                  <p className="mb-1 text-[11px] font-medium text-ink">Included</p>
                  <ul className="max-h-40 space-y-0.5 overflow-y-auto font-mono text-[11px] text-inkMuted">
                    {preview.included.map((path) => (
                      <li key={path} className="truncate">
                        {path}
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-1 text-[11px] font-medium text-ink">Skipped</p>
                  <ul className="max-h-40 space-y-0.5 overflow-y-auto font-mono text-[11px] text-inkMuted">
                    {preview.skipped.length === 0 ? (
                      <li>(nothing — the whole library fits)</li>
                    ) : (
                      preview.skipped.map((path) => (
                        <li key={path} className="truncate">
                          {path}
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              </div>
              <details className="rounded-lg border border-border bg-canvas/40 p-2">
                <summary className="cursor-pointer text-[11px] text-inkMuted">
                  The merged block the model receives
                </summary>
                <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-ink">
                  {preview.text}
                </pre>
              </details>
            </div>
          ) : null}
        </div>
      )}
    </Modal>
  );
}
