"""The method's side of an evaluation. The evaluator copies this file and the candidate's methods/
into a jail and runs it there (swarm/sandbox.py). It speaks JSON lines: requests on stdin, replies
on the stream that was stdout. Whatever the method prints goes to stderr, where nothing reads a
result from it. Standard library only: nothing of the repository is importable in here."""
import importlib
import json
import os
import sys


def main():
    reply = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)                               # the method's own prints cannot reach the evaluator's channel
    start = json.loads(sys.stdin.readline())
    pool = {int(ph): cases for ph, cases in start["pool"].items()}
    method = importlib.import_module("methods." + start["method"]).Method(pool, start["rng_seed"])
    cases = None
    for line in sys.stdin:
        msg = json.loads(line)
        if msg["op"] == "observe":
            method.observe(msg["review"])
            continue
        if msg["op"] == "choose":
            out = method.choose(msg["phase"], msg["reviewed"])
        else:                                   # predict: the cases come with the first request and are the same list after that
            cases = msg["cases"] or cases
            out = method.predict(cases)
        reply.write(json.dumps(out) + "\n")
        reply.flush()


if __name__ == "__main__":
    main()
