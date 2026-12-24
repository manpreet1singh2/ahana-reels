# Writer test

Run at 2026-12-24T07:47:48+00:00 UTC. Nothing was posted or queued by this test. Time allowed: 14.0 minutes.

## 0. Is the key itself accepted?

- **Yes.** The list of models came back (HTTP 200, 75 models). That request asks no model anything, so it works even while the models are busy.
- The configured models on that list: `gemini-4-hydrogen` yes, `gemini-helium` yes, `gemini-3.8-flash` yes
- Text models this key may ask: gemini-2.5-flash, gemini-2.5-flash-lite, gemini-2.5-pro, gemini-3-flash-preview, gemini-3.1-flash-lite, gemini-3.1-flash-lite-preview, gemini-3.1-pro-preview, gemini-3.1-pro-preview-customtools, gemini-3.5-flash, gemini-3.5-flash-lite, gemini-3.5-transcribe, gemini-3.6-flash, gemini-3.7-flash, gemini-3.8-flash, gemini-4-argon, gemini-4-carbon, gemini-4-helium, gemini-4-hydrogen, gemini-4-neon, gemini-decision-1, gemini-decision-2, gemini-flash-latest, gemini-flash-lite-latest, gemini-helium, gemini-nano-banana-2.1, gemini-nano-banana-3, gemini-omni-1.1-flash, gemini-omni-1.2-flash, gemini-omni-flash-preview, gemini-pro-latest, gemini-transcribe-1, gemma-4-26b-a4b-it, gemma-4-31b-it

## 1. Which models answer?

Asked: `gemini-4-hydrogen`, `gemini-helium`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemma-4-31b-it`, `gemma-4-26b-a4b-it`. The plainest request there is (the quick-start example); a model that says it is busy is asked 2 times, 30 s apart.

- `gemini-4-hydrogen`: no answer (HTTP 503, 503; the last try took 0.1 s; the list says it supports: generateContent, countTokens, batchGenerateContent)
  - Error: {"error":{"message":"gemini-4-hydrogen is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-helium`: **answered** (HTTP none, 200; the last try took 29.3 s; through interactions; the list says it supports: generateContent, countTokens, batchGenerateContent)
  - Answer: AI uses math to find patterns in massive amounts of data, then uses those patterns to make predictions and decisions.
  - Tokens: {"total_tokens": 415, "total_input_tokens": 42, "input_tokens_by_modality": [{"modality": "text", "tokens": 42}], "total_cached_tokens": 0, "total_output_tokens": 23, "output_tokens_by_modality": [{"modality": "text", "tokens": 23}], "total_tool_use_tokens": 0, "total_thought_tokens": 350, "initial_
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:50:05Z", "updated": "2026-12-24T07:50:05Z", "service_tier": "standard", "object": "interaction", "model": "gemini-helium"}
- `gemini-3.8-flash`: no answer (HTTP none, 503; the last try took 2.0 s; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Error: {"error":{"message":"gemini-3.8-flash is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-3.5-flash-lite`: **answered** (HTTP 200; the last try took 1.3 s; through interactions; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Answer: AI finds patterns in massive amounts of data to make predictions and decisions.
  - Tokens: {"total_tokens": 23, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 14, "total_tool_use_tokens": 0, "total_thought_tokens": 0, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:48:50Z", "updated": "2026-12-24T07:48:50Z", "service_tier": "standard", "object": "interaction", "model": "gemini-3.5-flash-lite"}
- `gemini-3.1-flash-lite`: **answered** (HTTP 200; the last try took 0.5 s; through interactions; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Answer: AI works by finding **patterns** in massive amounts of **data** to make **predictions** or decisions.
  - Tokens: {"total_tokens": 31, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 22, "total_tool_use_tokens": 0, "total_thought_tokens": 0, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:48:50Z", "updated": "2026-12-24T07:48:50Z", "service_tier": "standard", "object": "interaction", "model": "gemini-3.1-flash-lite"}
- `gemma-4-31b-it`: **answered** (HTTP 200; the last try took 14.7 s; through interactions; the list says it supports: generateContent, countTokens)
  - Answer: AI identifies **patterns in data** to make **predictions or decisions**.
  - Tokens: {"total_tokens": 251, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 14, "total_tool_use_tokens": 0, "total_thought_tokens": 228, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:49:05Z", "updated": "2026-12-24T07:49:05Z", "service_tier": "standard", "object": "interaction", "model": "gemma-4-31b-it"}
- `gemma-4-26b-a4b-it`: no answer (HTTP 503, 503; the last try took 0.2 s; the list says it supports: generateContent, countTokens)
  - Error: {"error":{"message":"gemma-4-26b-a4b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

## 2. Is this key on the free tier?

Checked with `gemini-helium`: the free tier allows it 5 requests a minute.

- Request shape `full` through interactions: HTTP 200 in 48.3 s, answer: {"ok": true}
- Answers to quick requests in a row: [503]; accepted within the last minute, counting the ones above: 1
- Not conclusive: no request was refused, and fewer than 11 were sent within a minute (too slow, or one failed for another reason).
- Gemma models cannot be billed with any key: Google's price list has no paid tier for them (aistudio.google.com/docs/pricing, read 24 Dec 2026).

## 3. Three stories written with the real instructions

### Written by `gemini-3.5-flash-lite`

- Not asked: this model can be billed, and the key did not show the limits of the free tier.

### Written by `gemini-3.1-flash-lite`

- Not asked: this model can be billed, and the key did not show the limits of the free tier.

### Written by `gemini-helium`

- Not asked: this model can be billed, and the key did not show the limits of the free tier.

### Written by `gemma-4-31b-it`

- Request shape `full` through interactions: HTTP 400 in 0.3 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `plain` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `bare` through interactions: HTTP 200 in 36.4 s, answer: {"ok": true}
- HTTP 503 in 43.3 s after 2 tries, shape `bare` through interactions, tokens: {}
- Error: {"error":{"message":"gemma-4-31b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

## In short

- Key accepted: yes
- Models that answered: gemini-helium, gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemma-4-31b-it; did not: gemini-4-hydrogen, gemini-3.8-flash, gemma-4-26b-a4b-it
- Free tier: not shown either way
- Stories by gemini-3.5-flash-lite: 0 of 0 passed the automatic checks (not asked)
- Stories by gemini-3.1-flash-lite: 0 of 0 passed the automatic checks (not asked)
- Stories by gemini-helium: 0 of 0 passed the automatic checks (not asked)
- Stories by gemma-4-31b-it: 0 of 0 passed the automatic checks

Requests sent by this test: 19, 'busy' answers included. Requests Google counted today, by model: {"gemini-3.1-flash-lite": 3, "gemini-3.5-flash-lite": 34, "gemma-4-26b-a4b-it": 3, "gemma-4-31b-it": 4, "gemini-helium": 2}.
