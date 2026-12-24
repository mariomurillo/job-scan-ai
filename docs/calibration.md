# Calibration of the match rate

Match rate obtained for each golden case (`backend/tests/golden/cases`). Ranges are tolerance bands; exact values are pinned in `expected.snapshot.json` (regenerate with `pytest --update-golden`).

| Case | match_rate | Expected range | Band | In range |
|---|---|---|---|---|
| `advanced_degree_required` | 86 | 60-100 | high | yes |
| `docx_header_contact` | 100 | 60-100 | high | yes |
| `medium_match_pm` | 59 | 45-70 | medium | yes |
| `pdf_two_columns_table` | 90 | 60-100 | high | yes |
| `strong_match_data_analyst` | 93 | 75-100 | high | yes |
| `weak_match_career_change` | 0 | 0-35 | low | yes |

## Recommendations

All six cases fall inside their expected ranges, so no change to `backend/app/scoring/weights.py` is needed and plan 05 is unchanged.

Observations for future tuning (not blocking):

- Engine 1.1.0 (single version bump, single golden regeneration). Title match is graded by `details.match` (`exact` 1.0, `normalized` 0.8, `partial` 0.5, `none` 0.0): a resume title without the level word of the posting (`Data Analyst` for `Senior Data Analyst`) is now `normalized`/`warn`, so `medium_match_pm` has a title score of 0.8. Weights were not changed.
- Education is scored whenever the job description explicitly requires `associate`, `bachelor`, `master` or `doctorate` (CV at or above the level 1.0, one level below 0.5, otherwise or no degree 0.0). A preferred or ambiguous requirement (`or equivalent`, `preferred`, `a plus`) is `info` and not applicable (`EducationReq.strength`). `weak_match_career_change` stays not applicable because its requirement says `or equivalent`.
- Golden effects: education now applicable in `docx_header_contact`, `pdf_two_columns_table`, `strong_match_data_analyst` and `medium_match_pm` (all pass, helped by the new `B.B.A.` / `B.Sc.` / `Engineer's degree` / `Licentiate` / `Diploma` recognition); `medium_match_pm` 57 -> 59, `pdf_two_columns_table` 89 -> 90, `strong_match_data_analyst` 92 -> 93, the others unchanged.
- Earlier in the same version: inflection-only stemming (plus curated `management`/`analysis`/`security` pairs), removal of ordinary-word soft-skill aliases, and the over-qualified warn in `recruiter.job_level_match` (`weak_match_career_change`: 11 years vs 4+; rule is years >= 2x required and >= required + 6).
- The recruiter `word_count` check fails for the short golden resumes (about 150 words); this does not affect the match rate.
- The `weak_match_career_change` case scores 0, which is the expected floor for a resume with no overlapping skills.
- Taxonomy 2026.12-1 (plan 16b4): new canonicals `orm`, `nosql`, `containerization`, `message queues` and aliases `frontend development`/`backend development` on the existing `front end development`/`back end development`. This is the second accepted golden review; `ENGINE_VERSION` is unchanged and no golden snapshot changed (none of the cases mention the new terms). Weights were not changed.
