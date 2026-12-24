"""Step 2: headline from a real resume title, or the special `job_title` gap (plan 16c)."""

from app.checks.search_match import job_title_match
from app.rewrite.builder import Builder
from app.rewrite.explain import JOB_TITLE_GAP, REASON_HEADLINE
from app.schemas import DraftItem, Gap, JobAnalysis, ParsedDocument


def _grade(title: str, job: JobAnalysis) -> str:
    doc = ParsedDocument(source_type="text", text=title, word_count=len(title.split()))
    return str(job_title_match(doc, job).details.get("match", "none"))


def add_headline(b: Builder, job: JobAnalysis) -> Gap | None:
    """Surface the resume's own matching title under the name; else return the title gap."""
    if not job.job_title or not job.job_title.strip():
        return None
    if str(job_title_match(b.doc, job).details.get("match")) == "exact":
        return None  # the job title is already in the resume as written
    best: tuple[int, str] | None = None
    for e in b.model.experience:
        if e.title is None:
            continue
        g = _grade(b.model.spans[e.title].text, job)
        rank = {"exact": 0, "normalized": 1}.get(g)
        if rank is not None and (best is None or rank < best[0]):
            best = (rank, e.title)
    if best is None:
        return Gap(
            canonical="job_title", display=job.job_title, category="title", importance=0.5,
            suggestion=JOB_TITLE_GAP,
        )  # fmt: skip
    if any(i.role == "headline" for i in b.items):
        return None
    pos = next((p for p, i in enumerate(b.items) if i.role == "name"), None)
    if pos is None:
        return None
    sp = b.model.spans[best[1]]
    it = DraftItem(
        id=b.new_item_id(), section="contact", role="headline", text=sp.text.strip(),
        sources=[sp.id], op="surface", decision="pending", reason=REASON_HEADLINE,
    )  # fmt: skip
    b.items.insert(pos + 1, it)
    b.add_change(
        op="surface", item_ids=[it.id], after=it.text, sources=[sp.id],
        reason=REASON_HEADLINE, decision="pending",
    )  # fmt: skip
    return None
