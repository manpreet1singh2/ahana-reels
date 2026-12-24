# Writer test (Groq)

Run at 2026-12-24T09:56:45+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.064810879, "prompt_tokens": 47, "prompt_time": 7.5579e-05, "completion_tokens": 19, "completion_time": 0.046710565, "total_tokens": 66, "total_; limits: 100 requests a day (87 left), 8000 tokens a minute (7653 left, full again in 2.602s); **Free plan**
- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.077980922, "prompt_tokens": 78, "prompt_time": 0.001476704, "completion_tokens": 26, "completion_time": 0.033486266, "total_tokens": 104, "tota; limits: 100 requests a day (77 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the spare Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.3 s, answer: OK; tokens: {"queue_time": 0.089178835, "prompt_tokens": 47, "prompt_time": 5.576e-05, "completion_tokens": 18, "completion_time": 0.196432628, "total_tokens": 65, "total_t; limits: 100 requests a day (96 left), 8000 tokens a minute (7653 left, full again in 2.602s); **Free plan**
- the spare Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.3 s, answer: OK; tokens: {"queue_time": 0.146886232, "prompt_tokens": 78, "prompt_time": 0.001702851, "completion_tokens": 26, "completion_time": 0.03181879, "total_tokens": 104, "total; limits: 100 requests a day (94 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions, each from a ready-made plot)

### Story 1: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 429 in 0.1 s, finished: -, tokens: {}
- Instructions: 7302 characters. Limits after it: 100 requests a day (87 left), 8000 tokens a minute (7997 left, full again in 180ms)
- Plot given: HOOK: in a closed single-screen cinema the interval bell rings by itself every night at eleven. CHARACTERS: the new night watchman (man) and an old projectionist (old man) who brings him tea and stories. CLUE: the projectionist never goes out through the gate. ENDING: on the last night before the hall is pulled down the watchman sees the opening-day photograph in the lobby, sixty years old: the projectionist stands in it, the same age as now. He only wanted somebody to sit through the last reel with him.
- Error: {"error":{"message":"Request too large for model `qwen/qwen3.8-27b` in organization `[organization]` service tier `on_demand` on output tokens per minute (OTPM): Limit 1000, Requested 1200. The request's expected output tokens exceed the enforced limit; reduce max_tokens (or the request's expected output) and try again. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing","type":"tokens","code":"rate_limit_exceeded"}}


### Story 2: `openai/gpt-oss-120b` (thinking: medium) with the main Groq key

- HTTP 200 in 6.0 s, finished: stop, tokens: {"queue_time": 0.147112822, "prompt_tokens": 2376, "prompt_time": 0.05564026, "completion_tokens": 3537, "completion_time": 5.426084218, "total_tokens": 5913, "total_time": 5.481724478, "completion_tokens_details": {"reasoning_tokens": 2947}}
- Instructions: 7276 characters. Limits after it: 100 requests a day (76 left), 8000 tokens a minute (5037 left, full again in 22.222s)
- Plot given: HOOK: a taxi driver picks up the same silent old woman outside a hospital every Thursday at midnight; she always pays with a very old note. CHARACTERS: the taxi driver (man) and the woman's son (man), whom he meets at her address. CLUE: she always says only 'drive carefully, son'. ENDING: the son says she died years ago, then stares at the driver: on her wall hangs the driver's own baby photograph. She was the nurse at his birth, and she had paid his poor mother's hospital bill.

#### The story: रात की सवारी

- Automatic checks: passed
- 9 scenes, 111 spoken words, 508 letters
- Opening card: टैक्सी में हर गुरुवार वही बुजुर्ग महिला सवार
- Cast: rahul = राहुल (man), aman = अमन (man)
- Caption: ड्राइवर को नहीं पता था कि वह महिला उसकी जिंदगी से जुड़ी है। एक पुराना नोट और एक रहस्यमयी वाक्य।
- Caption (Roman): Driver ko nahi pata tha ki wah mahila uski zindagi se judi hai. Ek purana note aur ek rahasyamayi vakya.
- Twist, in the writer's words: The son reveals the silent woman was his birth nurse who paid his mother's hospital bill, and the photo on her wall is the driver’s own baby picture.

1. **narrator**: टैक्सी चालक हर गुरुवार आधी रात अस्पताल के बाहर वही बूढ़ी औरत लेता है।  _[on screen: गुप्त सवारी]_
2. **narrator**: उसके पास एक बहुत पुराना नोट होता, जो हर बार वही देता है।
3. **narrator**: वह हमेशा 'ध्यान से चलाना, बेटा' कहती, फिर चुप हो जाती।
4. **rahul**: मैं इस रूट को याद रखूँगा, दादाजी।
5. **narrator**: ड्राइवर उसे घर ले जाता, जहाँ उसका बेटा, अमन, इंतजार कर रहा था।
6. **aman**: मेरी माँ यहाँ नहीं रही, पर मैं हर गुरुवार यहाँ आता हूँ।
7. **narrator**: अमन की नजर दीवार पर टंगी तस्वीर पर पड़ी, जो ड्राइवर के बचपन की थी।
8. **aman**: वो हमारी नर्स थी, सालों पहले मर गई, और यहाँ मेरे माँ का बिल चुकाया।
9. **narrator**: ड्राइवर अब उसी रूट को एक नई आँखों से देखता है।  _[on screen: सच्चाई की सवारी]_

- The editor: **held it back**: rahul line inappropriate; uses wrong address; dialogue unclear

### Story 3: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 3.0 s, finished: stop, tokens: {"queue_time": 0.01205701, "prompt_tokens": 2503, "prompt_time": 0.282911861, "completion_tokens": 1041, "completion_time": 2.614720257, "total_tokens": 3544, "total_time": 2.8976321179999998}
- Instructions: 7332 characters. Limits after it: 100 requests a day (88 left), 8000 tokens a minute (5347 left, full again in 19.897s)
- Plot given: HOOK: in an inherited watch-repair shop every clock stops at ten past four each evening. CHARACTERS: the young woman who now runs it (woman) and an old customer (old man) who comes in at that very time every day. CLUE: he never brings a watch to repair. ENDING: she catches him gently stopping the pendulums. He admits it: her grandfather used to shut the shop at ten past four to sit and talk with him, and stopping the clocks was the only way he knew to make someone sit with him again. From that day she shuts the shop at ten past four.

#### The story: चार बजकर दस

- Automatic checks: passed
- 10 scenes, 147 spoken words, 641 letters
- Opening card: घड़ी हर रात चार बजकर दस पर रुक जाती है।
- Cast: anaya = आनया (woman), raman = रमन दा (man_old)
- Caption: आनया हमेशा ये सोचती थी कि घड़ियाँ ख़राब हो जाती हैं। असल में कोई उन्हें जादू करके रोक रहा था।
- Caption (Roman): Anaya hamesha sochti thi ki ghadiyan kharab ho jaati hain. Asal mein koi unhe jaadu karke rok raha tha.
- Twist, in the writer's words: The old man stops the clocks to honor a past friendship, resolving why the timepieces always halted at that specific hour.

1. **narrator**: आनया की घड़ी की दुकान में हर शाम चार बजकर दस पर सारी घड़ियाँ एक साथ रुक जाती हैं।  _[on screen: रुकी घड़ियाँ]_
2. **narrator**: वो घबरा कर देखती है। दरवाज़े पर रमन दा खड़े थे। उनके हाथ में कुछ नहीं था।
3. **anaya**: दादाजी, आपने आज भी घड़ी नहीं लाई। तो फिर कहानी क्या है?
4. **raman**: अब समझ आने वाली है। मुझे बस यहाँ बैठने का दोष है।
5. **narrator**: आनया ने देखा कि रमन दा उतर कर हर दीवार वाली घड़ी का पेनडुलम धीरे से रोक रहे हैं।
6. **raman**: तुम्हारे बड़ों ने यहाँ बैठकर ही मुसे बातें करते थे। तो मैं घड़ी रोकता था।
7. **anaya**: तो आपने इतने सालों से मुझे बाधा दे रखी है?
8. **raman**: अब तुम ही ये काम करो। बिना रुके दादाजी नहीं बैठ पाते।
9. **narrator**: अगली शाम चार बजकर दस पर आनया ने खुद सारी घड़ियाँ रोक दीं। और दुकान बंद कर दी।
10. **narrator**: वो कुर्सी पर बैठ गई। रमन दा मुस्कुराए। घड़ी अब भी रुकी थी।  _[on screen: पेनडुलम रूका]_

- The editor: **held it back**: misspelled Hindi words; character calls old man grandfather; dialogue unnatural for speaker; story deviates from plot

### Story 4: `openai/gpt-oss-120b` (thinking: medium) with the main Groq key

- HTTP 200 in 5.3 s, finished: stop, tokens: {"queue_time": 0.067979658, "prompt_tokens": 2379, "prompt_time": 0.056355949, "completion_tokens": 3424, "completion_time": 5.060889513, "total_tokens": 5803, "total_time": 5.117245462, "completion_tokens_details": {"reasoning_tokens": 2859}}
- Instructions: 7282 characters. Limits after it: 100 requests a day (74 left), 8000 tokens a minute (5260 left, full again in 20.55s)
- Plot given: HOOK: a bank clerk finds one extra deposit slip on her desk every evening, one rupee into her own account, in her dead father's handwriting. CHARACTERS: the clerk (woman) and the bank's old peon (old man). CLUE: the slips are on the old paper the bank stopped using years ago. ENDING: the peon confesses. Her father filled in thousands of slips before he died and made him promise to put one in every day, so that his daughter would never feel that the account, or her father, had stopped.

#### The story: भुगतान का वादा

- Automatic checks: passed
- 10 scenes, 122 spoken words, 553 letters
- Opening card: हर शाम एक रहस्यमय एक रुपये की स्लिप
- Cast: reeta = रीता (woman), guru = गुरु (man_old)
- Caption: रीता को हर शाम एक अनजानी स्लिप मिलती है। क्या यह पिता का संदेश है?
- Caption (Roman): Reeta ko har shaam ek anjaani slip milti hai. Kya yeh pita ka sandesh hai?
- Twist, in the writer's words: The old peon reveals that the clerk’s late father wrote thousands of slips and asked him to keep placing one each night so she never feels his absence.

1. **narrator**: बैंक क्लर्क को हर शाम एक रुपये की स्लिप मिलती है, पिता की लिखावट में।  _[on screen: अजीब स्लिप]_
2. **narrator**: स्लिप पुराने काग़ज़ पर थीं, जो बैंक कई साल पहले बंद कर चुका था।
3. **narrator**: रीता ने खाते में एक रुपये देखे, लेकिन जमा नहीं हुआ।
4. **reeta**: यह रोज़ आता है, कौन भेज रहा है?
5. **narrator**: बैंक के पुराने पेपर का कामगार गुरु, चुपचाप डेस्क के पास खड़ा था।
6. **guru**: साब, ये काग़ज़ बहुत पुराना है, मैं देख लूँगा।
7. **narrator**: अगली शाम उसी समय एक और स्लिप डेस्क पर रखी मिली।
8. **reeta**: हर दिन एक ही रकम, क्या यह कोई खेल है?
9. **guru**: साब, मेरे पिता ने हजारों ऐसी स्लिपें लिखी, वादा किया था रोज़ डालूँ।
10. **narrator**: इसलिए पिता की याद में शाम एक रुपये की स्लिप आती रही, ताकि रीता को खालीपन न लगे।  _[on screen: अंत में सच्चाई]_

- The editor: **held it back**: garbled Hindi in line 9; wrong speaker content; English word used; confession not clear

## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: accepted, on the Free plan
- Stories: 3 of 4 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.
- The editor (`openai/gpt-oss-120b`) let through 0 of 3 it read; 0 passed both and would have been queued.

Requests sent by this test: 8. Counted today, both keys together: 49 requests and 64638 tokens (the writer allows itself 90 requests and 180000 tokens a day).
