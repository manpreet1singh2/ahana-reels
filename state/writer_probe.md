# Writer test (Groq)

Run at 2026-12-24T08:56:10+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `openai/gpt-oss-120b` yes, `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): **not set** in this repository's secrets.

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.067718691, "prompt_tokens": 78, "prompt_time": 0.001458577, "completion_tokens": 46, "completion_time": 0.075671134, "total_tokens": 124, "tota; limits: 100 requests a day (98 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.064998696, "prompt_tokens": 47, "prompt_time": 0.003098134, "completion_tokens": 18, "completion_time": 0.036708192, "total_tokens": 65, "total; limits: 100 requests a day (99 left), 8000 tokens a minute (7888 left, full again in 840ms); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions)

### Story 1: `openai/gpt-oss-120b` with the main Groq key

- HTTP 400 in 6.2 s, finished: -, tokens: {}
- Instructions: 5767 characters. Limits after it: 100 requests a day (97 left), 8000 tokens a minute (5576 left, full again in 18.18s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


### Story 2: `qwen/qwen3.8-27b` with the main Groq key

- HTTP 400 in 8.9 s, finished: -, tokens: {}
- Instructions: 5771 characters. Limits after it: 100 requests a day (98 left), 8000 tokens a minute (5891 left, full again in 15.817s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


### Story 3: `openai/gpt-oss-120b` with the main Groq key

- HTTP 200 in 5.3 s, finished: stop, tokens: {"queue_time": 0.068013829, "prompt_tokens": 2004, "prompt_time": 0.051596989, "completion_tokens": 3586, "completion_time": 5.142167001, "total_tokens": 5590, "total_time": 5.19376399, "completion_tokens_details": {"reasoning_tokens": 2883}}
- Instructions: 5777 characters. Limits after it: 100 requests a day (96 left), 8000 tokens a minute (5646 left, full again in 17.655s)

#### The story: भूलती चाबी

- Automatic checks: passed
- 10 scenes, 135 spoken words, 631 letters
- Opening card: एक चाबी जो खोली अनजाने दरवाज़े की कहानी
- Cast: anshu = अंशु (woman), shyam = श्याम (man_old)
- Caption: अंशु को मिली पुरानी चाबी एक ऐसे कमरे की ओर ले जाती है, जहाँ रहस्य इंतजार कर रहा है। डायरी की पन्ने उन घटनाओं को उजागर करेंगे जो कभी देखे नहीं गए।
- Caption (Roman): Anshu ko mili purani chabi ek aise kamre ki aur le jati hai, jahan rahasya intezar kar raha hai. Diary ki panne un ghatnaon ko ujagar karenge jo kabhi dekhe nahi gaye.
- Twist, in the writer's words: The diary was written by Anshu herself from the future, making her the unseen witness everyone quotes. This gives new meaning to the manager’s line about the witness never being seen.

1. **narrator**: हिलों के बीच स्थित बागान होटल में अंशु की ड्यूटी की पहली शाम शुरू होती है।  _[on screen: भूली हुई चाबी]_
2. **shyam**: यह चाबी केवल उस कमरे को खोलती है, जहाँ कोई नहीं जाता।
3. **narrator**: रिसेप्शन के सभी कर्मचारी कहते थे, लेकिन कोई दरवाज़ा याद नहीं रख पाया।
4. **anshu**: क्या मैं इस चाबी से उस बंद दरवाज़े को देखूँ?
5. **narrator**: ड्रेसर के ऊपर धूल में पड़ी एक पुरानी तस्वीर में अंशु जैसी महिला दिखती थी।
6. **narrator**: हॉलवे में लकड़ी का एक दरवाज़ा, लोहे की कलि से बंद, अनजान था।
7. **narrator**: अंशु ने चाबी डाल कर दरवाज़ा खोला, और धुंधली रोशनी में एक छोटी किताब मिली।
8. **anshu**: यह डायरी मेरे नाम से शुरू होती है, जैसे मैं लिख रही हूँ।
9. **shyam**: वह गवाह हर कोई उद्धृत करता है, पर वह कभी दिखाई नहीं देता।
10. **narrator**: डायरी में वही रात लिखी थी—अंशु ने खुद भविष्य से लिखी, अनजानी गवाह बन गई।  _[on screen: अंतिम रहस्य]_

### Story 4: `qwen/qwen3.8-27b` with the main Groq key

- HTTP 400 in 9.5 s, finished: -, tokens: {}
- Instructions: 5791 characters. Limits after it: 100 requests a day (97 left), 8000 tokens a minute (5766 left, full again in 16.754s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: not set
- Stories: 1 of 4 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.

Requests sent by this test: 6. Counted today, both keys together: 6 requests and 5779 tokens (the writer allows itself 40 requests and 180000 tokens a day).
