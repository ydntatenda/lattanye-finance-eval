"""INFOGAIN: the expert reviews, one at a time, the case the template learner expects to learn most
from (the highest expected information gain summed over the case's lines). The learner is updated
after every review. It is told the rule families, so it is an upper-end case (mvw/PLAN_ASK.md)."""
from .passive import Method as Passive


class Method(Passive):
    def choose(self, phase, reviewed):
        return self.learner.best(phase, reviewed)
