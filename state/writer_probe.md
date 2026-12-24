# Writer test

Run at 2026-12-24T08:41:12+00:00 UTC. Nothing was posted or queued by this test. Time allowed: 14.0 minutes.

## 0. Is the key itself accepted?

- **Yes.** The list of models came back (HTTP 200, 75 models). That request asks no model anything, so it works even while the models are busy.
- Headers about limits or the tier on that answer: {}; all header names: Alt-Svc, Content-Encoding, Content-Type, Date, Server, Server-Timing, Transfer-Encoding, Vary, X-Content-Type-Options, X-Frame-Options, X-XSS-Protection
- The configured models on that list: `gemini-4-hydrogen` yes, `gemini-helium` yes, `gemini-3.8-flash` yes
- Text models this key may ask: gemini-2.5-flash, gemini-2.5-flash-lite, gemini-2.5-pro, gemini-3-flash-preview, gemini-3.1-flash-lite, gemini-3.1-flash-lite-preview, gemini-3.1-pro-preview, gemini-3.1-pro-preview-customtools, gemini-3.5-flash, gemini-3.5-flash-lite, gemini-3.5-transcribe, gemini-3.6-flash, gemini-3.7-flash, gemini-3.8-flash, gemini-4-argon, gemini-4-carbon, gemini-4-helium, gemini-4-hydrogen, gemini-4-neon, gemini-decision-1, gemini-decision-2, gemini-flash-latest, gemini-flash-lite-latest, gemini-helium, gemini-nano-banana-2.1, gemini-nano-banana-3, gemini-omni-1.1-flash, gemini-omni-1.2-flash, gemini-omni-flash-preview, gemini-pro-latest, gemini-transcribe-1, gemma-4-26b-a4b-it, gemma-4-31b-it

## 1. Which models answer?

Asked: `gemma-4-26b-a4b-it`, `gemma-4-31b-it`. The plainest request there is (the quick-start example); a model that says it is busy is asked 2 times, 30 s apart.

- `gemma-4-26b-a4b-it`: no answer (HTTP 503, 503; the last try took 0.2 s; the list says it supports: generateContent, countTokens)
  - Error: {"error":{"message":"gemma-4-26b-a4b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemma-4-31b-it`: no answer (HTTP 503, none; the last try took 30.1 s; the list says it supports: generateContent, countTokens)
  - Error: ReadTimeout: HTTPSConnectionPool(host='generativelanguage.googleapis.com', port=443): Read timed out. (read timeout=30)

**Stopped here:** no model answered, so the rest was not tried.

Requests sent by this test: 4, 'busy' answers included. Requests Google counted today, by model: {"gemma-4-31b-it": 3, "gemma-4-26b-a4b-it": 4}.
