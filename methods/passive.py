"""PASSIVE: the expert reviews the cases in the order they arrived. The learner is the template
learner. This is the reference every other method is measured against (mvw/PLAN_ASK.md)."""
from ._template import Learner


class Method:
    def __init__(self, pool, rng_seed):
        self.order = {ph: [c["case_id"] for c in cases] for ph, cases in pool.items()}
        self.learner = Learner(pool)

    def choose(self, phase, reviewed):
        return self.order[phase][len(reviewed)]

    def observe(self, review):
        self.learner.observe(review)

    def predict(self, cases):
        return self.learner.answers(cases)
