"""Constants for the rewrite package (plan 16b; shared with 16c and 16e2)."""

MIN_LANG_TOKENS = 80
MAX_NON_LATIN_RATIO = 0.20
MIN_EN_RATIO = 0.06
EN_OVER_OTHER = 2.0

# Plan says 120, but the repo golden resumes have 69-259 words and must pass (criterion 2).
MIN_WORDS = 60
MIN_COVERAGE = 0.85
WRONG_SECTION_MIN_RANGES = 2
WRONG_SECTION_MIN_SHARE = 0.40
ENTRY_UNCLEAR_SHARE = 0.50

# ---- Plan 16c: deterministic rewrite engine ----
DEFAULT_PAGE_SIZE = "A4"
IMPLY_MAX = 8  # implied skills surfaced per draft
SURFACE_MIN = 3  # a summary sentence lists 3..SURFACE_MAX existing skills
SURFACE_MAX = 4
WORDS_PER_PAGE = 550
HIGH_SCORE = 75  # already_high threshold
IMPROVED_MIN = 5  # after - before >= 5 -> improved
DELTA_MAX_CHANGES = 40  # per-change score_delta is computed for at most this many changes
# Performance budget: generate_draft + estimate_scores < 1.5 s for a 1500-word resume.
PERF_BUDGET_SECONDS = 1.5

# ---- Plan 17b / 17c2: length and pages ----
WORDS_MIN = 400
WORDS_MAX = 1000
PROTECTED_RECENT_ENTRIES = 2
MIN_BULLETS_PER_ENTRY = 2
MAX_LENGTH_DROPS = 40
DENSITY_CHANGE_ID = "c_density"

# ---- Plan 19a2: promotion of job-shaped blocks under unknown headings ----
PROMOTE_HEADING_DENY = frozenset(
    {
        "education", "academic", "academics", "training", "course", "courses", "coursework",
        "certification", "certifications", "certificate", "certificates", "license",
        "licenses", "project", "projects", "publication", "publications", "award", "awards",
        "honor", "honors", "volunteer", "volunteering", "community", "reference",
        "references", "interest", "interests", "hobbies", "language", "languages", "skill",
        "skills", "conference", "conferences", "talks", "patent", "patents", "membership",
        "memberships", "affiliation", "affiliations",
    }
)  # fmt: skip
PROMOTE_HEADER_VETO = frozenset(
    {
        "bachelor", "bachelors", "master", "masters", "phd", "doctorate", "mba", "bsc",
        "msc", "diploma", "degree", "gpa", "thesis", "coursework", "course", "bootcamp",
        "certified", "certification", "certificate", "license", "volunteer", "scholarship",
        "award", "reference", "references", "journal", "publication", "publications",
        "training", "workshop", "born", "student", "exam",
    }
)  # fmt: skip
PROMOTE_MAX_BLOCKS = 8
# Plan 19c: DOCX/PDF text has no blank line before a heading drawn with paragraph spacing; a
# virtual heading made only of these words is still accepted there (never for plain text).
PROMOTE_SPACED_HEADING_WORDS = frozenset(
    {
        "additional", "information", "other", "experience", "activities", "professional",
        "career", "highlights", "recent", "roles", "relevant", "selected", "current", "more",
        "details", "history", "background", "positions", "work", "and",
    }
)  # fmt: skip

# Plan 19b / ATS overhaul: bump when structure model changes; older drafts show rewrite_outdated.
MODEL_VERSION = 3
