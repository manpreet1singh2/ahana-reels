# Writer test

Run at 2026-12-24T06:50:34+00:00 UTC. Models asked, in order: `gemini-4-hydrogen`, `gemini-helium`, `gemini-3.8-flash`. Nothing was posted or queued by this test.

## 1. Does the key answer?

- `gemini-4-hydrogen`: HTTP 503 in 50.5 s after 3 tries (a 'high demand' answer is tried again)
  - Answer: (none)
  - Tokens: {}
  - Error: {"error":{"message":"gemini-4-hydrogen is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}
- `gemini-helium`: HTTP (no answer) in 266.5 s after 3 tries (a 'high demand' answer is tried again)
  - Answer: (none)
  - Tokens: {}
  - Error: ReadTimeout: HTTPSConnectionPool(host='generativelanguage.googleapis.com', port=443): Read timed out. (read timeout=90)
- `gemini-3.8-flash`: HTTP 503 in 147.6 s after 3 tries (a 'high demand' answer is tried again)
  - Answer: (none)
  - Tokens: {}
  - Error: {"error":{"message":"gemini-3.8-flash is currently experiencing high demand, spikes in demand are usually temporary. Please try again later.","code":"service_unavailable"}}

**Stopped here:** no model answered, so the rest was not tried.

Requests sent by this test: 3. Requests counted today: 1 (the writer allows itself 12 a day; the free tier allows this model 20).
