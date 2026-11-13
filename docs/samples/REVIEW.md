# Quality review: real-LLM feeds, 2026-11-13

Reviewer: the implementing agent (one reviewer, not the owner). Treat the counts below as a first
estimate. The owner's own judgment is still needed.

Run: `run-5a8639b49693` on `uln`, dev stack `metafeed-dev`. Model `cl/deepseek/deepseek-v4-flash`
through the Mirza AI gateway (reasoning off). Feeds from 19 catalog RSS sources fetched at
02:53 UTC. Window 36 hours, judge allowance 30 stories per project per day, feed cap 15, at most
5 suggestions from outside the project.

"Good" means on topic and worth the reader's time. "Weak" means related but low value or a
repeat. "Wrong" means off topic.

## iran-economy-fx: 6 items (2 from outside), 3 good, 3 weak, 0 wrong

| # | Item | Verdict |
|---|---|---|
| 1 | قیمت یوان چین، دلار، یورو و انواع ارزها امروز | good: the daily FX rate list |
| 2 | قیمت طلا و سکه امروز پنجشنبه / کاهش قیمت سکه | good (the first gold item) |
| 3 | قیمت طلا امروز ۲۱ آبان … هر گرم طلای ۱۸عیار | weak: the same gold price story as #2, from another source |
| 4 | قیمت دلار کانادا، امروز پنجشنبه (outside) | weak: a routine price line for a minor currency |
| 5 | قیمت طلا ۱۸ عیار امروز پنجشنبه / افزایش قیمت طلا | weak: the third gold price story of the day |
| 6 | بانکداری ایران ۳۰ سال عقب‌تر از جهان … (outside) | good: banking, inflation, central bank |

An earlier run of the same code base on the same morning (before the review fixes) also picked
«قیمت دلار استرالیا» (weak) and an interview on grain trade revenue (good, at the edge of the
topic). The judge's answers vary a little between runs, and the 36-hour window moves.

## ai-language-models: 9 items (1 from outside), 7 good, 2 weak, 0 wrong

| # | Item | Verdict |
|---|---|---|
| 1 | هوش مصنوعی جدید گوگل برای تصمیم‌گیری (Gemini Decision) | good |
| 2 | «قدرت پردازشی هوش مصنوعی» هدف تازهٔ حملات | good (security effect of AI) |
| 3 | جمنای در پیکسل ۱۰ | good |
| 4 | تحقیق سئو با هوش مصنوعی | weak: a marketing how-to article |
| 5 | اپل مک‌های خانگی را به سرور هوش مصنوعی تبدیل می‌کند | good |
| 6 | مدیرعامل مایکروسافت: بحران هویت کارکنان | good (effect on work, which the topic asks for) |
| 7 | غیرفعال‌کردن هوش مصنوعی در نتایج بینگ | weak: a minor product setting |
| 8 | اپل و سامسونگ به هوش مصنوعی چینی روی آوردند | good |
| 9 | جریمهٔ دانشگاه‌ها برای تقلب با هوش مصنوعی (outside) | good |

There is no research paper in this feed. The project's arXiv cs.CL feed returned an empty
channel at fetch time, as it also did in the step-1 run (see Blockers in the PR).

## cognitive-science: 2 items (0 from outside), 2 good, 0 weak, 0 wrong

| # | Item | Verdict |
|---|---|---|
| 1 | A surprising brain difference may explain why some kids struggle with math | good |
| 2 | Crows can make decisions twice as fast as humans | good |

The feed is too thin to be useful. Only 2 ScienceDaily stories fell inside the 36-hour window,
arXiv q-bio.NC was empty, and no Persian catalog source covers the topic. The judge rejected all
the Persian general-news matches in earlier runs, which is correct.

## Compared with the keyword-only run (step 1, 2026-11-12, FakeLLM)

The two runs are on different days, so the content differs. Compare the rates, not the items.

| Project | Keyword-only: items / on topic | Real LLM: items / good / weak / wrong |
|---|---|---|
| iran-economy-fx | 15 / about 3 (crypto, cars, games, Nvidia, G7 politics made up the rest) | 6 / 3 / 3 / 0 |
| ai-language-models | 15 / about 12 (with Telegram duplicates) | 9 / 7 / 2 / 0 |
| cognitive-science | 14 / about 1 (religion, recipes, architecture made up the rest) | 2 / 2 / 0 / 0 |
| Total | 44 / about 16 (36%) | 17 / 12 good (71%) / 5 weak / 0 wrong |

Other changes you can see in the files:
- Summaries are real Persian summaries in 1 to 3 sentences, not the first lines of the source.
- Half-spaces are kept («می‌کند», «آن‌ها», «مدل‌های»). The step-1 files show «میکند», «مدلهای».
- "Why this is here" is a real reason, not a list of matched keywords.
- Each item from outside the project is marked as an outside suggestion.

## Weak spots to fix next (not done in this change)

1. **Same-day price stories repeat.** Three gold price items from two sources did not merge,
   because the numbers and wording differ. Dedupe (MinHash, Jaccard 0.5) only catches rewrites
   of the same text. Next step: group the same story by a title and entity check, or ask the
   judge to compare against today's earlier picks.
2. **Routine price lines take space.** Daily prices of minor currencies (CAD here) are on topic but low value. A
   reader's rejections teach the judge this over time (rejected titles go into the judge prompt).
   A default rule against routine price lists is a product decision for the owner.
3. **Thin feeds for low-volume topics.** A 36-hour window is short for sources that publish once
   a day. Options: a longer window for the first run of a new project, or more catalog sources.
4. **arXiv RSS gives empty channels.** The arXiv query interface works but its robots.txt
   disallows all agents, so Metafeed does not use it.
