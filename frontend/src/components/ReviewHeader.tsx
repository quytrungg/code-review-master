import { Activity, ArrowLeft, CornerDownRight, ExternalLink, GitBranch, GitCommitHorizontal, Cpu, Loader2, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { WatchToggle } from "@/components/WatchToggle";
import { compactNumber, estimatedCost, formatDuration, relativeTime, shortSha } from "@/lib/utils";
import type { CodeReviewDetail } from "@/types";

const statusTone = (status: CodeReviewDetail["status"]) =>
  status === "applied"
    ? ("success" as const)
    : status === "failed"
      ? ("danger" as const)
      : status === "running"
        ? ("warning" as const)
        : status === "in_discussion"
          ? ("warning" as const)
          : ("accent" as const);

const statusLabel = (status: CodeReviewDetail["status"]) =>
  status === "applied"
    ? "Applied to GitHub"
    : status === "failed"
      ? "Failed"
      : status === "running"
        ? "Running"
        : status === "in_discussion"
          ? "In discussion"
          : "Draft";

export interface ReviewHeaderProps {
  review: CodeReviewDetail;
  /** Start a fresh review of the same pull request; the header stays presentational. */
  onRerun?: () => void;
  rerunning?: boolean;
}

export function ReviewHeader({ review, onRerun, rerunning = false }: ReviewHeaderProps) {
  return (
    <header className="space-y-3">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-xs text-inkMuted transition-colors hover:text-ink"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> All reviews
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <div className="flex min-w-0 items-center gap-2">
            <h1 className="truncate text-xl font-semibold tracking-tight">
              {review.pr_title ?? `Review #${review.id}`}
            </h1>
            <a
              href={review.pr_url}
              target="_blank"
              rel="noreferrer"
              title="Open the pull request on GitHub"
              aria-label="Open the pull request on GitHub"
              className="shrink-0 rounded-md p-1 text-inkMuted transition-colors hover:bg-surfaceMuted hover:text-accent"
            >
              <ExternalLink className="h-4 w-4" />
            </a>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-inkMuted">
            <span className="inline-flex items-center gap-1 font-mono">
              <GitBranch className="h-3.5 w-3.5" />
              {review.vcs === "gitlab" ? "GitLab" : "GitHub"} · {review.repo_full_name ?? "unknown repo"}
              {review.pr_number ? `#${review.pr_number}` : ""}
            </span>
            {review.parent_review_id ? (
              <Link
                to={`/reviews/${review.parent_review_id}`}
                className="inline-flex items-center gap-1 text-accent transition-colors hover:text-accentStrong"
                title={
                  review.trigger === "watch"
                    ? "This review covers only the commits added after that review."
                    : "This review repeats that one against the pull request's current head; that review is unchanged."
                }
              >
                <CornerDownRight className="h-3.5 w-3.5" />
                Continues review #{review.parent_review_id}
              </Link>
            ) : null}
            {review.commit_id ? (
              <span className="inline-flex items-center gap-1 font-mono">
                <GitCommitHorizontal className="h-3.5 w-3.5" />
                {shortSha(review.commit_id)}
              </span>
            ) : null}
            {review.model_used ? (
              <span className="inline-flex items-center gap-1">
                <Cpu className="h-3.5 w-3.5" /> {review.model_used}
              </span>
            ) : null}
            {review.usage && review.usage.calls > 0 ? (
              <span
                className="inline-flex items-center gap-1 font-mono"
                title="Model calls for this review. Cost is estimated from a local price table."
              >
                <Activity className="h-3.5 w-3.5" />
                {review.usage.calls} call{review.usage.calls === 1 ? "" : "s"} ·{" "}
                {compactNumber(review.usage.total_tokens)} tokens ·{" "}
                {estimatedCost(review.usage.estimated_cost_usd)} ·{" "}
                {formatDuration(review.usage.latency_ms)} total
              </span>
            ) : null}
            <span>· {relativeTime(review.created_at)}</span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {review.suggested_verdict ? (
            <Badge tone="accent">
              AI suggests {review.suggested_verdict}
              {review.confidence_percentage !== null ? ` · ${review.confidence_percentage}%` : ""}
            </Badge>
          ) : null}
          {review.trigger === "watch" ? <Badge tone="neutral">Delta review</Badge> : null}
          <Badge tone="neutral">
            <span title="Which review pass produced these findings — every comment it publishes carries the same turn.">
              Turn {review.turn_number}
            </span>
          </Badge>
          {review.verdict ? <Badge tone="neutral">{review.verdict}</Badge> : null}
          {review.github_review_url ? (
            <a href={review.github_review_url} target="_blank" rel="noreferrer">
              <Badge tone="success">
                <ExternalLink className="h-3 w-3" />{" "}
                {review.vcs === "gitlab" ? "View on GitLab" : "View on GitHub"}
              </Badge>
            </a>
          ) : null}
          <Badge tone={statusTone(review.status)}>{statusLabel(review.status)}</Badge>
        </div>
      </div>

      <div className="flex flex-wrap items-start justify-end gap-2">
        {onRerun ? (
          <Button
            variant="secondary"
            size="sm"
            onClick={onRerun}
            disabled={rerunning || review.status === "running"}
            title={
              review.status === "running"
                ? "This review is still running"
                : "Review this pull request again as a new review"
            }
          >
            {rerunning ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            Review again
          </Button>
        ) : null}
        <WatchToggle review={review} />
      </div>
    </header>
  );
}
