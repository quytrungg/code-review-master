from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db
from app.core.config import get_settings
from app.schemas.skills import (
    EvolutionAnalyzeRequest,
    EvolutionAnalysisResponse,
    EvolutionApplyRequest,
    EvolutionApplyResponse,
    EvolutionCloneRequest,
    EvolutionCloneResponse,
    EvolutionFileModification,
    EvolutionHistory,
    FoundationRead,
    LearnTodayRequest,
    LearnedVerdict,
    SkillFileEntry,
    SkillFileRead,
    SkillFilesRead,
    SkillFileUploadResponse,
    SkillPreviewRead,
    SkillPreviewRequest,
    SessionSourceRead,
    SkillsResponse,
    TodayLearningRead,
)
from app.schemas.skill_source import SkillSourceCheck, SkillSourceRead, SkillSourceUpdate
from app.services import (
    agent_sessions_service,
    skill_analyzer_service,
    skill_source_service,
    skills_service,
    today_learning_service,
)
from app.services.skill_analyzer_service import EvolutionError
from app.services.skills_service import SkillError

router = APIRouter(prefix="/skills", tags=["skills"])


def _raise(exc: SkillError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("", response_model=SkillsResponse)
def list_skills() -> SkillsResponse:
    foundations = skills_service.list_foundations()
    return SkillsResponse(
        default=skills_service.DEFAULT_FOUNDATION,
        uploads_enabled=not get_settings().serverless,
        foundations=[
            FoundationRead(
                id=info.id,
                label=info.label,
                is_default=info.is_default,
                file_count=info.file_count,
                total_chars=info.total_chars,
                files=info.files,
            )
            for info in foundations
        ],
        session_sources=[
            SessionSourceRead(
                id=source.id,
                label=source.label,
                path=source.path,
                available=source.available,
                detail=source.detail,
            )
            for source in agent_sessions_service.available_sources()
        ],
    )


@router.get("/source", response_model=SkillSourceRead)
def get_skill_source() -> SkillSourceRead:
    """What the library source is, and which version is installed — no network call."""
    return skill_source_service.status()


@router.post("/source/check", response_model=SkillSourceCheck)
def check_skill_source() -> SkillSourceCheck:
    """Compare the installed library with its source. Never writes to the library.

    An unreadable source (no permission, no network, no `git`) is `ok: false` with the reason and a
    warning that nothing changed — the page has to be able to say that instead of erroring.
    """
    return skill_source_service.check()


@router.post("/source/update", response_model=SkillSourceUpdate)
def update_skill_source() -> SkillSourceUpdate:
    """Replace the installed library with the source's copy, keeping a backup of the old tree."""
    try:
        return skill_source_service.update()
    except SkillError as exc:
        _raise(exc)


@router.post("/files", response_model=SkillFileUploadResponse, status_code=201)
async def upload_skill_file(file: UploadFile = File(...)) -> SkillFileUploadResponse:
    try:
        skills_service.require_writable()
    except SkillError as exc:
        _raise(exc)
    payload = await file.read()
    try:
        relative, foundation = skills_service.save_skill_file(file.filename or "", payload)
    except SkillError as exc:
        _raise(exc)
    return SkillFileUploadResponse(path=relative, foundation=foundation, bytes=len(payload))


@router.post("/foundations", response_model=FoundationRead, status_code=201)
async def create_foundation(
    name: str = Form(...),
    files: list[UploadFile] = File(default=[]),
    archive: UploadFile | None = File(default=None),
) -> FoundationRead:
    try:
        skills_service.require_writable()
    except SkillError as exc:
        _raise(exc)
    try:
        if archive is not None and archive.filename:
            info = skills_service.create_foundation_from_zip(name, await archive.read())
        else:
            uploads = [(item.filename or "", await item.read()) for item in files if item.filename]
            info = skills_service.create_foundation_from_files(name, uploads)
    except SkillError as exc:
        _raise(exc)
    return FoundationRead(
        id=info.id,
        label=info.label,
        is_default=info.is_default,
        file_count=info.file_count,
        total_chars=info.total_chars,
        files=info.files,
    )


@router.delete("/foundations/{foundation_id}", status_code=204, response_class=Response)
def delete_foundation(foundation_id: str) -> Response:
    try:
        skills_service.require_writable()
        skills_service.delete_foundation(foundation_id)
    except SkillError as exc:
        _raise(exc)
    return Response(status_code=204)


# -------------------------------------------------------------------------- skill evolution


@router.post("/{foundation_id}/analyze-history", response_model=EvolutionAnalysisResponse)
async def analyze_history(
    foundation_id: str,
    payload: EvolutionAnalyzeRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
) -> EvolutionAnalysisResponse:
    """Propose guideline edits from this account's recent review history.

    When `session_source` is set, the last `days` of that local CLI-agent store are condensed and
    added to the same analysis; a missing folder is a warning and leaves the review half intact.
    """
    try:
        result = await skill_analyzer_service.analyse(
            db, user.id, foundation_id, payload.days, payload.model, payload.session_source
        )
    except EvolutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except SkillError as exc:
        _raise(exc)

    sessions = result.session_digest
    return EvolutionAnalysisResponse(
        analysis_summary=result.summary,
        file_modifications=[
            EvolutionFileModification(
                file_path=proposal.file_path,
                action=proposal.action,
                rationale=proposal.rationale,
                evidence_review_ids=proposal.evidence_review_ids,
                original_content=proposal.original_content,
                proposed_content=proposal.proposed_content,
                unified_diff=proposal.unified_diff,
            )
            for proposal in result.proposals
        ],
        history=EvolutionHistory(
            days=result.digest.days,
            reviews=result.digest.review_count,
            threads=result.digest.thread_count,
            interactions=result.digest.interaction_count,
            session_source=sessions.source if sessions else None,
            sessions=sessions.sessions if sessions else 0,
            exchanges=sessions.exchanges if sessions else 0,
        ),
        warnings=result.warnings,
    )


@router.post("/{foundation_id}/apply", response_model=EvolutionApplyResponse)
def apply_evolution(
    foundation_id: str,
    payload: EvolutionApplyRequest,
) -> EvolutionApplyResponse:
    """Write the approved edits into a foundation in place, after backing it up."""
    try:
        applied, backup = skills_service.apply_file_changes(
            foundation_id,
            [
                skills_service.FileChange(
                    file_path=item.file_path, action=item.action, content=item.content
                )
                for item in payload.files
            ],
        )
    except SkillError as exc:
        _raise(exc)
    return EvolutionApplyResponse(
        foundation=foundation_id,
        applied=applied,
        backup_path=str(backup),
    )


@router.post("/{foundation_id}/clone-and-apply", response_model=EvolutionCloneResponse)
def clone_and_apply_evolution(
    foundation_id: str,
    payload: EvolutionCloneRequest,
) -> EvolutionCloneResponse:
    """Copy a foundation into a new one and write the approved edits into the copy."""
    try:
        info, applied = skills_service.clone_foundation(
            foundation_id,
            payload.new_foundation_name,
            [
                skills_service.FileChange(
                    file_path=item.file_path, action=item.action, content=item.content
                )
                for item in payload.files
            ],
        )
    except SkillError as exc:
        _raise(exc)
    return EvolutionCloneResponse(
        foundation=FoundationRead(
            id=info.id,
            label=info.label,
            is_default=info.is_default,
            file_count=info.file_count,
            total_chars=info.total_chars,
            files=info.files,
        ),
        applied=applied,
    )


# ------------------------------------------------------------------- reading the library (phase 68)
#
# Read-only on purpose: the folder is the source of truth, and the ways to change it are upload, the
# library source, and Evolve. These three endpoints only answer "what is in there" and "what would a
# review of these paths actually load".


@router.get("/{foundation_id}/files", response_model=SkillFilesRead)
def list_foundation_files(foundation_id: str) -> SkillFilesRead:
    """Every readable rule file of a foundation: path and size, no bodies."""
    try:
        found, rows, total = skills_service.list_foundation_files(foundation_id)
    except SkillError as exc:
        _raise(exc)
    return SkillFilesRead(
        foundation=found,
        files=[SkillFileEntry(path=path, chars=chars) for path, chars in rows],
        total_chars=total,
    )


@router.get("/{foundation_id}/file", response_model=SkillFileRead)
def read_foundation_file(foundation_id: str, path: str) -> SkillFileRead:
    """One rule file's text. `path` is a query parameter so nested paths stay unambiguous."""
    try:
        clean, content = skills_service.read_foundation_file(foundation_id, path)
    except SkillError as exc:
        _raise(exc)
    return SkillFileRead(path=clean, chars=len(content), content=content)


@router.post("/{foundation_id}/preview", response_model=SkillPreviewRead)
def preview_foundation_bundle(
    foundation_id: str, payload: SkillPreviewRequest
) -> SkillPreviewRead:
    """What a review of these changed paths would load, with any sets layered over the foundation."""
    try:
        bundle = skills_service.preview_foundation_bundle(
            foundation_id, payload.paths, payload.overlays
        )
    except SkillError as exc:
        _raise(exc)
    return SkillPreviewRead(
        included=bundle.included,
        skipped=bundle.skipped,
        chars=len(bundle.text),
        budget=get_settings().skills_max_chars,
        text=bundle.text,
    )


@router.post("/learn-today", response_model=TodayLearningRead)
async def learn_from_today(
    payload: LearnTodayRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
) -> TodayLearningRead:
    """Learn from what came back on this account's published findings today, and leave a hub suggestion
    (phase 74/76).

    One model call over the day's answers — the reviewer's own "Accepted."/"Declined." reply with its
    reason, read from the pull request — so the lessons come back with the evidence that earned them. The
    edits are applied to the chosen foundation only when `apply` is true (after a backup), and the hub
    suggestion is always written to `docs/suggestions/` — a file for a human, never a pull request.
    """
    try:
        learning = await today_learning_service.learn(
            db,
            user_id=user.id,
            model_id=payload.model,
            foundation_id=payload.foundation,
            apply=payload.apply,
        )
    except today_learning_service.LearningError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except SkillError as exc:
        _raise(exc)
    return TodayLearningRead(
        day=learning.day,
        reviewed=learning.reviewed,
        accepted=learning.accepted,
        declined=learning.declined,
        unanswered=learning.unanswered,
        lessons=learning.lessons,
        edits=[{"file": item["file"], "status": item["status"]} for item in learning.edits],
        verdicts=[LearnedVerdict(**item) for item in learning.verdicts],
        suggestion_path=learning.suggestion_path,
        warnings=learning.warnings,
    )
