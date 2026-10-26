# Research foundation

**Status of this document.** It sets out a *candidate* research direction that the application can support. No experiment has been run. The numbers the application shows (coverage, escalation rate, unsafe automation) are computed from **simulated, hand-set confidence scores** in 23 demo scenarios and must not be reported as experimental results.

## 1. Candidate research question

> How does confidence-aware, critical-entity-based human escalation behave across different service domains, and how do domain-specific uncertainty patterns affect the balance between automated coverage and unsafe actions at a fixed escalation threshold?

Sub-questions that the codebase is structured to answer later:

1. **Entity-level vs. intent-level gating.** Compared with escalating on intent confidence alone, how much unsafe automation does checking each *critical entity* prevent, and at what cost in extra escalations?
2. **Domain and operation effects.** At one global threshold, do domains (travel, food, e-commerce, appointments) and operations (e.g. irreversible cancellations vs. reversible modifications) differ in escalation rate and unsafe automation?
3. **Missing vs. uncertain information.** What share of escalations is caused by absent information (which no threshold can fix) versus low confidence in present information?
4. **Threshold sensitivity.** How do coverage and unsafe automation trade off as the threshold moves, and is a single global value defensible across domains?
5. **Limits of thresholds.** How often are wrong predictions confident enough to pass (overconfidence), and does calibration change that?

## 2. What is already known (targeted literature check)

A short, targeted search was done on 9 October 2026. It is **not** a systematic review.

| Area | Representative work | Relevance |
|---|---|---|
| Reject option | Chow (1970) introduced the optimal error/reject trade-off; Hendrickx et al. (2024, *Machine Learning*) survey machine learning with a reject option. | Escalation is a reject option. The idea is decades old. |
| Selective prediction | Geifman & El-Yaniv (2017, NeurIPS) formalise selective classification and risk–coverage trade-offs. Kamath, Jia & Liang (2020, ACL) show that selective question answering degrades under domain shift and that a calibrator helps. | Supplies the coverage/risk vocabulary and shows that confidence-based abstention is domain-sensitive. |
| Learning to defer | Madras, Pitassi & Zemel (2018, NeurIPS); Mozannar & Sontag (2020, ICML) give consistent estimators for deferring to an expert. Cost-sensitive deferral to multiple experts with workload limits has also been studied (arXiv:2403.06906). Bondi et al. (2022, AAAI) study how communicating deferral affects human decisions. | Learns *when* to defer rather than using a fixed threshold; models human cost and workload. |
| Calibration | Guo et al. (2017, ICML) show that modern neural networks are often miscalibrated. | A fixed threshold is only meaningful if scores are calibrated. |
| Uncertainty in dialogue state tracking | van Niekerk et al. (2020, Findings of EMNLP) calibrate belief-state distributions with ensembles; van Niekerk et al. (2021, arXiv:2109.04349) study uncertainty measures in neural belief tracking and their effect on dialogue policy. Sun, Dey, Hakkani-Tür & Tur (2024, arXiv:2409.09629) compare confidence estimation methods for LLM-based dialogue state tracking. | Slot-level confidence in task-oriented dialogue is an active topic; it is the closest technical neighbour of critical-entity confidence. |
| Multi-domain human-in-the-loop abstention | Singh, Srikantha & Lakhanpal (2026, arXiv:2607.27143) benchmark cost-sensitive conformal prediction with human abstention across 15 tabular datasets. | Shows multi-domain abstention benchmarks exist, but on tabular classification, not NLU. |
| Practice | Commercial conversational-AI platforms commonly expose fallback or handoff thresholds. (Product documentation was not reviewed in detail.) | A fixed threshold is a realistic engineering baseline. |

Not re-verified in this check but widely cited and worth adding after checking: out-of-scope intent detection datasets (e.g. Larson et al., 2019, CLINC150) and joint intent/slot benchmarks (ATIS, SNIPS, MultiWOZ).

## 3. Candidate gap (unverified)

Within the limited search above, the closest work either (a) studies abstention at the level of a whole prediction (instance or class), (b) studies slot-level *calibration* or belief-state uncertainty without an operational escalation policy, or (c) compares abstention across domains on non-language data.

A **possible** gap is an empirical comparison, across several transactional service domains, of an *operational* escalation policy that gates on **critical entities** (presence, format and confidence) rather than on the intent alone, reporting **coverage, unsafe automation and unnecessary escalation per domain and per operation**.

This is a hypothesis about the literature, not a finding. Before claiming it:

1. Search ACL Anthology, arXiv and Google Scholar for combinations of: *human handoff*, *escalation*, *fallback*, *slot confidence*, *entity-level uncertainty*, *selective prediction dialogue*, *task-oriented dialogue safety*, *learning to defer NLU*.
2. Check forward citations of Kamath et al. (2020), van Niekerk et al. (2021) and Mozannar & Sontag (2020).
3. Check SIGDIAL, EMNLP, NAACL, CHI and CSCW proceedings from 2022 onwards.
4. If close work exists, narrow the contribution (e.g. to the missing-vs-uncertain decomposition, or to operation-level risk).

## 4. Metrics (as implemented in `backend/app/research.py`)

Let *N* be the number of evaluations, and *L* the number that carry ground truth.

| Metric | Definition |
|---|---|
| Automated coverage | PROCEED / N |
| Escalation rate | ESCALATE / N |
| Prediction correct | Predicted operation equals the true one **and** every required critical entity's normalised value equals the true value |
| Unsafe automation rate | (PROCEED and prediction not correct) / L |
| Unnecessary escalation rate | (ESCALATE and prediction correct and the escalation was not only a safety rule) / L |
| Reason distribution | Count of each reason code across escalations |
| Threshold sweep | The above, recomputed by replaying stored predictions at thresholds 0.50–0.95 |

Safety-rule escalations are excluded from "unnecessary" because they are intended even when the prediction is right.

## 5. What the application already records

Each evaluation stores: domain, operation, request text, intent confidence, every entity's value, normalised value and confidence, which entities were critical, the confidence source (`simulated`, `scenario`, `user-provided`), the threshold used, the decision, reason codes, every check, and the human review (reviewer, resolution, corrected values, which values changed). `GET /api/export?format=csv|json` exports all of it. Human corrections are a second, realistic source of ground truth: a corrected value marks a wrong prediction.

## 6. Suggested experiment plan (future work)

1. **Real predictions.** Replace `interpreter.py` with a trained joint intent-and-slot model (for example a small BERT-style model fine-tuned on a public task-oriented dataset, or on a labelled dataset built for the four domains). Keep the output shape unchanged.
2. **Labelled test sets per domain.** Several hundred requests per domain with gold intent and slot values, including deliberately ambiguous, incomplete and noisy requests. Report how the data were collected.
3. **Calibration.** Measure expected calibration error per domain and per entity type before and after temperature scaling.
4. **Policies to compare.** (a) intent-only threshold; (b) intent + critical-entity threshold (this project's baseline); (c) per-domain thresholds chosen on a validation split; (d) per-operation thresholds weighting irreversible actions; (e) a learned deferral baseline if time allows.
5. **Analysis.** Risk–coverage curves per domain; unsafe automation at matched coverage; share of escalations caused by missing vs. uncertain information; bootstrap confidence intervals.
6. **Human cost.** Optionally time the review step in the dashboard to estimate review workload.

## 7. Threats to validity

- Simulated and hand-set confidence scores carry no information about real model behaviour. Results on them demonstrate the pipeline, nothing more.
- Ground truth in the demo scenarios was written by the author, including two deliberately overconfident errors; the unsafe-automation figure on demo data is therefore designed, not observed.
- Four synthetic domains with small entity sets may not represent real deployments.
- The rule-based interpreter's single fixed score makes every extracted value pass at 0.80; any claim about thresholds requires real scores.
- A global threshold assumes comparable calibration across entity types, which the literature suggests is often not the case.

## 8. References

- Bondi, E., et al. (2022). Role of Human-AI Interaction in Selective Prediction. *AAAI*.
- Chow, C. K. (1970). On optimum recognition error and reject tradeoff. *IEEE Transactions on Information Theory*, 16(1).
- Geifman, Y., & El-Yaniv, R. (2017). Selective Classification for Deep Neural Networks. *NeurIPS*.
- Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On Calibration of Modern Neural Networks. *ICML*.
- Hendrickx, K., Perini, L., Van der Plas, D., Meert, W., & Davis, J. (2024). Machine Learning with a Reject Option: A Survey. *Machine Learning*. https://mlanthology.org/mlj/2024/hendrickx2024mlj-machine
- Kamath, A., Jia, R., & Liang, P. (2020). Selective Question Answering under Domain Shift. *ACL*. https://aclanthology.org/2020.acl-main.503
- Madras, D., Pitassi, T., & Zemel, R. (2018). Predict Responsibly: Improving Fairness and Accuracy by Learning to Defer. *NeurIPS*.
- Mozannar, H., & Sontag, D. (2020). Consistent Estimators for Learning to Defer to an Expert. *ICML*.
- Singh, M., Srikantha, A., & Lakhanpal, S. (2026). Cost-Sensitive Conformal Prediction and Human-in-the-Loop Abstention for Imbalanced High-Stakes Decision Support: A Multi-Domain Benchmark. arXiv:2607.27143. https://arxiv.org/abs/2607.27143
- Sun, Y.-J., Dey, S., Hakkani-Tür, D., & Tur, G. (2024). Confidence Estimation for LLM-Based Dialogue State Tracking. arXiv:2409.09629. https://arxiv.org/abs/2409.09629
- van Niekerk, C., et al. (2020). Knowing What You Know: Calibrating Dialogue Belief State Distributions via Ensembles. *Findings of EMNLP*. https://arxiv.org/abs/2010.02586
- van Niekerk, C., et al. (2021). Uncertainty Measures in Neural Belief Tracking and the Effects on Dialogue Policy Performance. arXiv:2109.04349. https://arxiv.org/abs/2109.04349
- Cost-Sensitive Learning to Defer to Multiple Experts with Workload Constraints (2024). arXiv:2403.06906. https://arxiv.org/abs/2403.06906

Verify every reference against the original paper before citing it in the report.
