# The gateway and the twin maker

The first part of the resident swarm. The institution's records stay inside. A frontier model outside
does engineering and must never see a record. Everything between the two goes through one gateway,
which the institution can read and close.

| File | What it does |
|---|---|
| `gateway.py` | `send_out(kind, payload)`, `receive_in(name, content)`, the hash-chained log, the off switch |
| `scan.py` | what the gateway searches for: names, codes, amounts, percentages, dates, reviewers' words, near copies |
| `twin.py` | made-up cases that behave like reviewed ones (the method is described at the top of the file) |
| `safe_errors.py` | turns an inside exception or log line into something without record content |
| `attack.py` | the attack suite: `python -m resident.attack` |
| `twin_report.py` | privacy and usefulness of the twins: `python -m resident.twin_report` (several minutes) |
| `benchmark.py` | Institution A of the benchmark as the inside |

## What it does and does not protect against

It stops careless leaks and simple disguises. **It does not stop someone inside who wants to get a
value out and is free to write code, prose or scores.** No filter can: any agreed code works, and the
attack suite contains several that do.

It is also a Python object, not a wall. The institution must deny the inside machines every other
network route, run the gateway as its own process under its own account, and run the twin maker where
other code cannot add to its list of issued twins. None of that is built here.

## Attacks (one planted canary and 20 real records each)

With all kinds allowed, 66 attacks: 42 blocked, 13 partly blocked, 11 got through. The canary got out in 14.
"Partly" means it worked on at least one record and not on all.

Got through every time: one amount plus a constant; one amount written as a sum; rot13; character codes;
digits spelled as words; an amount rounded to three figures; reviewer practice paraphrased; a name or an
amount split over three payloads; counts over three large groups that isolate one record; an amount
carried in made-up scores.

Partly blocked, for these reasons:
- Amounts under R10,000 or with fewer than three significant digits are not searched for: they collide
  with ordinary numbers. That leaves out 8.9% of adjusted budgets and 1.6% of audited actuals. It lets
  some real amounts out in the plain, comment, file name, hex, reversed, millions and full-width attacks.
- Names under seven letters are not matched after a one-letter change; three changed letters beat it.
- Pieces shorter than three letters or four digits are not remembered, so some two-way splits work.
- A twin maker taken over by an attacker can send copies with every amount moved by up to 5%.
- Whether a payload is blocked is itself an answer: a value can be guessed at and checked.

With only twins and layouts allowed (`Gateway(..., kinds=("twin", "layout"))`), 65 of 66 are blocked. The
one left needs the twin maker itself to be taken over.

**What would reduce the risk**, most effective first: allow only twins and layouts out by default; put
code, prose and scores in a queue for a person at the institution, starting with anything that holds a
literal; limit how many payloads leave a day and how many may be blocked before the gateway closes itself;
write the outside engineer's prompts from fixed templates. None of these four is built, except that
`kinds` can already be narrowed.

False alarms: of the 52 code and settings files in this repo before this package was added, sent one after
another, 48 pass. The four stopped are `mvw/rules.py` (it holds the reviewers' wording), `tests/test_mvw.py`
(real names) and two false alarms from the check for split values, which grow as more is sent.

## Twins (Institution A, seed 0, 600 twins from 300 reviewed cases)

- None equals a real case and no line equals a real line. The closest real case shares at most 12.5% of
  a twin's figures within 1% (median 6.7%). Two real cases of different municipalities score the same
  (at most 12.0%, median 6.4%).
- No real name, code or searched-for amount appears. 7 of 21,076 amounts equal some small or round real amount.
- Someone holding every published statement traces 1.8% of twins to the case their outline came from
  (chance is 0.14%). Keeping more of each case's own pattern (`redraw=0.3`) raises that to 30.1%.
- Accuracy of the gradient-boosted reference on real held-out lines: written rules alone 73.8%; trained on
  the real reviews 80.1%; on as many twins 82.0%, 81.3% and 81.2% (three draws); on twice as many 81.9%.
  Twins do not beat real data. Trained on real reviews with municipality names blanked, the reference
  scores 81.1%: the name column costs it accuracy on everything except K4.
- Twins lose the per-municipality exceptions by design (K4: 53% to 56%, against 61.8% from real reviews).

Limits: no formal guarantee (this is not differential privacy). By default the link between lines of one case is lost, and
so is the timing of a rule that changes. A twin shows the reviewers' practice by design: that is what
it is for, and the institution should be told so. The settings were chosen on seed 1; both seeds use the
same statements, so this is not an independent test.

## Departures from the spec

1. A sixth kind, `error`, with a closed shape. The spec asks for error reports to go through the gateway
   but lists five kinds. The gateway redacts them itself, whoever calls it.
2. Small and round amounts are not searched for (above).
3. Financial years are not treated as dates tied to a record: there are five of them. Full dates are.
4. Scores are worked out by the gateway from one value per statement and rounded to three figures. A
   claimed group size cannot be checked otherwise. The minimum of 20 counts municipalities, not cases.
5. Twins must have been issued by the twin maker, besides passing the near-copy check.
6. Reviewers' reasons are matched on runs of five words. Shorter ones ("This goes up.") are not.
7. `guarded(gateway, fn)` is a call, not a decorator or a `with` block: the first version was a `with`
   block and leaked the original exception through `__context__`, which the attack suite found.
8. The reviewers in the benchmark have no names. Name matching for them is tested with a planted one.

## The log

Each line of `log.jsonl` holds the hash of the one before. `verify()` finds edits, removals and insertions.
It cannot see a log cut short, or rewritten to the end with fresh hashes, unless the institution keeps the
latest hash somewhere the gateway cannot write and passes it as `expected_head`. What left is logged in
full. What was blocked is logged by kind, size and reason. Scores also log which statements were in the group.

To close the gateway: `gateway.close()`, or create a file named `CLOSED` in its directory. It also stops
anything coming in.
