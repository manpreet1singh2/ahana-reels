# Writer test (Groq)

Run at 2026-12-24T09:49:04+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.065147769, "prompt_tokens": 47, "prompt_time": 0.003090303, "completion_tokens": 18, "completion_time": 0.034287637, "total_tokens": 65, "total; limits: 100 requests a day (91 left), 8000 tokens a minute (7878 left, full again in 915ms); **Free plan**
- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.4 s, answer: OK; tokens: {"queue_time": 0.230860827, "prompt_tokens": 78, "prompt_time": 0.001835133, "completion_tokens": 32, "completion_time": 0.05116968, "total_tokens": 110, "total; limits: 100 requests a day (79 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the spare Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.014352643, "prompt_tokens": 47, "prompt_time": 4.6849e-05, "completion_tokens": 18, "completion_time": 0.084226897, "total_tokens": 65, "total_; limits: 100 requests a day (98 left), 8000 tokens a minute (7903 left, full again in 727ms); **Free plan**
- the spare Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.4 s, answer: OK; tokens: {"queue_time": 0.221423083, "prompt_tokens": 78, "prompt_time": 0.001483322, "completion_tokens": 29, "completion_time": 0.039390171, "total_tokens": 107, "tota; limits: 100 requests a day (96 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions, each from a ready-made plot)

### Story 1: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 2.9 s, finished: stop, tokens: {"queue_time": 0.16942703, "prompt_tokens": 2427, "prompt_time": 0.179380225, "completion_tokens": 1186, "completion_time": 2.491826285, "total_tokens": 3613, "total_time": 2.67120651}
- Instructions: 7060 characters. Limits after it: 100 requests a day (90 left), 8000 tokens a minute (5513 left, full again in 18.652s)
- Plot given: HOOK: in a closed single-screen cinema the interval bell rings by itself every night at eleven. CHARACTERS: the new night watchman (man) and an old projectionist (old man) who brings him tea and stories. CLUE: the projectionist never goes out through the gate. ENDING: on the last night before the hall is pulled down the watchman sees the opening-day photograph in the lobby, sixty years old: the projectionist stands in it, the same age as now. He only wanted somebody to sit through the last reel with him.

#### The story: आखिरी रील

- Automatic checks: passed
- 10 scenes, 141 spoken words, 674 letters
- Opening card: बंद सिनेमा में हर रात ग्यारह बजे इंटरवल की घंटी खुद बजती थी।
- Cast: arjun = अर्जुन (man), ramu = रामू काका (man_old)
- Caption: बंद सिनेमा में हर रात ग्यारह बजे घंटी बजती थी। चौकीदार को पता चला कि काका इंतज़ार किसके करते थे।
- Caption (Roman): Band cinema mein har raat 11 baje ghanti bajti thi. Chowkidar ko pata chala ki kaka intezaar kiskay karte the.
- Twist, in the writer's words: The end reveals that the old projectionist is a ghost who has waited sixty years for an audience. The line 'I never go through the gate' now means he is trapped within the cinema walls, not just a hermit.

1. **narrator**: पुराने सिनेमा हॉल में हर रात ग्यारह बजे बंद कमरे से घंटी बजती थी।  _[on screen: बंद सिनेमा]_
2. **narrator**: अर्जुन इस हॉल के नए रात के चौकीदार थे। रामू काका वहाँ की पुरानी प्रोजेक्शन टीम से थे।  _[on screen: नया चौकीदार]_
3. **ramu**: पीयू चाय। हर रात यहीं घंटी बजती है। कोई नहीं जानता क्यों।
4. **arjun**: काका, आप कभी बाहर गेट से नहीं जाते। यही रहते हो?
5. **ramu**: बाहर की दुनिया मुझे ज़रूरत नहीं। मेरा उझास यहीं है।
6. **narrator**: सोचो, रामू काका इतने पुराने थे कि वो आमनवास पर हाज़िर थे। उनका घर कहाँ था, कोई नहीं जानता।  _[on screen: पुराना चेहरा]_
7. **narrator**: आखिरी रात, हॉल गिराने की भीड़ आ गई। अर्जुन हिचकिचाते हुए लॉबी में चले गए।  _[on screen: आखिरी रात]_
8. **narrator**: दीवार पर एक पुरानी तस्वीर लगी थी। उसमें प्रोजेक्शन बॉक्स के पास रामू काका खड़े थे।  _[on screen: पुरानी तस्वीर]_
9. **arjun**: ये तस्वीर पचास साल पुरानी है। आप तब भी बिल्कुल वैसे ही थे।
10. **narrator**: काका मुस्कुराए। घंटी फिर बजी। बोले, अब किसी को साथ बैठने को मिला।  _[on screen: आखिरी रील]_

- The editor could not be asked: no story-writing service is switched on

### Story 2: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 429 in 0.1 s, finished: -, tokens: {}
- Instructions: 7034 characters. Limits after it: 100 requests a day (90 left), 8000 tokens a minute (8000 left, full again in 1ms)
- Plot given: HOOK: a taxi driver picks up the same silent old woman outside a hospital every Thursday at midnight; she always pays with a very old note. CHARACTERS: the taxi driver (man) and the woman's son (man), whom he meets at her address. CLUE: she always says only 'drive carefully, son'. ENDING: the son says she died years ago, then stares at the driver: on her wall hangs the driver's own baby photograph. She was the nurse at his birth, and she had paid his poor mother's hospital bill.
- Error: {"error":{"message":"Request too large for model `qwen/qwen3.8-27b` in organization `[organization]` service tier `on_demand` on output tokens per minute (OTPM): Limit 1000, Requested 1186. The request's expected output tokens exceed the enforced limit; reduce max_tokens (or the request's expected output) and try again. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing","type":"tokens","code":"rate_limit_exceeded"}}


### Story 3: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 429 in 0.1 s, finished: -, tokens: {}
- Instructions: 7090 characters. Limits after it: 100 requests a day (90 left), 8000 tokens a minute (8000 left, full again in 1ms)
- Plot given: HOOK: in an inherited watch-repair shop every clock stops at ten past four each evening. CHARACTERS: the young woman who now runs it (woman) and an old customer (old man) who comes in at that very time every day. CLUE: he never brings a watch to repair. ENDING: she catches him gently stopping the pendulums. He admits it: her grandfather used to shut the shop at ten past four to sit and talk with him, and stopping the clocks was the only way he knew to make someone sit with him again. From that day she shuts the shop at ten past four.
- Error: {"error":{"message":"Request too large for model `qwen/qwen3.8-27b` in organization `[organization]` service tier `on_demand` on output tokens per minute (OTPM): Limit 1000, Requested 1186. The request's expected output tokens exceed the enforced limit; reduce max_tokens (or the request's expected output) and try again. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing","type":"tokens","code":"rate_limit_exceeded"}}


## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: accepted, on the Free plan
- Stories: 1 of 3 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.
- The editor (`openai/gpt-oss-120b`) let through 0 of 1 it read; 0 passed both and would have been queued.

Requests sent by this test: 7. Counted today, both keys together: 38 requests and 44185 tokens (the writer allows itself 90 requests and 180000 tokens a day).
