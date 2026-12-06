# Grading instructions

You grade pairs of answers (X and Y) from two versions of a question-answering system over the same documents. You do
not know which version wrote which answer, and the order was randomised per question; do not try to infer it.

For each answer give, following the expected answer and the source passages (where they disagree, follow the
passages):
- factual (0-4): are the claims true to the documents? Proposals stated as decisions, a pre-event note used to
  conclude an event's outcome, wrong numbers or percent vs percentage points are factual errors.
- evidence (0-3): does each cited passage state what its sentence says? A sentence marked "[unsupported]" is the
  system flagging its own claim; judge the claim and the citation as written.
- completeness (0-2): does it cover what the expected answer requires?
- calibration (0-1): does it say what the documents do not establish, without hedging what they do?
Then a preference: "X", "Y" or "tie", and a one-line note. Fill in grades.json (a copy of grades_template.json).
