# Midnight Margin Lens: Zippto late-night profitability

Are Zippto's midnight-to-4 AM grocery deliveries profitable? SQL, unit economics, A/B test analysis and a Streamlit dashboard in Python.

Our analysis: Are 00:00–04:00 IST orders profitable? **No, not after night store cost (-₹21.52 per order).**

    pip install -r requirements.txt
    python src/pipeline.py
    streamlit run app.py

- `reports/answers.md`: 12 questions with SQL, results, interpretation
- `reports/cfo_memo.md`: decision memo
- `data/processed/quality.json`: cleaning counts

## Cleaning decisions
UTC (`Z`) stamps shifted +5:30; city aliases mapped; one row kept per `order_id` (repeats differ only in city spelling or timestamp format); test and cancelled rows excluded; refund rows (`<order_id>-R`) netted into the original order. Raw files are never modified.

## Assumptions
Contribution margin follows the cost sheet and does not deduct refunds. Net GMV does. Night store cost covers 16 night stores × 56 nights.

## Experiment
Unit is the assigned user, including users with no orders. Sample split (p=0.34) and pre-launch orders and GMV are balanced. P-values are not corrected for multiple tests. `night_AOV_buyers_only` conditions on ordering, so it is descriptive.

## Bonus
Night users and others behaved almost identically before launch (AOV ₹576 vs ₹577). This is descriptive, not causal.

## AI judgment
AI (Claude) wrote the code and drafts. Real error found: the first profiling check assumed refund rows shared the original `order_id`; none matched, because they carry a `-R` suffix. The join was corrected, leaving 0 unmatched refunds.
Human verification (to do before submitting): rerun the pipeline, spot-check 10 orders against raw rows, recompute one margin by hand.
