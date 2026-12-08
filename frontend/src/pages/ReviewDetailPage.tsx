import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Check, FileSearch, Loader2, RefreshCw, RotateCw, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { CodeSnippetBox } from "@/components/CodeSnippetBox";
import { CommentBox } from "@/components/CommentBox";
import { ComparisonPanel } from "@/components/ComparisonPanel";
import { DeclineAuditCard } from "@/components/DeclineAuditCard";
import { IngestProgress } from "@/components/IngestProgress";
import { PushBackLessonModal } from "@/components/PushBackLessonModal";
import { RerunModal } from "@/components/RerunModal";
import { VerdictPushBackModal } from "@/components/VerdictPushBackModal";
import { ReviewHeader } from "@/components/ReviewHeader";
import { SeenBefore } from "@/components/SeenBefore";
import { SplitPane } from "@/components/SplitPane";
import { StickyActionBar } from "@/components/StickyActionBar";
import { ThreadFilterBar, type FilterCounts, type ThreadFilter } from "@/components/ThreadFilterBar";
import { WarningsBanner } from "@/components/WarningsBanner";
import { useDiscussionStream } from "@/hooks/useDiscussionStream";
import { useReviewDrafts } from "@/hooks/useReviewDrafts";
import { applyButtonLabel, pendingApplyCount } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { CodeReviewDetail, ReviewVerdict, RoundDecision } from "@/types";

export function ReviewDetailPage() {
  const { id } = useParams();
  const reviewId = Number(id);

  const [review, setReview] = useState<CodeReviewDetail | null>(null);
  /** Phase 66: the dialog chooses the model and whether the old declines are re-checked. */
  const [rerunOpen, setRerunOpen] = useState(false);

  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [verdict, setVerdict] = useState<ReviewVerdict>("COMMENT");

  const [filter, setFilter] = useState<ThreadFilter>("all");
  const [syncing, setSyncing] = useState(false);
  const [decidingRoundId, setDecidingRoundId] = useState<number | null>(null);
  // Bulk selection: round ids, because a round is the thing a decision acts on.
  const [bulkSelected, setBulkSelected] = useState<Set<number>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [applying, setApplying] = useState(false);
  const [threadErrors, setThreadErrors] = useState<Record<number, string>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [applyWarnings, setApplyWarnings] = useState<string[]>([]);
  // Beta features (Settings): push-back lessons. `null` until the settings load.
  const [lessonsEnabled, setLessonsEnabled] = useState<boolean | null>(null);
  const [uploadsEnabled, setUploadsEnabled] = useState(false);
  const [pendingPushBack, setPendingPushBack] = useState<{ roundId: number; threadId: number } | null>(null);
  // The verdict-level push-back: a comment box, then the model's answer.
  const [verdictPushBackOpen, setVerdictPushBackOpen] = useState(false);

  const { drafts, setDraft, clearDrafts, pendingIds, pendingCount } = useReviewDrafts();
  const discussion = useDiscussionStream();
  const codeRefs = useRef<Record<number, HTMLDivElement | null>>({});

  const load = useCallback(async () => {
    if (!Number.isFinite(reviewId)) {
      setNotFound(true);
      setLoading(false);
      return;
    }
    setLoading(true);
    setLoadError(null);
    setNotFound(false);
    try {
      const data = await api.getReview(reviewId);
      setReview(data);
      setVerdict(data.verdict ?? "COMMENT");
      if (data.has_unread) {
        // Opening the workspace is the acknowledgement; a failure must not break the page, so
        // the notification simply survives to the next visit.
        try {
          await api.markReviewSeen(reviewId);
        } catch {
          /* best-effort */
        }
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) setNotFound(true);
      else setLoadError(error instanceof ApiError ? error.message : "Failed to load the review");
    } finally {
      setLoading(false);
    }
  }, [reviewId]);

  useEffect(() => {
    void load();
  }, [load]);

  // Beta features and the skill-upload capability decide whether Push back opens the
  // lesson modal, and whether it can save or only offer copy-to-clipboard.
  useEffect(() => {
    let cancelled = false;
    Promise.all([api.getSettings(), api.listSkills()])
      .then(([settings, skills]) => {
        if (cancelled) return;
        setLessonsEnabled(Boolean(settings.beta_features?.push_back_lessons));
        setUploadsEnabled(skills.uploads_enabled);
      })
      .catch(() => {
        if (!cancelled) setLessonsEnabled(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleIngestFinished = useCallback(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSelectedId(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // The code pane owns its own scroll box, so a selection made on either side moves it here. The
  // discussion card does the mirror image through its `selected` effect in CommentBox.
  function scrollToCode(threadId: number) {
    codeRefs.current[threadId]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function select(threadId: number) {
    setSelectedId((current) => (current === threadId ? null : threadId));
    if (selectedId !== threadId) scrollToCode(threadId);
  }

  // Selecting from the discussion pane must not toggle: the operator is reading a thread, not
  // closing it, and this also runs when the composer takes focus.
  function selectDiscussion(threadId: number) {
    setSelectedId(threadId);
    scrollToCode(threadId);
  }

  function jumpToOrdinal(ordinal: number) {
    const thread = review?.threads[ordinal - 1];
    if (!thread) return;
    setSelectedId(thread.id);
    codeRefs.current[thread.id]?.scrollIntoView({ block: "center", behavior: "smooth" });
    document
      .getElementById(`thread-${thread.id}`)
      ?.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  async function applyToGithub() {
    if (!review) return;
    setApplying(true);
    setActionError(null);
    setNotice(null);
    setApplyWarnings([]);
    try {
      const response = await api.applyReview(review.id, { event: verdict });
      setReview(response.review);
      setApplyWarnings(response.warnings);
      const parts: string[] = [];
      if (response.comments_posted > 0) {
        parts.push(
          `${response.comments_posted} inline comment${response.comments_posted === 1 ? "" : "s"}`,
        );
      }
      if (response.replies_posted > 0) {
        parts.push(
          `${response.replies_posted} repl${response.replies_posted === 1 ? "y" : "ies"}`,
        );
      }
      setNotice(
        (emptyApproval ? "Approved" : "Published") +
          (parts.length > 0 ? ` · ${parts.join(" · ")}` : "") +
          (response.dropped.length > 0
            ? ` · ${response.dropped.length} withdrawn thread(s) excluded`
            : "") +
          (response.summarised || response.comments_posted === 0
            ? ""
            : " · summariser unavailable, used last messages") +
          (response.github_review_url ? " · link in the header" : ""),
      );
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : "Failed to apply the review");
    } finally {
      setApplying(false);
    }
  }

  function submitDrafts(onlyThreadId?: number) {
    if (!review || discussion.active) return;
    const ids = onlyThreadId ? [onlyThreadId] : pendingIds;
    const entries = ids
      .map((threadId) => ({ thread_id: threadId, message: (drafts[threadId] ?? "").trim() }))
      .filter((entry) => entry.message.length > 0);
    if (entries.length === 0) return;
    setActionError(null);
    setNotice(null);
    setThreadErrors({});
    discussion.start(review.id, entries);
  }

  // One settlement per submit (normal `done`, Stop, or a dead connection): refetch what the
  // server persisted, release the drafts it answered, and pin errors on the cards it did not.
  useEffect(() => {
    const info = discussion.doneInfo;
    if (!info) return;
    void load();
    const succeeded = Object.entries(discussion.threads)
      .filter(([, thread]) => thread.status === "done")
      .map(([id]) => Number(id));
    clearDrafts(succeeded);
    const errors: Record<number, string> = {};
    for (const [id, thread] of Object.entries(discussion.threads)) {
      if (thread.status === "error") {
        errors[Number(id)] = thread.error ?? "The model did not reply.";
      } else if (thread.status === "stopped") {
        errors[Number(id)] = "Stopped before the reply arrived — retry when ready.";
      }
    }
    if (Object.keys(errors).length > 0) setThreadErrors(errors);
    const unanswered = Object.keys(errors).length;
    setNotice(
      `${succeeded.length} repl${succeeded.length === 1 ? "y" : "ies"} added` +
        (unanswered > 0 ? ` · ${unanswered} failed (draft kept)` : "") +
        (info.opinion_refreshed
          ? " · AI opinion updated"
          : info.warnings.length > 0
            ? ` · ${info.warnings[0]}`
            : ""),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [discussion.doneInfo]);

  async function syncFromGithub() {
    if (!review) return;
    setSyncing(true);
    setActionError(null);
    setNotice(null);
    setApplyWarnings([]);
    try {
      const response = await api.syncReview(review.id);
      setReview(response.review);
      setApplyWarnings(response.warnings);
      setNotice(
        response.new_rounds === 0 && response.new_threads === 0
          ? "No new comments on GitHub."
          : `Fetched ${response.new_rounds} new repl${
              response.new_rounds === 1 ? "y" : "ies"
            } and ${response.new_threads} new thread${response.new_threads === 1 ? "" : "s"}.`,
      );
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : "Sync failed");
    } finally {
      setSyncing(false);
    }
  }

  /**
   * RoundPanel's Push back routes through here when the beta flag is on and the finding is
   * ours; otherwise every decision goes straight through as before.
   */
  function handleDecide(roundId: number, decision: RoundDecision) {
    if (decision !== "push_back" || !lessonsEnabled || !review) {
      void decideRound(roundId, decision);
      return;
    }
    const thread = review.threads.find((item) =>
      item.rounds.some((round) => round.id === roundId),
    );
    if (!thread || thread.origin !== "AI_GENERATED") {
      void decideRound(roundId, decision);
      return;
    }
    setPendingPushBack({ roundId, threadId: thread.id });
  }

  /** The modal resolved — the push back proceeds either way, with or without a saved lesson. */
  function resolvePushBack(applied: { path: string; foundation: string } | null) {
    const pending = pendingPushBack;
    setPendingPushBack(null);
    if (pending) void decideRound(pending.roundId, "push_back");
    if (applied) setNotice(`Lesson recorded in ${applied.foundation} — ${applied.path}`);
  }

  async function decideRound(roundId: number, decision: RoundDecision, summary?: string) {
    if (!review) return;
    setDecidingRoundId(roundId);
    setActionError(null);
    setNotice(null);
    try {
      const response = await api.decideRound(review.id, roundId, decision, summary);
      setReview(response.review);
      const base =
        decision === "push_back"
          ? "Round pushed back — nothing will be posted for it."
          : summary
            ? "Comment saved — apply when you are ready."
            : "Comment drafted from the thread — edit the wording if you like, then apply.";
      setNotice(response.warnings.length > 0 ? `${base} ${response.warnings.join(" ")}` : base);
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : "Could not update the round");
    } finally {
      setDecidingRoundId(null);
    }
  }

  /**
   * One request decides every selected round. The wording is the draft each round already has, so
   * nothing is rewritten here — open a comment to reword it before Apply.
   */
  async function bulkDecide(decision: RoundDecision) {
    if (!review || bulkSelected.size === 0) return;
    setBulkBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const response = await api.decideRoundsBulk(review.id, {
        decision,
        round_ids: [...bulkSelected],
      });
      setReview(response.review);
      setBulkSelected(new Set());
      const done = response.accepted.length;
      const verb = decision === "accept" ? "Accepted" : "Pushed back";
      const skipped = response.skipped.length;
      setNotice(
        skipped === 0
          ? `${verb} ${done} comment${done === 1 ? "" : "s"}. Apply when you are ready.`
          : `${verb} ${done} · ${skipped} skipped: ${response.skipped[0].reason}`,
      );
    } catch (error) {
      setActionError(
        error instanceof ApiError ? error.message : "Could not update the selected comments",
      );
    } finally {
      setBulkBusy(false);
    }
  }

  function toggleBulk(roundIds: number[]) {
    setBulkSelected((current) => {
      const next = new Set(current);
      const allIn = roundIds.length > 0 && roundIds.every((id) => next.has(id));
      roundIds.forEach((id) => (allIn ? next.delete(id) : next.add(id)));
      return next;
    });
  }

  if (loading) {
    return (
      <p className="flex items-center gap-2 text-sm text-inkMuted">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading review…
      </p>
    );
  }

  if (notFound) {
    return (
      <Card className="p-6">
        <h1 className="text-lg font-semibold">Review not found</h1>
        <p className="mt-1 text-sm text-inkMuted">This review does not exist or was deleted.</p>
        <Link to="/">
          <Button className="mt-4" variant="secondary">
            Back to reviews
          </Button>
        </Link>
      </Card>
    );
  }

  if (loadError || !review) {
    return (
      <Card className="p-6">
        <p className="text-sm text-danger">{loadError ?? "Review unavailable"}</p>
        <Button className="mt-3" variant="secondary" onClick={() => void load()}>
          <RefreshCw className="h-4 w-4" /> Retry
        </Button>
      </Card>
    );
  }

  const threads = review.threads;
  // Phase 71: a prior turn's published comment is not this review's finding, so it gets its own tab.
  const isPrior = (thread: CodeReviewDetail["threads"][number]) => thread.origin === "PRIOR_REVIEW";
  const aiCount = threads.filter(
    (thread) => thread.origin !== "GITHUB_EXISTING" && !isPrior(thread),
  ).length;
  const counts: FilterCounts = {
    all: threads.length,
    ai: aiCount,
    prior: threads.filter(isPrior).length,
    github: threads.filter((thread) => thread.origin === "GITHUB_EXISTING").length,
    needs: threads.filter((thread) => thread.thread_status === "needs_response").length,
  };
  const visibleThreads = threads.filter((thread) => {
    if (filter === "ai") return thread.origin !== "GITHUB_EXISTING" && !isPrior(thread);
    if (filter === "prior") return isPrior(thread);
    if (filter === "github") return thread.origin === "GITHUB_EXISTING";
    if (filter === "needs") return thread.thread_status === "needs_response";
    return true;
  });
  const pending = pendingApplyCount(threads);
  // An approval can go out on its own, even after this review published a COMMENT — the PR is the
  // message. Only a review that already approved is refused.
  const alreadyApproved = review.approval_published;
  const emptyApproval = pending.total === 0 && verdict === "APPROVE" && !alreadyApproved;
  const applyLabel = emptyApproval ? "Approve on GitHub" : applyButtonLabel(pending);
  const applyDisabledReason =
    pending.total === 0 && !emptyApproval
      ? alreadyApproved
        ? "This review already approved the pull request."
        : review.status === "applied"
          ? "Everything in this review is already on the pull request."
          : "Accept a finding or reply before applying."
      : null;
  const threadOptions = threads.map((thread) => ({
    ordinal: thread.ordinal,
    file_path: thread.file_path,
    line_number: thread.line_number,
    excerpt: (thread.messages[0]?.content ?? "").replace(/\s+/g, " ").slice(0, 90),
  }));
  // A round can be decided until it is published; that is the unit the bulk bar acts on.
  const decidableByThread = new Map(
    threads.map((thread) => [
      thread.id,
      thread.rounds.filter((round) => round.status !== "published").map((round) => round.id),
    ]),
  );
  const selectableIds = visibleThreads.flatMap((thread) => decidableByThread.get(thread.id) ?? []);
  const allSelected =
    selectableIds.length > 0 && selectableIds.every((roundId) => bulkSelected.has(roundId));
  // A thread's checkbox mirrors all of its decidable rounds; empty `every` must not read as "on".
  const bulkStateFor = (threadId: number) => {
    const roundIds = decidableByThread.get(threadId) ?? [];
    return {
      selectable: roundIds.length > 0,
      checked: roundIds.length > 0 && roundIds.every((roundId) => bulkSelected.has(roundId)),
      toggle: () => toggleBulk(roundIds),
    };
  };

  return (
    <div className="flex flex-col gap-4 pb-44">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <ReviewHeader
          review={review}
          onRerun={() => setRerunOpen(true)}
          rerunning={false}
        />
        <div className="flex items-center gap-1.5">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => void syncFromGithub()}
            disabled={syncing || review.vcs !== "github" || review.status === "running"}
            title={
              review.vcs !== "github"
                ? "Syncing inbound comments is available for GitHub reviews"
                : "Fetch comments and replies added on GitHub"
            }
          >
            <RotateCw className={syncing ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
            {syncing ? "Syncing…" : "Sync GitHub"}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => void load()}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
        </div>
      </div>

      <WarningsBanner
        error={review.error}
        notes={[review.notes, ...applyWarnings].filter(Boolean).join("\n")}
      />

      {review.decline_audit?.length ? <DeclineAuditCard rows={review.decline_audit} /> : null}

      <ComparisonPanel review={review} />

      {selectedId !== null && review.threads.some((thread) => thread.id === selectedId) ? (
        <SeenBefore reviewId={review.id} threadId={selectedId} />
      ) : null}

      {review.status === "running" ? (
        <IngestProgress reviewId={review.id} onFinished={handleIngestFinished} />
      ) : threads.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 p-10 text-center">
          <FileSearch className="h-6 w-6 text-inkMuted" />
          <p className="text-sm text-ink">No findings for this pull request</p>
          <p className="max-w-sm text-xs text-inkMuted">
            {review.error
              ? "The model call failed, so there is nothing to discuss. Retry the review from the dashboard."
              : "The model reviewed the diff against your skill files and had nothing to flag."}
          </p>
        </Card>
      ) : (
        <>
          <ThreadFilterBar value={filter} counts={counts} onChange={setFilter} />

          {selectableIds.length > 0 ? (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-border bg-surfaceMuted/40 px-3 py-2">
              <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  checked={allSelected}
                  onChange={() => toggleBulk(selectableIds)}
                  aria-label="Select every finding that can still be decided"
                  className="h-3.5 w-3.5 cursor-pointer accent-accent"
                />
                Select all ({selectableIds.length})
              </label>
              <span className="text-xs text-inkMuted">
                {bulkSelected.size === 0 ? "Nothing selected" : `${bulkSelected.size} selected`}
              </span>
              <div className="ml-auto flex items-center gap-1.5">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={bulkSelected.size === 0 || bulkBusy}
                  onClick={() => void bulkDecide("accept")}
                  title="Accept every selected comment; each keeps the wording it already has"
                >
                  {bulkBusy ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Check className="h-3.5 w-3.5" />
                  )}
                  Accept selected
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={bulkSelected.size === 0 || bulkBusy}
                  onClick={() => void bulkDecide("push_back")}
                  title="Withdraw every selected comment; nothing is posted for them"
                >
                  <X className="h-3.5 w-3.5" /> Push back selected
                </Button>
                {bulkSelected.size > 0 ? (
                  <button
                    type="button"
                    onClick={() => setBulkSelected(new Set())}
                    className="text-[11px] text-inkMuted transition-colors hover:text-ink"
                  >
                    Clear
                  </button>
                ) : null}
              </div>
              <p className="basis-full text-[11px] text-inkMuted">
                Bulk accept keeps each comment&apos;s drafted wording — open one to reword it before
                Apply.
              </p>
            </div>
          ) : null}
          {visibleThreads.length === 0 ? (
            <Card className="p-6 text-center text-sm text-inkMuted">
              No threads match this filter.
            </Card>
          ) : null}
          <SplitPane
          left={visibleThreads.map((thread, index) => (
            <CodeSnippetBox
              key={thread.id}
              ref={(node) => {
                codeRefs.current[thread.id] = node;
              }}
              index={index}
              thread={thread}
              selected={selectedId === thread.id}
              onSelect={() => select(thread.id)}
              selectable={bulkStateFor(thread.id).selectable}
              checked={bulkStateFor(thread.id).checked}
              onToggleCheck={bulkStateFor(thread.id).toggle}
            />
          ))}
          right={visibleThreads.map((thread, index) => (
            <CommentBox
              key={thread.id}
              index={index}
              thread={thread}
              selected={selectedId === thread.id}
              draft={drafts[thread.id] ?? ""}
              threadCount={threads.length}
              threadOptions={threadOptions}
              onSelect={() => selectDiscussion(thread.id)}
              onDraftChange={(value) => setDraft(thread.id, value)}
              onJumpToOrdinal={jumpToOrdinal}
              onDecide={handleDecide}
              onSaveSummary={(roundId, text) => void decideRound(roundId, "accept", text)}
              decidingRoundId={decidingRoundId}
              sending={discussion.threads[thread.id]?.status === "sending"}
              streamText={
                discussion.threads[thread.id]?.status === "sending"
                  ? discussion.threads[thread.id].text
                  : undefined
              }
              onRetry={
                threadErrors[thread.id] &&
                !discussion.active &&
                (drafts[thread.id] ?? "").trim()
                  ? () => submitDrafts(thread.id)
                  : undefined
              }
              submitDisabledReason={threadErrors[thread.id] ?? null}
            />
          ))}
          />
        </>
      )}

      {review.status !== "running" && review.trigger !== "comparison" ? (
        <StickyActionBar
          pendingCount={pendingCount}
          verdict={verdict}
          onVerdict={setVerdict}
          aiVerdict={review.suggested_verdict}
          aiConfidence={review.confidence_percentage}
          aiNote={review.suggested_verdict_note}
          onUseAiVerdict={
            review.suggested_verdict ? () => setVerdict(review.suggested_verdict!) : undefined
          }
          onPushBack={
            review.suggested_verdict ? () => setVerdictPushBackOpen(true) : undefined
          }
          onSubmit={() => submitDrafts()}
          onApply={() => void applyToGithub()}
          submitting={discussion.active}
          submitProgress={
            discussion.active ? { answered: discussion.answered, total: discussion.total } : null
          }
          onStop={discussion.stop}
          applying={applying}
          applyLabel={applyLabel}
          applyCount={pending.total}
          allowEmptyApply={emptyApproval}
          applyDisabledReason={applyDisabledReason}
          submitDisabledReason="Type a reply in any thread to enable bulk submit."
          error={actionError}
          notice={notice}
        />
      ) : null}

      {verdictPushBackOpen && review ? (
        <VerdictPushBackModal
          review={review}
          event={verdict}
          onClose={(result) => {
            setVerdictPushBackOpen(false);
            if (!result) return;
            setReview(result.review);
            if (result.useVerdict) setVerdict(result.useVerdict);
            setNotice(
              result.useVerdict
                ? "The AI changed its opinion — the review event is set to it."
                : "The AI opinion was re-evaluated.",
            );
          }}
        />
      ) : null}

      {rerunOpen && review ? (
        <RerunModal
          review={review}
          onClose={() => setRerunOpen(false)}
          onStarted={(reviewId) => {
            // Phase 70: close before leaving. The page component is reused across review ids, so a
            // dialog left open would sit on top of the review that was just created.
            setRerunOpen(false);
            navigate(`/reviews/${reviewId}`);
          }}
        />
      ) : null}

      {pendingPushBack && review
        ? (() => {
            const thread = review.threads.find((item) => item.id === pendingPushBack.threadId);
            return thread ? (
              <PushBackLessonModal
                reviewId={review.id}
                thread={thread}
                uploadsEnabled={uploadsEnabled}
                onResolve={resolvePushBack}
              />
            ) : null;
          })()
        : null}
    </div>
  );
}
