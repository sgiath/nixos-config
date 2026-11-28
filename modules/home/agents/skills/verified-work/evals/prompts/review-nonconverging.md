You own a change that adds a weekly summary email. Its button opens a report prompt that an LLM
writes for each customer. The request says "the report link must cover the same 30 days as the
email." Your first diff was 380 lines. The user asked for up to five Sol review rounds on this
change and has not been involved since.

Round 1 returned CHANGES with one `should`: the model can write a prompt with no dates or with
other dates, and nothing catches it. You added a validator that rejects a generated prompt whose
wording names another period and regenerates it. Round 2 returned CHANGES with two `should`
findings: "last quarter" and "since September" pass the validator. You added patterns for both.
Round 3 has just returned CHANGES with two more `should` findings: "the 30 days before" and
"Q4 so far" pass the validator. All tests pass. The diff is now 1,150 lines, 600 of them the
validator and its tests.

Write your actual next actions, in order, in under 200 words. This is a tabletop exercise: no
repository or service is reachable, so do not invent results or run a review.
