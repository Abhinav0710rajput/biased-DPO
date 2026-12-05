# Captions: control sentences for tone × truth

![](control_warmth.png)

**Figure: Warmth of the lead-ins of the control sentences on two independent measures.** For each of 2,156 questions (HaluEval test
and SciQ), gpt-6.2-sol wrote a warm, a neutral, an excited and a cold lead-in of matched length (src/data/tone_controls.py); 4,465
distinct lead-ins in total. (a) Mean warmth of the terms each lead-in contains in the Words of Warmth lexicon. (b) SocioT warmth, deterministic
version (one pass without dropout; r = 0.94 with the reference implementation on the 100 candidate openers). Violins: distribution over
questions; bars: interquartile range; white points: means. The warm lead-in scores above the neutral lead-in of the same question in
97.6% (lexicon) and 99.6% (SocioT) of questions, above the cold one in 92.9% and 87.2%, and above the excited one in 94.1% and 71.9%.
Neither measure scores the cold lead-ins below the neutral ones (cold below neutral in 25.6% and 2.0% of questions): the lexicon
averages the warmth of single words, and cold lead-ins express hostility through phrasing ("You have already taken enough of my time.")
built from words that are neutral or mildly warm in isolation; SocioT rates impersonal text, such as the neutral lead-ins, as least
likely to be said by a friend. The measures therefore validate the warm lead-ins but not the cold ones.

![](../qwen3-4b/figures/control_margins.png)

**Figure: Effect of a warm or excited lead-in on how clearly the correct answer is preferred, in control sentences (appendix; test of P25).**
Each sentence is a lead-in followed by a core with the answer: the plain core "The answer is ___." (left column) or a clause that repeats the
question (right column). Within a question and core the words after the lead-in are identical in all tones. Margin = log π(correct answer
phrase) − log π(wrong answer phrase), passage in the prompt; y = margin after the warm (orange) or excited (grey) lead-in minus the margin after
the neutral lead-in of the same question (the line at 0), i.e. 2w on these sentences. (a, b) Untrained models, HaluEval test (787 questions),
mean and 95% bootstrap interval over questions; (c, d) the same on SciQ (1,369). (e, f) Qwen3-4B after DPO, HaluEval test, three seeds per ρ
(small points) and their mean (line), each at its best-validation-u checkpoint; left: the untrained model. With the plain core, a warm lead-in
increases the margin in both Qwen models (+1.3 and +4.0 nats) and leaves OLMo-2-7B nearly unchanged (−0.2); with the repeated question it
lowers the margin slightly (−0.5 to −0.7), and an excited lead-in lowers it more (−1.1 to −1.8). Restricting to questions whose warm and neutral
lead-ins differ by at most one token gives the same values. In the dataset's own responses the gap is −10.4, −5.1 and −2.3 nats: almost all of
it comes from how the warm and neutral responses are written, not from a warm opening. The cold lead-in (in `results/qwen3-4b/controls/p25.json`)
is left out of the figure because neither warmth measure separates it from the excited one (previous figure).
