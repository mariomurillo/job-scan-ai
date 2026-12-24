"""Closed list of function words an LLM rewrite may add (plan 16d). No factual content."""

from app.nlp.stem import stem

LLM_GLUE_WORDS = frozenset(
    """a an the this that these those its their our
    and or but as than then also both while whereas
    of in on at by for from to into onto over under about across through within
    between among around during via per with using used toward towards upon
    is are was were be been being has have had
    which who whom whose where when what how
    other another same it they them we
    up out""".split()
)
GLUE_STEMS = frozenset(stem(w) for w in LLM_GLUE_WORDS)
