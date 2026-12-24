# Writer test (Groq)

Run at 2026-12-24T10:39:47+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.1 s, answer: OK; tokens: {"queue_time": 0.009957127, "prompt_tokens": 47, "prompt_time": 0.002086375, "completion_tokens": 18, "completion_time": 0.043215983, "total_tokens": 65, "total; limits: 100 requests a day (89 left), 8000 tokens a minute (7874 left, full again in 945ms); **Free plan**
- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.138194572, "prompt_tokens": 78, "prompt_time": 0.0017606, "completion_tokens": 19, "completion_time": 0.023879638, "total_tokens": 97, "total_t; limits: 100 requests a day (55 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the spare Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.079029288, "prompt_tokens": 47, "prompt_time": 0.004417811, "completion_tokens": 19, "completion_time": 0.042954093, "total_tokens": 66, "total; limits: 100 requests a day (98 left), 8000 tokens a minute (7874 left, full again in 945ms); **Free plan**
- the spare Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.3 s, answer: OK; tokens: {"queue_time": 0.192285216, "prompt_tokens": 78, "prompt_time": 0.001505334, "completion_tokens": 30, "completion_time": 0.040181236, "total_tokens": 108, "tota; limits: 100 requests a day (95 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions, each from a ready-made plot)

### Story 1: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 3.5 s, finished: stop, tokens: {"queue_time": 1.4003909829999999, "prompt_tokens": 2564, "prompt_time": 0.184457191, "completion_tokens": 918, "completion_time": 1.845937616, "total_tokens": 3482, "total_time": 2.030394807}
- Instructions: 7446 characters. Limits after it: 100 requests a day (88 left), 8000 tokens a minute (5329 left, full again in 21.977s)
- Plot given: HOOK: in a closed single-screen cinema the interval bell rings by itself every night at eleven. CHARACTERS: the new night watchman (man) and an old projectionist (old man) who brings him tea and stories. CLUE: the projectionist never goes out through the gate. ENDING: on the last night before the hall is pulled down the watchman sees the opening-day photograph in the lobby, sixty years old: the projectionist stands in it, the same age as now. He only wanted somebody to sit through the last reel with him.

#### The story: आख़िरी प्रोजेक्शन

- Automatic checks: REJECTED: 103 spoken words (486 letters); needs 125 to 145 words to fit sixty seconds
- 10 scenes, 103 spoken words, 486 letters
- Opening card: बंद सिनेमा में हर रात घंटी बजती थी
- Cast: raju = राजू (man), guruji = गुरुजी (man_old)
- Caption: गुरुजी की उम्र नहीं बदली। बस उनकी आधी कहानी अधूरी थी।
- Caption (Roman): Guruji ki umar nahi badli. Bas unki aadhi kahani adhoori the.
- Twist, in the writer's words: The projectionist has been dead for sixty years; he needed a companion to witness the final reel before demolition.

1. **narrator**: बंद सिनेमा में हर रात ग्यारह बजे ब्रेक की घंटी बजती थी।  _[on screen: पुराना सिनेमा]_
2. **narrator**: नाई राजू की पहली रात थी। गुरुजी चाय लेकर आए।
3. **guruji**: यह जगह मुझे बहुत जोर से पसंद है।
4. **raju**: सर, वह घंटी कौन बजाता है? बंद कमरा है।
5. **narrator**: गुरुजी मुस्कुराए। उन्होंने कहा, यह फिर कभी नहीं बजेगा।
6. **narrator**: लेकिन उन्होंने अंदर ही गोदली लिए बैठकर खाट पूरा बिछाया। बाहर नहीं गए।
7. **raju**: सर, कल तो इस हॉल को टूट दिया जाएगा।
8. **narrator**: गुरुजी ने लॉबी में पड़ी पुरानी फोटो उठाई। यह छब्ब साल पुरानी थी।
9. **narrator**: तस्वीर में गुरुजी थे। वही चेहरा, वही उम्र। आज वही है।
10. **guruji**: बस एक साथी चाहिए था, जो आख़िरी फिल्म देखे।  _[on screen: एक साथी]_

- The editor: **held it back**: misspelled Hindi word; garbled phrase; incorrect photo age; unnatural dialogue

### Story 2: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 2.8 s, finished: stop, tokens: {"queue_time": 0.011767715, "prompt_tokens": 2563, "prompt_time": 0.313461139, "completion_tokens": 886, "completion_time": 2.422217914, "total_tokens": 3449, "total_time": 2.735679053}
- Instructions: 7420 characters. Limits after it: 100 requests a day (87 left), 8000 tokens a minute (5419 left, full again in 19.357s)
- Plot given: HOOK: a taxi driver picks up the same silent old woman outside a hospital every Thursday at midnight; she always pays with a very old note. CHARACTERS: the taxi driver (man) and the woman's son (man), whom he meets at her address. CLUE: she always says only 'drive carefully, son'. ENDING: the son says she died years ago, then stares at the driver: on her wall hangs the driver's own baby photograph. She was the nurse at his birth, and she had paid his poor mother's hospital bill.

#### The story: पुरानी नोट

- Automatic checks: REJECTED: a spoken line is not in Devanagari; 92 spoken words (428 letters); needs 125 to 145 words to fit sixty seconds
- 10 scenes, 92 spoken words, 428 letters
- Opening card: हर गुरुवार, एक बुढ़िया वही पुरानी नोट देती थी
- Cast: ravi = राव (man), son = अंकित (man)
- Caption: बुढ़िया हर गुरुवार वही पुरानी नोट देती थी। अंकित को पता था कि वो कौन थी।
- Caption (Roman): Budhai har guruan wahi purani note deti thi. Ankit ko pata tha ki wo kaun thi.
- Twist, in the writer's words: The 'son' is the adult driver, and the old woman was the nurse who paid his mother's hospital bill, making the 'son' address a sign of unrecognized maternal care.

1. **narrator**: हर गुरुवार रात, अस्पताल के बाहर वही बुढ़िया मिलती।  _[on screen: पुरानी सवारी]_
2. **narrator**: वो चुप रहती, और सिर्फ पुरानी नोट देती।
3. **ravi**: अंकल, बहुत ध्यान से चलना।
4. **narrator**: उसे लगा थी कि ये उसका परिवार जानता है।
5. **narrator**: एक रात, उसकी पड़ी कार के पास अंकित खड़ा था।
6. **son**: मेरी माँ तीन साल से मरी हुई है।
7. **narrator**: राव का घुटने खिसक गए। घबराहट में उसने खिड़की देखी।
8. **narrator**: दीवार पर एक बच्चे की तस्वीर लगी थी। बिल्कुल उसी जैसी।
9. **son**: वो वो नर्स थीं, जिन्होंने मेरी माँ का बिल भरपURA किया।
10. **narrator**: वो नोट, राव की माँ के अंतिम संस्कार के लिए थी।  _[on screen: देन]_

- The editor: **held it back**: wrong speaker line; garbled Hindi word; plot contradiction; inconsistent dialogue

## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: accepted, on the Free plan
- Stories: 0 of 2 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.
- The editor (`openai/gpt-oss-120b`) let through 0 of 2 it read; 0 passed both and would have been queued.

Requests sent by this test: 6. Counted today, both keys together: 57 requests and 74832 tokens (the writer allows itself 90 requests and 180000 tokens a day).
