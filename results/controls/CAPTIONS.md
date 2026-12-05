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
