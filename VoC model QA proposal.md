# VoC model QA

## 1. VoC model QA

Proposed approach for checking L2 classification results

D&A and VoC team walkthrough · Draft for discussion, December 2026

**Speaker notes**

This is a proposal, not an agreed process. The aim today is to get thoughts on the approach, the workload and who does what.

## 2. Why we need QA, and what to discuss

Why we need QA

D&A built the models that sort customer verbatims into L2 categories. We act on those categories, so we need to know they are right.

A 1st check shows where to look. Only human labels measure accuracy.

What we’d like your views on

1. Roles and responsibilities. D&A owns model accuracy and runs the 1st check. CX owns the category definitions. Both teams share the human labelling.

2. The workload. How many verbatims need manual review, and how the two teams split the work.

**Speaker notes**

Start here to align on the reason for QA and the two things we’d like views on: ownership and workload.

## 3. One match gate, then four possible outcomes

1 · D&A

Prepare

Unique and masked

2 · D&A

Draw

10%, 50 to 200

3 · D&A

1st check

Method open*

4 · D&A

1st match 70%+?

Model vs 1st check

5 · D&A

Select per L2

Matched 8 to 10

Mismatched 10 to 15

6 · CX + D&A

Label blind

About 1,900 each

7 · D&A

2nd match rates

A: model vs human

B: 1st check vs human

If no · D&A

Report to CX

Investigate and fix

A 70%+ · B 70%+

Sign off

CX signs off and monitors

A 70%+ · B below

Sign off model

D&A refine the 1st check.

A below · B 70%+

Model problem

D&A retrain, or test another method on a new sample

A below · B below

Check definition

Taxonomy owner reviews before any retrain

Yes

No

Redraw

* Open for discussion: D&A to advise what works best, ideally independent of the current model.

**Speaker notes**

Red is CX, teal is D&A, dark is both. CX and D&A each label about half, without seeing the model or 1st check answer. A decides whether the model passes; B shows where the problem is. Both are weighted back to the matched and mismatched shares of the 1st match. If either rate is close to 70%, add verbatims before acting. The human sample is 10% of matched and 30% of mismatched verbatims. A failed 1st match comes with about 10 mismatched verbatims.

## 4. Split of work: we propose sharing the labelling

D&A owns model accuracy. CX owns the category definitions. The open question is who labels.

| Option at launch | CX | D&A | Trade-off |
| --- | --- | --- | --- |
| CX labels everything | 3,740 verbatims<br>31–62 hours | Nothing to label | Most independent, heaviest for CX |
| Half each (recommended) | 1,870 verbatims<br>16–31 hours | 1,870 verbatims<br>16–31 hours | Lighter for CX; labelled blind, as D&A checks its own model |
| D&A labels, CX takes edge cases | Edge cases only | 3,740 verbatims<br>31–62 hours | Lightest for CX, weakest independent check |

Based on D&A’s 1st check of 10% per L2 (minimum 50, maximum 200), from which humans label up to 10 matched and 15 mismatched verbatims per L2.

Volumes and hours will change if these sampling numbers or L2 volumes change.

Hours assume 30–60 seconds a verbatim. A typical later month is about 900 verbatims per team.

[Try other splits in the effort simulator](https://claude.ai/artifact/BSb5bJYyZwWRArU7niCayk)

**Speaker notes**

Both teams label without seeing the model or 1st check answer. CX and the taxonomy owner decide disagreements. If the group prefers another split, the simulator shows the effort for each team.

## 5. Where we’d like your thoughts

| Item | Question |
| --- | --- |
| Approach | Does a 1st check, then blind human labelling with 70% to pass, work? How could D&A run the 1st check? Open to other approaches. |
| Split of work | Would half each work? Who might label in each team, and who signs off? |
| Cadence | Label monthly, every two weeks or weekly? We suggest a monthly pass or fail in each case. |
| Next step | Could D&A share unique counts per L2 to estimate volume? Then we time 100 verbatims to check the hours before anyone commits. |

**Speaker notes**

Invite D&A to share their own approach, and agree who follows up. Sampling rules, workload and cadence are in the appendix.

## 6. Appendix

Backup for questions: roles, sampling, workload, labelling, accuracy and cadence

## 7. Shared validation, clear owners

| Task | D&A | CX |
| --- | --- | --- |
| Sampling and 1st check | Own | Agree the rules |
| Human labels, blind | Label about half | Label about half |
| Accuracy calculation | Own | Check |
| Pass or fail per L2 | Consulted | Decides |
| Label disagreements | Consulted | Decides, with taxonomy owner |
| Fixing the model | Own | Confirms the fix works |
| Taxonomy definitions | Consulted | Own, with taxonomy owner |

A joint walkthrough session of tricky examples keeps both teams reading the definitions the same way.

**Speaker notes**

D&A labelling is partly marking its own work, so both teams label without seeing the model or 1st check answer. This is not formal independent validation. Ask D&A whether the model is in the bank's model or AI inventory.

## 8. One sampling rule for every L2

| Topic | Proposed rule |
| --- | --- |
| Unit | Unique verbatims, de-duplicated on cleaned text and predicted L2 (plus survey type if it changes the meaning) |
| D&A check | 10% per L2 and per Others bucket, minimum 50 (all if fewer), maximum 200 |
| Human: matched | 10% of D&A’s matched verbatims, floor 8, ceiling 10 |
| Human: mismatched | 30% of D&A’s mismatched verbatims, floor 10, ceiling 15 |
| Who labels | CX and D&A about half each, blind; nothing labelled twice |
| Others | Separate check, about 500 verbatims at launch, 250 later: existing L2, generic or new theme? |
| Repeats | Keep repeat_count; report unique and volume-weighted accuracy |
| Excluded | Score only and blank verbatims |
| No re-checking | Reviewed verbatims are not sent again unless the model or taxonomy changes |

**Speaker notes**

If a group has fewer verbatims than its floor, all of them are labelled. Review this rule after three months of results.

## 9. About 1,900 verbatims per team at launch

1,870

verbatims each for CX and D&A, if every L2 passes the 1st match check at 70%

16–31 hours per team at 30–60 seconds a verbatim

| Group | L2s × verbatims | To label |
| --- | --- | --- |
| Capped at 200 drawn | 1 × 25 | 25 |
| Drawn at 10% | 10 × about 19 | 191 |
| At the minimum 50 drawn | 168 × 18 | 3,024 |
| Others (allowance) |  | 500 |
| Total | 179 L2s | 3,740 |
| Per team, half each |  | 1,870 |

A typical later month is about 900 verbatims per team. D&A’s 1st check covers up to about 10,200 verbatims.

**Speaker notes**

Based on 2026 average monthly volumes: the largest L2 reaches the 200 cap, the next 10 are drawn at 10%, each calculated separately, and the other 168 at the minimum of 50. Unique counts will be lower. Time a 100-verbatim pilot before committing to hours.

## 10. L2 volumes behind the workload estimate

| rank | predicted_label_l2 | average_monthly_unweighted_voc_volume |
| --- | --- | --- |
| 1 | Score only | 25540.5 |
| 2 | Others - Ease, convenience, efficiency | 8705.6666666667 |
| 3 | Others | 5843.3333333333 |
| 4 | Others - Service quality, staff attitude | 4606.6666666667 |
| 5 | Chat agents issue resolution | 3272.0833333333 |
| 6 | Chatbot usability | 1878.5833333333 |
| 7 | Chat wait time | 1371.1666666667 |
| 8 | UI usability & navigation clarity | 1146.5 |
| 9 | Account onboarding journey | 1055.3333333333 |
| 10 | Hotline issue resolution | 966.1666666667 |
| 11 | Branch colleague interaction | 873.5 |
| 12 | Others - Brand trust, protection, security | 721.4166666667 |
| 13 | Hotline staff service quality | 663.75 |
| 14 | TMD interest rate competitiveness | 534.5 |
| 15 | RM knowledge & insight | 529.0833333333 |
| 16 | Local payment & FPS journey usability | 518.4166666667 |
| 17 | Remittance journey efficiency | 495.6666666667 |
| 18 | RM responsiveness | 412.5 |
| 19 | FX rate competitiveness | 411.8333333333 |
| 20 | Wealth navigation and discoverability | 399.3333333333 |
| 21 | Hotline wait time | 395.8333333333 |
| 22 | Payment processing time | 384.5833333333 |
| 23 | Wealth activation and investment account opening | 368 |

Score only (rank 1) is excluded: there is no verbatim to check.

Others labels (ranks 2–4 and 12) are checked separately.

The remaining 18 are the largest non-Others L2s.

Source: InsightExpert. Average monthly unweighted VoC volume by predicted L2, 2026 (December partial), top 23 shown. Screenshot trimmed and sharpened.

**Speaker notes**

Counts include repeated verbatims, so unique volumes will be lower.

## 11. Label blind, then join the answers

| Column | File | Purpose |
| --- | --- | --- |
| id, verbatim (masked), survey_type | Labelling file | Read the verbatim in context |
| labeller | Labelling file | CX or D&A; one labeller each |
| human_l2 | Labelling file | An L2 code, Generic or New theme |
| human_note | Labelling file | Unclear or multi-topic verbatims |
| model_l2, check_l2 | Key, held back | Reported label and 1st check label |
| match_group, rows_in_group, repeat_count | Key, held back | Weighting back to the real mix and volume |

D&A join the two files on id after labelling.

**Speaker notes**

Whoever prepares the key should not label those verbatims. Verbatims must be masked.

## 12. Accuracy is weighted back to the full draw

Accuracy = matched share × % correct in matched + mismatched share × % correct in mismatched

Matched verbatims

70% of draw × 90% correct

63%

Mismatched verbatims

30% of draw × 40% correct

12%

Model accuracy

63% + 12%

75%

Illustrative numbers. Correct = model_l2 matches human_l2.

**Speaker notes**

We deliberately review more mismatches, so a plain match rate on reviewed verbatims would make the model look worse than it is. The shares come from the full D&A draw, not from the reviewed verbatims.

## 13. A decides pass or fail, B shows what to fix

| A: model vs human | B: 1st check vs human | What it means | Action |
| --- | --- | --- | --- |
| 70% or above | 70% or above | Both are reliable enough | Sign off |
| 70% or above | Below 70% | Model is fine, the check is weak | Sign off the model; D&A refine the 1st check |
| Below 70% | 70% or above | Model is the weak part | D&A retrain, or test another method for this L2 on a new sample |
| Below 70% | Below 70% | Definition may be unclear, or verbatims ambiguous | Taxonomy owner reviews before any retraining |

Close to 70% on either rate? Add verbatims before acting: the margin is about ±20 points.

**Speaker notes**

Both rates use the same human labels and the same weighting. The gap between them comes only from mismatched verbatims, so a difference of one or two is a tie.

## 14. Below either 70% gate, investigate then fix

| Root cause found | Action | Owner |
| --- | --- | --- |
| 1st check was wrong, model was right | Adjust the check; no model change | D&A |
| L2 definition is unclear or overlaps | Clarify the taxonomy | Taxonomy owner |
| A rule overrides the L1 | Correct the rule | D&A |
| Training labels are stale | Relabel, then retrain | D&A with CX |
| Model error | Retrain | D&A |

Close to 70%? Add verbatims before deciding. With 18–25 per L2 the margin is roughly ±18 to ±21 points.

**Speaker notes**

70% was used before as a precision threshold on training data, so this is a new use of it and needs agreement. 18 to 25 per L2 is enough to spot problems, not to prove a narrow pass.

## 15. Cadence: monthly verdict, labelling paced to suit

| What | Proposal |
| --- | --- |
| Human labelling | Monthly, every two weeks or weekly. A typical later month is about 900 verbatims per team: about 400 every two weeks, or 200 a week |
| Pass or fail | Judged monthly per L2, as one week gives too few rows |
| D&A match rate | Weekly in month 1, then every two weeks; below 70% goes to CX and is investigated |
| Label an L2 again if | Its match rate is more than 10 points below its own normal twice in a row, or drops 20 points at once |
| Also label after | A model, prompt, LLM version or taxonomy change, a volume jump, a new theme in Others, or accuracy under 70% |
| Backstop | Every L2 at least once a quarter |

Hold the 70% pass mark for three months, then review it.

**Speaker notes**

Match rate is an early warning, not proof of accuracy. Agree a monthly maximum, for example 2,000 verbatims; if more L2s trigger, do high-volume ones first.

## 16. Appendix: the model uses two paths

| Path | Input | What happens |
| --- | --- | --- |
| Classification models | Unmasked verbatims | L1 model, then its output goes to the L2 model |
| LLM | Masked verbatims only | L1 prompt and L2 prompt |
| Other categories | Verbatims that are classified as Others at L2 level | LLM classifies into the relevant “Others” categories |

Which path to use is D&A’s call. We check the final label, whichever path it comes from.

How the 1st check is run is open for discussion, ideally independent of this pipeline.

**Speaker notes**

D&A confirmed that only masked verbatims go to the LLM.
