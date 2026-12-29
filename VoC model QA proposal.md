# VoC model QA

## 1. VoC model QA

Proposed approach for checking L2 classification results

D&A and VoC team walkthrough · Draft for discussion, December 2026

**Speaker notes**

This is a proposal, not an agreed process. The aim today is to agree the approach, the workload and who does what.

## 2. D&A owns model accuracy, CX validates a sample

D&A

Draws the sample, runs a first check with a second LLM, calculates accuracy and fixes problems

CX (business)

Labels up to 5,000 rows in the first month, checks the calculation and signs off

Shared rule

Accuracy below 70% on an L2 triggers a root-cause check before any retraining

To agree today: sampling rules, hand-off file, cadence and owners

**Speaker notes**

Accuracy stays with D&A because they own the model. CX adds business judgement on a sample and signs off.

## 3. LLM agreement alone does not tell us accuracy

~65%

Agreement we might see when the model and the LLM are each 80% right and err independently (illustration)

Out of 100 comments

- Both right: 80% × 80% = 64 agree
- Both wrong: 20% × 20% = 4
- Same wrong label, say 1 in 4 of those: about 1 agrees
- Total agreement: 64 + 1 = about 65%

80% and 1 in 4 are assumed for illustration, not measured. Overlapping errors often push agreement higher.

Both wrong

Two models can agree on the wrong label, so matched rows need a human check too

Agreement shows where to look. Human labels decide whether an L2 passes.

**Speaker notes**

Agreement tells us where to look, and human labels tell us how accurate the model is. If asked why 80%: it is an assumed round number to show the effect, not a result for our model or the LLM.

## 4. Seven steps from raw comments to sign-off

1 · D&A

Prepare

Unique, masked comments; drop Score only and blanks

2 · D&A

Draw

10% per predicted L2, minimum 50, maximum 200

3 · D&A

First check

A second LLM labels each row without seeing the model label

4 · D&A

Select

10 matched and 15 mismatched rows per L2 go to CX

5 · CX

Label

Fill in human_l2, with labels shown as A and B

6 · D&A

Calculate

Weighted accuracy by L1, L1.5 and L2

7 · CX

Sign off

Check the result; agree actions and owners

**Speaker notes**

Labels are shown as A and B in random order so reviewers do not simply accept the model answer.

## 5. Sampling rules keep the check fair and manageable

| Topic | Proposed rule |
| --- | --- |
| Unit | Unique comments, de-duplicated on cleaned text and predicted L2 (plus survey type if it changes the meaning) |
| Repeats | Keep repeat_count; report unique and volume-weighted accuracy; review the most frequent repeats once |
| D&A draw | 10% per predicted L2, minimum 50 (all if fewer), maximum 200 |
| CX review | 10 matched and 15 mismatched rows per L2 (all if fewer) |
| Others | Separate check, up to about 500 CX rows: existing L2, generic or new theme? |
| Excluded | Score only and blank comments |
| No re-checking | Reviewed comments are not sent again unless the model or taxonomy changes |

**Speaker notes**

The minimum protects small L2s. The maximum stops very large ones taking all the effort. Unique comments stop repeats such as “good” filling the sample.

## 6. CX workload is capped at 5,000 rows in month one

5,000

maximum manual checks for the full baseline

42–83 hours at 30–60 seconds a row

| Group | D&A draws | CX checks |
| --- | --- | --- |
| 18 largest non-Others L2s | ~1,500 | ~460 |
| Up to 161 remaining L2s | up to 8,050 | up to 4,025 |
| Others (separate check) | to be sized | up to ~500 |
| Total | ~9,550 plus Others | up to 5,000 |

Based on 179 L2s (29 Dec taxonomy, excluding Others and Score only). To confirm: all are in the model. Volume source: InsightExpert (next slide); to be refreshed with January to November unique counts by L2 code.

**Speaker notes**

These are upper bounds. Volumes came from 12-month averages that include a partial December and count all rows, not unique comments. Time a 100-row pilot before committing to hours.

## 7. L2 volumes behind the workload estimate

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

Score only (rank 1) is excluded: there is no comment to check.

Others labels (ranks 2–4 and 12) are checked separately.

The remaining 18 are the largest non-Others L2s on the previous slide.

Source: InsightExpert. Average monthly unweighted VoC volume by predicted L2, 2026 (December partial), top 23 shown. Screenshot trimmed and sharpened.

**Speaker notes**

Counts include repeated comments, so unique volumes will be lower.

## 8. One file goes from D&A to CX and back

| Column | Filled by | Purpose |
| --- | --- | --- |
| id, verbatim (masked) | D&A | Identify and read the comment |
| survey_type | D&A | Same words can mean different things |
| model_l2, llm_l2 | D&A | Shown to CX as label A and label B |
| match_group | D&A | Matched or mismatched |
| rows_in_group, repeat_count | D&A | Weighting back to the real mix and volume |
| human_l2 | CX | An L2 code, Generic or New theme |
| human_note | CX | Unclear or multi-topic comments |

**Speaker notes**

D&A keeps the key that says whether A or B is the model label. Comments must be masked.

## 9. Accuracy is weighted back to the full draw

Accuracy = matched share × % correct in matched rows + mismatched share × % correct in mismatched rows

Matched rows

70% of draw × 90% correct

63%

Mismatched rows

30% of draw × 40% correct

12%

Model accuracy

63% + 12%

75%

Illustrative numbers. Correct = model_l2 matches human_l2.

**Speaker notes**

We deliberately review more mismatches, so a plain match rate on reviewed rows would make the model look worse than it is. The shares come from the full D&A draw, not from the reviewed rows.

## 10. Below 70% means investigate, then fix

| Root cause found | Action | Owner |
| --- | --- | --- |
| LLM was wrong, model was right | Adjust the check; no model change | D&A |
| L2 definition is unclear or overlaps | Clarify the taxonomy | Taxonomy owner |
| A rule overrides the L1 | Correct the rule | D&A |
| Training labels are stale | Relabel, then retrain | D&A with CX |
| Model error | Retrain | D&A |

Close to 70%? Add rows before deciding. About 25 rows gives roughly ±15 points.

**Speaker notes**

70% was used before as a precision threshold on training data, so this is a new use of it and needs agreement. 25 rows is enough to spot problems, not to prove a narrow pass.

## 11. Weekly at launch, then every two weeks

| Period | CX rows per round | Hours at 30–60 sec |
| --- | --- | --- |
| Month 1, weekly: A. all L2s | up to ~1,250 | 10–21 |
| Month 1, weekly: B. priority L2s and Others | ~425 | 3.5–7 |
| Months 2–3, every two weeks: priority L2s | ~850 | 7–14 |

Move to every two weeks if

Overall accuracy is at least 70% in weeks 3 and 4, and no priority L2 is clearly failing

End of month 3

Review cadence, sampling % and threshold. Re-check sooner after a retrain or taxonomy change, or if LLM agreement drops by more than 10 points

**Speaker notes**

Option B leaves other L2s checked only when flagged. Each L2 gets only a few rows a week, so judge L2s on the month combined.

## 12. Decisions and inputs we need

| Item | Question |
| --- | --- |
| Month 1 scope | All L2s (up to 5,000 rows) or priority L2s and Others only? |
| Threshold | Is 70% weighted accuracy the pass mark? |
| Owners | Who labels for CX, and who signs off? |
| Priority L2s | Which ones? The estimate assumes about 40 |
| D&A inputs | Unique counts by L2 code (Jan–Nov), Others by code, L2s in the model |
| Pilot | Time 100 rows to confirm the hours |

**Speaker notes**

End by getting an owner and a date for each line. Month 1 scope is the biggest choice because it drives CX time.
