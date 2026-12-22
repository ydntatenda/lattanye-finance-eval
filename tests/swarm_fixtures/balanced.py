"""BALANCED (ex-structure, claim 43): INFOGAIN's asking and the template learner's posterior, with
answers chosen for the expected balanced score instead of by more-than-even odds, so every
single-factor rule still standing votes on a line (methods/_weighed.py, part 1)."""
from ._weighed import Method as Weighed


class Method(Weighed):
    ETAS = (1.0,)
