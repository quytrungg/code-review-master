import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import type { DeclineAuditRow } from "@/types";

const OUTCOME: Record<
  DeclineAuditRow["outcome"],
  { label: string; tone: "success" | "danger" | "neutral"; blurb: string }
> = {
  correct: {
    label: "Decline was right",
    tone: "success",
    blurb: "The earlier finding did not stand.",
  },
  reopen: {
    label: "Reopen",
    tone: "danger",
    blurb: "Still a problem at the current head — the decline was a mistake.",
  },
  unclear: {
    label: "Unclear",
    tone: "neutral",
    blurb: "The evidence does not settle it; judge it yourself.",
  },
};

/**
 * What the re-run made of the previous review's declines (phase 66).
 *
 * Advisory: nothing here publishes or re-files a finding. It exists so the reviewer can see which
 * declines held up and which were wrong, with the reason the model gave.
 */
export function DeclineAuditCard({ rows }: { rows: DeclineAuditRow[] }) {
  const counts = rows.reduce(
    (acc, row) => ({ ...acc, [row.outcome]: (acc[row.outcome] ?? 0) + 1 }),
    {} as Partial<Record<DeclineAuditRow["outcome"], number>>,
  );

  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-ink">Decline audit</h3>
        <div className="flex flex-wrap items-center gap-2">
          {(["correct", "reopen", "unclear"] as const)
            .filter((key) => counts[key])
            .map((key) => (
              <Badge key={key} tone={OUTCOME[key].tone}>
                {counts[key]} {OUTCOME[key].label.toLowerCase()}
              </Badge>
            ))}
        </div>
      </div>
      <p className="text-[11px] text-inkMuted">
        Each finding the previous review declined, judged against the code in this review. Advisory —
        reopen one by accepting a finding here.
      </p>
      <ul className="space-y-2.5">
        {rows.map((row) => (
          <li key={row.thread_id} className="space-y-1 border-t border-border pt-2.5 first:border-0 first:pt-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={OUTCOME[row.outcome]?.tone ?? "neutral"}>
                {OUTCOME[row.outcome]?.label ?? row.outcome}
              </Badge>
              <code className="text-[11px] text-inkMuted">
                {row.file_path}:{row.line_number}
                {row.source_turn ? ` · turn ${row.source_turn}` : ""}
              </code>
            </div>
            <p className="text-xs text-ink">{row.finding}</p>
            <p className="text-[11px] text-inkMuted">{row.reason}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}
