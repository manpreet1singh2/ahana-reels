# Writer test (Groq)

Run at 2026-12-24T09:06:49+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `openai/gpt-oss-120b` yes, `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `openai/gpt-oss-120b` yes, `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 3.3 s, answer: OK; tokens: {"queue_time": 0.169205185, "prompt_tokens": 78, "prompt_time": 0.001464836, "completion_tokens": 28, "completion_time": 0.035019549, "total_tokens": 106, "tota; limits: 100 requests a day (89 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.3 s, answer: OK; tokens: {"queue_time": 0.126867908, "prompt_tokens": 47, "prompt_time": 0.007262701, "completion_tokens": 19, "completion_time": 0.148894601, "total_tokens": 66, "total; limits: 100 requests a day (93 left), 8000 tokens a minute (7840 left, full again in 1.2s); **Free plan**
- the spare Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.137773314, "prompt_tokens": 78, "prompt_time": 0.001456785, "completion_tokens": 20, "completion_time": 0.02802551, "total_tokens": 98, "total_; limits: 100 requests a day (97 left), 8000 tokens a minute (7899 left, full again in 757ms); **Free plan**
- the spare Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.4 s, answer: OK; tokens: {"queue_time": 0.267900256, "prompt_tokens": 47, "prompt_time": 0.000378193, "completion_tokens": 19, "completion_time": 0.051791302, "total_tokens": 66, "total; limits: 100 requests a day (97 left), 8000 tokens a minute (7840 left, full again in 1.2s); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions)

### Story 1: `qwen/qwen3.8-27b` (thinking: low) with the main Groq key

- HTTP 400 in 12.0 s, finished: -, tokens: {}
- Instructions: 6185 characters. Limits after it: 100 requests a day (92 left), 8000 tokens a minute (5648 left, full again in 19.157s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


### Story 2: `openai/gpt-oss-120b` (thinking: low) with the main Groq key

- HTTP 200 in 3.1 s, finished: stop, tokens: {"queue_time": 0.170862224, "prompt_tokens": 2112, "prompt_time": 0.053541255, "completion_tokens": 1829, "completion_time": 2.849839866, "total_tokens": 3941, "total_time": 2.903381121, "completion_tokens_details": {"reasoning_tokens": 1119}}
- Instructions: 6198 characters. Limits after it: 100 requests a day (89 left), 8000 tokens a minute (2555 left, full again in 40.837s)

#### The story: बंद फ़ोटोग्राफी

- Automatic checks: REJECTED: a spoken line has digits; numbers must be written as words
- 10 scenes, 145 spoken words, 686 letters
- Opening card: स्टूडियो में घड़ी दो बजे अटकती, लेकिन वह जगह बंद थी।
- Cast: anjali = अंजलि (woman), rahul = राहुल (man_old)
- Caption: अंजलि को स्टूडियो में दो बजे की आवाज़ ने परेशान किया। असली कारण तो बहुत पुराना था।
- Caption (Roman): Anjali ko studio mein do baje ki awaaz ne pareshan kiya. Asli karan to bahut puraana tha.
- Twist, in the writer's words: The twist reveals that the studio has been closed since 2015, so the ticking clock at two o’clock is just an old recording. This reinterprets the earlier clue about the clock being stuck at two o’clock.

1. **narrator**: फ़ोटो स्टूडियो के दरवाज़े पर घड़ी बारह बजे नहीं दिखती, लेकिन आवाज़ दो बजे बजती।  _[on screen: बंद दरवाज़ा]_
2. **narrator**: रायले स्टेशन के क्वार्टर में काम करने वाली अंजलि को यह अजीब लगा।
3. **anjali**: मैं आज की शिफ़्ट में पुराने कमरे की फोटो लेती हूँ, चलो?
4. **narrator**: कमरा तिरछा था, दीवार पर धूल की परत और एक टुटी हुई चाबी मिली।
5. **anjali**: घड़ी की सुई हमेशा दो बजे पर अटकती है, जैसे समय रुका हो।
6. **narrator**: अंजलि ने लाइट बंद कर दी, फिर भी कैमरे की स्क्रीन पर चमकती रोशनी आई।
7. **rahul**: यह जगह तीन साल से खाली है, कोई फोटो नहीं ली जाती यहाँ।
8. **narrator**: अंजलि ने फ़ोटो देखी, पीछे की दीवार पर पुराने स्टाफ की सिग्नेचर और तारीखें लिखी थीं।
9. **narrator**: जब उसने फ़्रेम खोलकर देखा, तो बाहर की खिड़की में बारिश नहीं, बल्कि धुंध की परत थी।
10. **narrator**: यह स्टूडियो २०१५ में बंद हो गया था, घड़ी की दो‑बजे की आवाज़ सिर्फ पुरानी रिकॉर्डिंग थी।  _[on screen: बंद रहस्य]_

### Story 3: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 2.9 s, finished: stop, tokens: {"queue_time": 0.183415886, "prompt_tokens": 2223, "prompt_time": 0.16998467, "completion_tokens": 1152, "completion_time": 2.444762536, "total_tokens": 3375, "total_time": 2.614747206}
- Instructions: 6218 characters. Limits after it: 100 requests a day (93 left), 8000 tokens a minute (5758 left, full again in 16.815s)

#### The story: बंद दरवाज़ा

- Automatic checks: passed
- 11 scenes, 128 spoken words, 587 letters
- Opening card: गुमनाम मेहमान ने पिछली बार यही चेतावनी दी थी
- Cast: rakesh = रंजीत (man), villager = पुराना गाँव वाला (man_old)
- Caption: पुराना आदमी उन्हे चेतावनी देता था, इसलिए आखिरकार खुद उस सीढ़ी पर चढ़ गया।
- Caption (Roman): Purana aadmi unhe chetawani deta tha, isliye aakhirakhs khud usi seedhi par chadh gaya.
- Twist, in the writer's words: The old man who warned Rakesh is actually his predecessor trapped in the loop, forcing Rakesh to continue the cycle by locking the door before disappearing.

1. **narrator**: पहाड़ों के इस होटल में एक दरवाज़ा है जो किसी नक्शे पर नहीं दिखता।  _[on screen: अदृश्य कमरा]_
2. **narrator**: हर शुरुआती रात, वही एक गाँव वाला आया और ख़ामोशी से उसी दरवाज़े की तरफ़ देखता।
3. **rakesh**: सालों से आप वहाँ देखते हैं, पर कभी भीतर नहीं गए।
4. **villager**: जो भी वहाँ गया, वह कभी वापस नहीं आया।
5. **rakesh**: तो इस दरवाज़े के पीछे क्या छिपा है, बोलिए?
6. **villager**: यहाँ आपका काम ख़त्म हो गया है। अब चलिए, वहाँ जाएँ।
7. **narrator**: रंजीत ने डरते हुए कदम बढ़ाया, और अंधेरी सीढ़ियों से नीचे उतर गया।
8. **villager**: बाहर से ताला लगाओ, ताकि कोई और न आ जाए।
9. **narrator**: जैसे ही रंजीत ने ताला लगाया, अंधेरे में एक आहट हुई।
10. **rakesh**: कौन है? कृपया, बस एक बार चुपचाप ख़त्म कर दो।
11. **narrator**: उस रात रंजीत वापस नहीं आया, और अगली हफ़्ता नया नौकर वही चेतावनी देगा।  _[on screen: नया चेहरा]_

### Story 4: `qwen/qwen3.8-27b` (thinking: low) with the main Groq key

- HTTP 429 in 0.1 s, finished: -, tokens: {}
- Instructions: 6190 characters. Limits after it: 100 requests a day (93 left), 8000 tokens a minute (8000 left, full again in 1ms)
- Error: {"error":{"message":"Request too large for model `qwen/qwen3.8-27b` in organization `org_01makk9pyheb6v513rxxcg98dr` service tier `on_demand` on output tokens per minute (OTPM): Limit 1000, Requested 1152. The request's expected output tokens exceed the enforced limit; reduce max_tokens (or the request's expected output) and try again. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing","type":"tokens","code":"rate_limit_exceeded"}}


## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: accepted, on the Free plan
- Stories: 1 of 4 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.

Requests sent by this test: 8. Counted today, both keys together: 23 requests and 25599 tokens (the writer allows itself 40 requests and 180000 tokens a day).
