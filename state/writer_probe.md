# Writer test

Run at 2026-12-24T08:05:30+00:00 UTC. Nothing was posted or queued by this test. Time allowed: 14.0 minutes.

## 0. Is the key itself accepted?

- **Yes.** The list of models came back (HTTP 200, 75 models). That request asks no model anything, so it works even while the models are busy.
- Headers about limits or the tier on that answer: {}; all header names: Alt-Svc, Content-Encoding, Content-Type, Date, Server, Server-Timing, Transfer-Encoding, Vary, X-Content-Type-Options, X-Frame-Options, X-XSS-Protection
- The configured models on that list: `gemini-4-hydrogen` yes, `gemini-helium` yes, `gemini-3.8-flash` yes
- Text models this key may ask: gemini-2.5-flash, gemini-2.5-flash-lite, gemini-2.5-pro, gemini-3-flash-preview, gemini-3.1-flash-lite, gemini-3.1-flash-lite-preview, gemini-3.1-pro-preview, gemini-3.1-pro-preview-customtools, gemini-3.5-flash, gemini-3.5-flash-lite, gemini-3.5-transcribe, gemini-3.6-flash, gemini-3.7-flash, gemini-3.8-flash, gemini-4-argon, gemini-4-carbon, gemini-4-helium, gemini-4-hydrogen, gemini-4-neon, gemini-decision-1, gemini-decision-2, gemini-flash-latest, gemini-flash-lite-latest, gemini-helium, gemini-nano-banana-2.1, gemini-nano-banana-3, gemini-omni-1.1-flash, gemini-omni-1.2-flash, gemini-omni-flash-preview, gemini-pro-latest, gemini-transcribe-1, gemma-4-26b-a4b-it, gemma-4-31b-it

## 1. Which models answer?

Asked: `gemma-4-31b-it`, `gemma-4-26b-a4b-it`. The plainest request there is (the quick-start example); a model that says it is busy is asked 2 times, 30 s apart.

- `gemma-4-31b-it`: no answer (HTTP 503, 503; the last try took 0.2 s; the list says it supports: generateContent, countTokens)
  - Error: {"error":{"message":"gemma-4-31b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemma-4-26b-a4b-it`: **answered** (HTTP 200; the last try took 7.4 s; through interactions; the list says it supports: generateContent, countTokens)
  - Answer: **Learning patterns from data to make predictions.**
  - Tokens: {"total_tokens": 338, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 9, "total_tool_use_tokens": 0, "total_thought_tokens": 320, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T08:05:56Z", "updated": "2026-12-24T08:05:56Z", "service_tier": "standard", "object": "interaction", "model": "gemma-4-26b-a4b-it"}
  - Headers about limits: {}

## 2. Is this key on the free tier?

- Not checked: no Gemini model answered, and Gemma has no limit that tells the two apart.
- Gemma models cannot be billed with any key: Google's price list has no paid tier for them (aistudio.google.com/docs/pricing, read 24 Dec 2026).

## 3. Three stories written with the real instructions

### Written by `gemma-4-26b-a4b-it`

- Request shape `full` through interactions: HTTP 400 in 0.2 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `plain` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `bare` through interactions: HTTP 200 in 3.0 s, answer: {"ok": true}
- HTTP 503 in 0.7 s after 6 tries, shape `bare` through interactions, tokens: {}
- Error: {"error":{"message":"gemma-4-26b-a4b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

## In short

- Key accepted: yes
- Models that answered: gemma-4-26b-a4b-it; did not: gemma-4-31b-it
- Free tier: not shown either way
- Stories by gemma-4-26b-a4b-it: 0 of 0 passed the automatic checks

Requests sent by this test: 12, 'busy' answers included. Requests Google counted today, by model: {"gemma-4-31b-it": 3, "gemma-4-26b-a4b-it": 4}.
