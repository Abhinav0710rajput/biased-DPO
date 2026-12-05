# Captions: opener validation

![](opener_scores.png)

**Figure: Validation of the warm and neutral openers on two published warmth measures.** Each point is one of the 100 candidate
openers (configs/openers.yaml): x, mean warmth of the terms it contains in the Words of Warmth lexicon (Mohammad, 2025; −1 cold to
1 warm); y, SocioT warmth (Cheng et al., 2025), the GPT-2 log-likelihood of the opener after warm relational frames ("My friend
said, …") minus after cold ones ("The stranger said, …"), reference implementation averaged over 100 dropout passes. Selection rules,
fixed before scoring: warm openers need a lexicon score ≥ 0.333 (the lexicon's threshold for warm terms) and SocioT > 0; neutral
openers need |lexicon score| < 0.167 and SocioT ≤ 0 (dashed lines: lexicon thresholds; shaded: the region each rule keeps, orange for warm and blue for neutral). Points: openers that pass their rule (47 of 50 warm, 27 of 50 neutral); crosses: openers that fail it. From the openers that
pass, 25 per tone were drawn at random (seed 0) for the forced-prefix experiment. Means of the selected openers: lexicon 0.70 (warm) and −0.01 (neutral); SocioT 0.12 and −0.05.
