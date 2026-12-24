# Skill implications

`backend/app/nlp/data/implications.json` is a curated, versioned list of relations between
hard skills. Nothing is inferred by code, by `group` or by an LLM: only what is written there counts.

- `implies` (directed, tier `strong` or `likely`): using A requires using or knowing B.
  `strong` means impossible by definition; `likely` means true with a known exception, noted in `why`.
- `related`: usually found together. Never evidence.
- Chains have at most 2 hops, and two hops only when both are `strong`. A chain always starts at
  a skill found with an exact match in the resume. The `likely` tier is disabled by default.
- The scan match rate is not affected: implied skills give no credit in scoring.
- Relations are valid only inside one `group` or between pairs listed in `family_pairs`.

## Admission criteria

A new `implies` relation needs a "yes" to all three:
1. **Necessity**: is it impossible, or nearly so, to have worked with A without using B?
2. **Interview**: could someone who only wrote A in their resume defend B without lying?
3. **Direction**: is the inverse false? If both hold, they are aliases and belong in the taxonomy.

If any answer is doubtful the relation is `related` or is not added. Relations toward a more
specific skill are always rejected (`java` does not imply `spring boot`).

## Proposing a relation

1. Add the entry with a `why` of at least 15 characters (shown to the user) to `implications.json`.
2. Bump `version` (`YYYY.MM-n`).
3. Run `make check-data` and review the printed closure for chains that the new relation creates.
4. Update the closure snapshot (`backend/tests/nlp/implications_closure.json`) after reviewing it,
   and add the pair to the fixed positive or negative lists in `test_implications_data.py` if relevant.
5. One commit per change, with the justification.

## Where they are used

Only the improved CV generator reads this list ([resume-generation.md](resume-generation.md)). Each
implied skill is proposed with its chain and needs the user's acceptance; the verifier recomputes
the chain from this file and rejects the output otherwise. If the user confirms the same skill as
their own fact, the fact replaces the implication.
