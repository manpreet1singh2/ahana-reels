# Writer test

Run at 2026-12-24T07:57:09+00:00 UTC. Nothing was posted or queued by this test. Time allowed: 14.0 minutes.

## 0. Is the key itself accepted?

- **Yes.** The list of models came back (HTTP 200, 75 models). That request asks no model anything, so it works even while the models are busy.
- The configured models on that list: `gemini-4-hydrogen` yes, `gemini-helium` yes, `gemini-3.8-flash` yes
- Text models this key may ask: gemini-2.5-flash, gemini-2.5-flash-lite, gemini-2.5-pro, gemini-3-flash-preview, gemini-3.1-flash-lite, gemini-3.1-flash-lite-preview, gemini-3.1-pro-preview, gemini-3.1-pro-preview-customtools, gemini-3.5-flash, gemini-3.5-flash-lite, gemini-3.5-transcribe, gemini-3.6-flash, gemini-3.7-flash, gemini-3.8-flash, gemini-4-argon, gemini-4-carbon, gemini-4-helium, gemini-4-hydrogen, gemini-4-neon, gemini-decision-1, gemini-decision-2, gemini-flash-latest, gemini-flash-lite-latest, gemini-helium, gemini-nano-banana-2.1, gemini-nano-banana-3, gemini-omni-1.1-flash, gemini-omni-1.2-flash, gemini-omni-flash-preview, gemini-pro-latest, gemini-transcribe-1, gemma-4-26b-a4b-it, gemma-4-31b-it

## 1. Which models answer?

Asked: `gemini-4-hydrogen`, `gemini-helium`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemma-4-31b-it`, `gemma-4-26b-a4b-it`. The plainest request there is (the quick-start example); a model that says it is busy is asked 2 times, 30 s apart.

- `gemini-4-hydrogen`: no answer (HTTP 503, 503; the last try took 0.2 s; the list says it supports: generateContent, countTokens, batchGenerateContent)
  - Error: {"error":{"message":"gemini-4-hydrogen is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-helium`: **answered** (HTTP 503, 200; the last try took 13.7 s; through interactions; the list says it supports: generateContent, countTokens, batchGenerateContent)
  - Answer: AI learns patterns from massive amounts of data to make predictions, decisions, and create new content.
  - Tokens: {"total_tokens": 583, "total_input_tokens": 42, "input_tokens_by_modality": [{"modality": "text", "tokens": 42}], "total_cached_tokens": 0, "total_output_tokens": 20, "output_tokens_by_modality": [{"modality": "text", "tokens": 20}], "total_tool_use_tokens": 0, "total_thought_tokens": 521, "initial_
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:58:16Z", "updated": "2026-12-24T07:58:16Z", "service_tier": "standard", "object": "interaction", "model": "gemini-helium"}
- `gemini-3.8-flash`: no answer (HTTP 503, 503; the last try took 0.1 s; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Error: {"error":{"message":"gemini-3.8-flash is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-3.5-flash-lite`: **answered** (HTTP 200; the last try took 1.7 s; through interactions; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Answer: AI finds patterns in massive data to make predictions or decisions.
  - Tokens: {"total_tokens": 21, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 12, "total_tool_use_tokens": 0, "total_thought_tokens": 0, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:57:22Z", "updated": "2026-12-24T07:57:22Z", "service_tier": "standard", "object": "interaction", "model": "gemini-3.5-flash-lite"}
- `gemini-3.1-flash-lite`: **answered** (HTTP 200; the last try took 0.4 s; through interactions; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Answer: AI works by finding **patterns** in vast amounts of data to make **predictions** or decisions.
  - Tokens: {"total_tokens": 29, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 20, "total_tool_use_tokens": 0, "total_thought_tokens": 0, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:57:22Z", "updated": "2026-12-24T07:57:22Z", "service_tier": "standard", "object": "interaction", "model": "gemini-3.1-flash-lite"}
- `gemma-4-31b-it`: **answered** (HTTP 503, 200; the last try took 18.7 s; through interactions; the list says it supports: generateContent, countTokens)
  - Answer: AI finds **patterns in data** to make **predictions**.
  - Tokens: {"total_tokens": 246, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 12, "total_tool_use_tokens": 0, "total_thought_tokens": 225, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:58:35Z", "updated": "2026-12-24T07:58:35Z", "service_tier": "standard", "object": "interaction", "model": "gemma-4-31b-it"}
- `gemma-4-26b-a4b-it`: **answered** (HTTP 200; the last try took 9.6 s; through interactions; the list says it supports: generateContent, countTokens)
  - Answer: **Learning patterns from data to make predictions.**
  - Tokens: {"total_tokens": 431, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 9, "total_tool_use_tokens": 0, "total_thought_tokens": 413, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:57:32Z", "updated": "2026-12-24T07:57:32Z", "service_tier": "standard", "object": "interaction", "model": "gemma-4-26b-a4b-it"}

## 2. Is this key on the free tier?

Checked with `gemini-3.1-flash-lite`: the free tier allows it 15 requests a minute.

- Request shape `full` through interactions: HTTP 200 in 0.7 s, answer: {"ok": true}
- Answers to quick requests in a row: [200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 0]; accepted within the last minute, counting the ones above: 14
- Not conclusive: no request was refused, and fewer than 31 were sent within a minute (too slow, or one failed for another reason).

Checked with `gemini-3.5-flash-lite`: the free tier allows it 15 requests a minute.

- Request shape `full` through interactions: HTTP 200 in 0.5 s, answer: {
  "ok": true
}
- Answers to quick requests in a row: [200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200]; accepted within the last minute, counting the ones above: 31
- **31 requests within a minute were all accepted. The free tier allows 15 a minute, so at most 30 can pass in any one minute: this key's project very probably has billing switched on. Do not use a Gemini model with this key.**
- Gemma models cannot be billed with any key: Google's price list has no paid tier for them (aistudio.google.com/docs/pricing, read 24 Dec 2026).

## 3. Three stories written with the real instructions

### Written by `gemini-3.1-flash-lite`

- Not asked: this model can be billed, and the key did not show the limits of the free tier.

### Written by `gemini-helium`

- Not asked: this model can be billed, and the key did not show the limits of the free tier.

### Written by `gemini-3.5-flash-lite`

- Not asked: this model can be billed, and the key did not show the limits of the free tier.

### Written by `gemma-4-26b-a4b-it`

- Request shape `full` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `plain` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `bare` through interactions: HTTP 200 in 3.3 s, answer: {"ok": true}
- HTTP 503 in 0.8 s after 2 tries, shape `bare` through interactions, tokens: {}
- Error: {"error":{"message":"gemma-4-26b-a4b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

### Written by `gemma-4-31b-it`

- Request shape `full` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `plain` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `bare` through interactions: HTTP 200 in 6.6 s, answer: {"ok": true}
- HTTP 503 in 0.9 s after 2 tries, shape `bare` through interactions, tokens: {}
- Error: {"error":{"message":"gemma-4-31b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

## In short

- Key accepted: yes
- Models that answered: gemini-helium, gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemma-4-31b-it, gemma-4-26b-a4b-it; did not: gemini-4-hydrogen, gemini-3.8-flash
- Free tier: NOT shown; probably billing is on
- Stories by gemini-3.1-flash-lite: 0 of 0 passed the automatic checks (not asked)
- Stories by gemini-helium: 0 of 0 passed the automatic checks (not asked)
- Stories by gemini-3.5-flash-lite: 0 of 0 passed the automatic checks (not asked)
- Stories by gemma-4-26b-a4b-it: 0 of 0 passed the automatic checks
- Stories by gemma-4-31b-it: 0 of 0 passed the automatic checks

Requests sent by this test: 68, 'busy' answers included. Requests Google counted today, by model: {"gemma-4-31b-it": 3}.
