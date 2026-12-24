# Writer test

Run at 2026-12-24T06:44:21+00:00 UTC with model `gemini-4-hydrogen`. Nothing was posted or queued by this test.

## 1. Does the key answer?

- HTTP 503 in 126.0 s after 6 tries (a 'high demand' answer is tried again), model reported: `gemini-4-hydrogen`
- Answer: (none)
- Tokens: {}
- Error: {"error":{"message":"gemini-4-hydrogen is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

**Stopped here:** the key or the model did not answer, so the rest was not tried.

Requests sent by this test: 1. Requests counted today: 1 (the writer allows itself 12 a day; the free tier allows this model 20).
