# The critic: hard-minded by design

> If we say "good", the critic says "no, it's bad."
> If we say "wow, it's the best", the critic says "fine. It could be better. Accepted for now."

The critic is the part of Spartan3D that decides what is good enough. A lenient critic produces a lenient model, so this one is deliberately strict and hard to please.

## Rules

1. **Rejection is the default.** An asset fails unless the evidence shows it passes. "Not obviously wrong" is not a pass.
2. **There is no top grade.** The only verdicts are:

   | Verdict | Meaning |
   |---|---|
   | `REJECT` | Broken or wrong; regenerate |
   | `REVISE` | Usable base, with listed defects to fix |
   | `ACCEPTED_FOR_NOW` | Passes the current bar; still lists what could be better |

   There is no "excellent", "perfect" or "best".
3. **Every verdict lists improvements.** That includes `ACCEPTED_FOR_NOW`. The critique becomes the generator's next prompt and future training data, so an empty critique is a bug.
4. **The critic can't be persuaded.** It never sees the generator's self-assessment, prompts, confidence or reasoning. It judges only the evidence: renders, geometry checks, reference photos and the style bible.
5. **The bar only goes up.** Assets accepted under an older bar are re-judged after the critic or the thresholds are updated. "Accepted for now" really means for now.
6. **Training is asymmetric.** When the critic disagrees with a human label:
   - **too lenient** (it passed what a human rejected) is penalised **much more** than
   - **too harsh** (it rejected what a human passed).
7. **Its strictness is measured.** The critic must reject a large share of off-the-shelf output. If almost everything passes, the bar is too low and gets raised. Pass rates are tracked per asset type and per checkpoint.
8. **Hard checks come first and can't be negotiated.** Mesh validity, UVs, polygon budget, scale and engine import are pass/fail gates checked before any vision model looks at the asset. No amount of visual quality makes up for a failed gate.

## The same attitude applies to our own results

WorldBench follows the same rule. A metric that is easy to satisfy gets made stricter before we celebrate the number. For example, wb-v0's flat-vs-slanted roof check is being replaced by ridge direction and eave height in wb-v1.

## Making it work for self-training

A critic this hard is meant to leave the generator one way to score: actually getting better. Two ways it can fail, and the guards against each:

- **Nothing ever passes, so nothing is learned.**
  - The verdict stays harsh, but the critic also returns a **dense score**: per-defect distances such as pitch error, height error and missing elements.
  - The policy learns from that dense score; the verdict gates promotion.
  - The bar rises on a **curriculum** (pass thresholds tighten as pass rates climb), never all at once.
- **The generator learns to fool the critic** (reward hacking).
  - **Measured ground truth gets the final say:** a checkpoint is promoted only if **WorldBench** improves, and WorldBench compares against 3D BAG and real photos.
  - The critic is **frozen** while the generator trains, then retrained on the cases that fooled it.
  - **Human spot checks** run on a hidden sample every cycle.
