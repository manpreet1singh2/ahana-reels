# Writer test

Run at 2026-12-24T07:18:02+00:00 UTC. Nothing was posted or queued by this test. Time allowed: 6.0 minutes, because the next post is due in 12 minutes.

## 0. Is the key itself accepted?

- **Yes.** The list of models came back (HTTP 200, 75 models). That request asks no model anything, so it works even while the models are busy.
- The configured models on that list: `gemini-4-hydrogen` yes, `gemini-helium` yes, `gemini-3.8-flash` yes
- Text models this key may ask: gemini-2.5-flash, gemini-2.5-flash-lite, gemini-2.5-pro, gemini-3-flash-preview, gemini-3.1-flash-lite, gemini-3.1-flash-lite-preview, gemini-3.1-pro-preview, gemini-3.1-pro-preview-customtools, gemini-3.5-flash, gemini-3.5-flash-lite, gemini-3.5-transcribe, gemini-3.6-flash, gemini-3.7-flash, gemini-3.8-flash, gemini-4-argon, gemini-4-carbon, gemini-4-helium, gemini-4-hydrogen, gemini-4-neon, gemini-decision-1, gemini-decision-2, gemini-flash-latest, gemini-flash-lite-latest, gemini-helium, gemini-nano-banana-2.1, gemini-nano-banana-3, gemini-omni-1.1-flash, gemini-omni-1.2-flash, gemini-omni-flash-preview, gemini-pro-latest, gemini-transcribe-1, gemma-4-26b-a4b-it, gemma-4-31b-it

## 1. Which models answer?

Asked: `gemini-4-hydrogen`, `gemini-helium`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemma-4-31b-it`, `gemma-4-26b-a4b-it`. The plainest request there is (the quick-start example); a model that says it is busy is asked 2 times, 30 s apart.

- `gemini-4-hydrogen`: no answer (HTTP 503, 503; the last try took 0.1 s; the list says it supports: generateContent, countTokens, batchGenerateContent)
  - Error: {"error":{"message":"gemini-4-hydrogen is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-helium`: no answer (HTTP none, 503; the last try took 4.7 s; the list says it supports: generateContent, countTokens, batchGenerateContent)
  - Error: {"error":{"message":"gemini-helium is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-3.8-flash`: no answer (HTTP 503, 503; the last try took 0.1 s; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Error: {"error":{"message":"gemini-3.8-flash is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-3.5-flash-lite`: **answered** (HTTP 503, 200; the last try took 4.1 s; through interactions; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Answer: AI finds patterns in massive amounts of data to make predictions and decisions.
  - Tokens: {"total_tokens": 23, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 14, "total_tool_use_tokens": 0, "total_thought_tokens": 0, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:19:46Z", "updated": "2026-12-24T07:19:46Z", "service_tier": "standard", "object": "interaction", "model": "gemini-3.5-flash-lite"}
- `gemini-3.1-flash-lite`: **answered** (HTTP 200; the last try took 0.6 s; through interactions; the list says it supports: generateContent, countTokens, createCachedContent, batchGenerateContent)
  - Answer: AI works by analyzing massive amounts of data to find patterns and using those patterns to make predictions or decisions.
  - Tokens: {"total_tokens": 30, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 21, "total_tool_use_tokens": 0, "total_thought_tokens": 0, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:18:36Z", "updated": "2026-12-24T07:18:36Z", "service_tier": "standard", "object": "interaction", "model": "gemini-3.1-flash-lite"}
- `gemma-4-31b-it`: no answer (HTTP none, 503; the last try took 0.1 s; the list says it supports: generateContent, countTokens)
  - Error: {"error":{"message":"gemma-4-31b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemma-4-26b-a4b-it`: **answered** (HTTP 503, 200; the last try took 9.4 s; through interactions; the list says it supports: generateContent, countTokens)
  - Answer: Here are three ways to explain it, depending on how many words you want:

**The Ultra-Short Version:**
Learning patterns from data.

**The One-Sentence Version:**
AI uses algorithms to find patterns in massive amounts of data to make predictions or decisions.

**The Analogy Version:**
Instead of fol
  - Tokens: {"total_tokens": 432, "total_input_tokens": 9, "input_tokens_by_modality": [{"modality": "text", "tokens": 9}], "total_cached_tokens": 0, "total_output_tokens": 81, "total_tool_use_tokens": 0, "total_thought_tokens": 342, "initial_input_tokens": 9}
  - Other fields of the answer: {"status": "completed", "created": "2026-12-24T07:19:55Z", "updated": "2026-12-24T07:19:55Z", "service_tier": "standard", "object": "interaction", "model": "gemma-4-26b-a4b-it"}

## 2. Is this key on the free tier?

Checked with `gemini-3.5-flash-lite`: the free tier allows it 15 requests a minute.

- Request shape `full` through interactions: HTTP 200 in 4.3 s, answer: {"ok": true}
- Answers to quick requests in a row: [200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 200, 429]; accepted within the last minute, counting the ones above: 15
- **Refused for quota: the limits of the free tier apply** (Google's refusal names the free tier).
- Google's words: {"error":{"message":"Rate limit exceeded for model gemini-3.5-flash-lite (limit: 15 requests per minute on Free Tier). Please retry in 41s or upgrade your tier at https://aistudio.google.com/rate-limit.","code":"too_many_requests"}}
- Gemma models cannot be billed with any key: Google's price list has no paid tier for them (aistudio.google.com/docs/pricing, read 24 Dec 2026).

## 3. Three stories written with the real instructions

### Written by `gemma-4-26b-a4b-it`

- Request shape `full` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `plain` through interactions: HTTP 400 in 0.1 s, answer: (none), error: {"error":{"message":"Thinking level is not supported for this model.","code":"invalid_request"}}
- Request shape `bare` through interactions: HTTP 503 in 0.1 s, answer: (none), error: {"error":{"message":"gemma-4-26b-a4b-it is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- HTTP none in 139.1 s after 3 tries, shape `bare` through interactions, tokens: {}
- Error: ReadTimeout: HTTPSConnectionPool(host='generativelanguage.googleapis.com', port=443): Read timed out. (read timeout=139)

### Written by `gemini-3.5-flash-lite`

- Not asked: the test ran out of time.

## In short

- Key accepted: yes
- Models that answered: gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemma-4-26b-a4b-it; did not: gemini-4-hydrogen, gemini-helium, gemini-3.8-flash, gemma-4-31b-it
- Free tier: the limits of the free tier apply
- Stories by gemma-4-26b-a4b-it: 0 of 0 passed the automatic checks (not asked)
- Stories by gemini-3.5-flash-lite: 0 of 0 passed the automatic checks (not asked)

Requests sent by this test: 35, 'busy' answers included. Requests Google counted today, by model: {"gemini-3.1-flash-lite": 1, "gemini-3.5-flash-lite": 16, "gemma-4-26b-a4b-it": 3}.
