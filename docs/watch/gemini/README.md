# Live Gemini field confirmation

On 29 December 2026, Domproof used Gemini Helium to confirm the repository search field on GitHub's live search page. The GitHub label still matched the saved workflow. This check exercised real inference, browser execution and result validation. It did not encounter selector drift or establish a repair rate.

| Attempt | Provider time | Outcome | Budget reserved |
|---|---:|---|---:|
| [First request](timeout.json) | 30.408 s | No response before the original timeout. The run stopped before filling the field. | $0.02 |
| [New run](run.json) | 49.642 s | HTTP 200. Gemini confirmed the field and Playwright returned two repositories. | $0.02 |

For the second run, we changed the read timeout to 65 seconds and selected [minimal thinking](https://aistudio.google.com/docs/thinking) for Helium. We changed both settings between attempts, so this comparison cannot isolate the effect of either change.

The provider reported 153 input and 6 output tokens for the successful call. The run took 54.68 seconds from creation to completion. Field selection happens within the click step. The separate confirmation event records the same provider time after verification. Do not add those durations together. No response usage was available for the first request. The two reservations total $0.04 against a configured $0.16 budget. Actual provider billing is unknown.

[View the dashboard record](run.png) · [View the opt in check](../../../benchmarks/gemini_live.py)

## What the model saw

The runner sent a fixed instruction and the keywords `github` and `search` from one visible editable textbox. It withheld the user's query, raw label, page markup, screenshots and browser session. The model could return an index or abstain. Domproof required agreement with the known control before entering the public search terms on GitHub.

After navigation, the runner checked the search destination, heading and repository links. The benchmark independently checked the full names of [oss-invisible/playwright](https://github.com/oss-invisible/playwright) and [microsoft/playwright-python](https://github.com/microsoft/playwright-python) through GitHub's public API. It did not evaluate search ranking.

## Run deliberately

Follow the [cloud setup](../README.md#optional-cloud-fallback). On the dashboard, select **GitHub repositories**, enable local repair, then select **Confirm the known field on this run** under **Gemini assistance**. The default is **Off**. The fallback option can avoid a provider call when ordinary lookup or local repair succeeds.

To reproduce the specific check, use a fresh output directory and the following command. It authorizes one potentially billable request. The script refuses to overwrite an existing directory. Routine tests and CI do not run it.

```bash
python -m benchmarks.gemini_live --allow-paid-call --out .domproof/next-gemini-check
```
