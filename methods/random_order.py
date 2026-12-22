"""RANDOM: the expert reviews the cases of each phase in a seeded uniform order. Same learner as
PASSIVE. It has no real difference from PASSIVE, so the gap between the two is review-order luck."""
import random

from .passive import Method as Passive


class Method(Passive):
    def __init__(self, pool, rng_seed):
        super().__init__(pool, rng_seed)
        self.order = {ph: random.Random(f"ask-random|{rng_seed}|{ph}").sample(sorted(ids), len(ids)) for ph, ids in self.order.items()}
