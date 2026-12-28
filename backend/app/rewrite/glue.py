"""Closed list of function words and safe verbs an LLM rewrite may add (plan 16d + Phase 4).

Strictly excludes all CLAIM_WORDS and leadership/management/hiring/seniority verbs.
"""

from app.nlp.stem import stem

LLM_GLUE_WORDS = frozenset(
    """a an the this that these those its their our
    and or but as than then also both while whereas
    of in on at by for from to into onto over under about across through within
    between among around during via per with using used toward towards upon
    is are was were be been being has have had
    which who whom whose where when what how
    other another same it they them we
    up out
    such including throughout well thereby related based aligned focused part role""".split()
)

# Non-escalating engineering execution & result-connective verbs (zero leadership/seniority claims).
SAFE_ACTION_VERBS = frozenset(
    """built developed implemented engineered created designed delivered configured
    integrated maintained supported tested validated documented resolved refactored
    optimized improved enhanced streamlined simplified automated modernized upgraded
    deployed executed collaborated contributed provided served worked assisted
    ensured enabled facilitated resulting achieving driving reducing improving
    enhancing supporting enabling ensuring""".split()
)

GLUE_STEMS = frozenset(stem(w) for w in (LLM_GLUE_WORDS | SAFE_ACTION_VERBS))
