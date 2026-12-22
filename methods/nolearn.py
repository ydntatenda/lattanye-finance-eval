"""NOLEARN: a system that never learns. It answers the written rules' verdict on every line, at
every budget, whatever the expert says. The expert reviews the cases in the order they arrived,
and nothing is done with the reviews.

This is a control, not a candidate: the floor any learning method has to clear on every line it
answers. A learner that is wrong on more lines than this has made the institution's labels worse
by learning."""


class Method:
    def __init__(self, pool, rng_seed):
        self.order = {ph: [c["case_id"] for c in cases] for ph, cases in pool.items()}

    def choose(self, phase, reviewed):
        return self.order[phase][len(reviewed)]

    def observe(self, review):
        pass

    def predict(self, cases):
        return {c["case_id"]: {l["item_code"]: l["written"] for l in c["lines"]} for c in cases}
