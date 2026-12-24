# Writer test (Groq)

Run at 2026-12-24T09:41:35+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes, `openai/gpt-oss-120b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `qwen/qwen3.8-27b` yes, `openai/gpt-oss-120b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.1 s, answer: OK; tokens: {"queue_time": 0.053848925, "prompt_tokens": 47, "prompt_time": 0.003491501, "completion_tokens": 19, "completion_time": 0.036234316, "total_tokens": 66, "total; limits: 100 requests a day (92 left), 8000 tokens a minute (7653 left, full again in 2.602s); **Free plan**
- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.3 s, answer: OK; tokens: {"queue_time": 0.168545507, "prompt_tokens": 78, "prompt_time": 0.001486312, "completion_tokens": 28, "completion_time": 0.034497742, "total_tokens": 106, "tota; limits: 100 requests a day (81 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the spare Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.1 s, answer: OK; tokens: {"queue_time": 0.018912249, "prompt_tokens": 47, "prompt_time": 0.003501731, "completion_tokens": 18, "completion_time": 0.037193991, "total_tokens": 65, "total; limits: 100 requests a day (98 left), 8000 tokens a minute (7653 left, full again in 2.602s); **Free plan**
- the spare Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.1 s, answer: OK; tokens: {"queue_time": 0.019528806, "prompt_tokens": 78, "prompt_time": 0.001481292, "completion_tokens": 27, "completion_time": 0.037450972, "total_tokens": 105, "tota; limits: 100 requests a day (96 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions, each from a ready-made plot)

### Story 1: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 2.9 s, finished: stop, tokens: {"queue_time": 0.020081193, "prompt_tokens": 2395, "prompt_time": 0.188079992, "completion_tokens": 1257, "completion_time": 2.63475268, "total_tokens": 3652, "total_time": 2.822832672}
- Instructions: 6972 characters. Limits after it: 100 requests a day (91 left), 8000 tokens a minute (4841 left, full again in 45.84s)
- Plot given: HOOK: in a closed single-screen cinema the interval bell rings by itself every night at eleven. CHARACTERS: the new night watchman (man) and an old projectionist (old man) who brings him tea and stories. CLUE: the projectionist never goes out through the gate. ENDING: on the last night before the hall is pulled down the watchman sees the opening-day photograph in the lobby, sixty years old: the projectionist stands in it, the same age as now. He only wanted somebody to sit through the last reel with him.

#### The story: अंतिम रिंक

- Automatic checks: REJECTED: 161 spoken words (753 letters); needs 125 to 145 words to fit sixty seconds
- 11 scenes, 161 spoken words, 753 letters
- Opening card: बंद सিনीमा पर हर रात सुबह अठारे बजे मेंवेल की घंटी बजती है
- Cast: raju = राजू (man), guru = गुरु दा (man_old)
- Caption: हर रात घंटी बजती थी, पर गुरु दा कभी बाहर नहीं जाते थे। आख़िरी तस्वीर ने सच बता दिया।
- Caption (Roman): Har raat ghanti bajti thi, par Guru Da kabhi bahar nahi jaate the. Aakhri tasveer ne sach bata diya.
- Twist, in the writer's words: The projectionist is a ghost trapped in his 60-year-old photo, and the bell rings to signal the interval. The clue that he never leaves the hall implies he is physically bound to the location shown in the photograph.

1. **narrator**: बंद सिनेमा हॉल में हर रात सुबह ग्यारह बजे मेंवेल की घंटी अपने आप बजती है।  _[on screen: सुनसान हॉल]_
2. **narrator**: राजू की पहली रात। गुरु दा चाय लेकर आए, और बोले, 'रात में दरवाज़ा मत खोलना।'
3. **guru**: मैं यहीं से बाहर कभी नहीं जाता हूँ। ये जगह मेरी है।
4. **raju**: दादा, तशी तो पाँच साल से नीचे बैठे होते हैं।
5. **narrator**: गुरु दा ने मुस्कुराकर इशारे से राहुल को बैठने को कहा। सिल्वर स्क्रीन पर धूल बसी थी।
6. **raju**: वो घंटी... कौन बजाता है? किसी ठेकेदार की बाकी बची है क्या?
7. **guru**: बस एक साथी चाहिए। किसी को वो आखिरी फ्रेम तक देखना पड़े।
8. **narrator**: रात के ग्यारह बजे। घंटी बजी। उसी वक़्त गुरु दा गायब थे। बस उनकी कुर्सी खाली थी।  _[on screen: खाली कुर्सी]_
9. **narrator**: सिनेमा की आखिरी रात। राजू लॉबी में एक पुरानी तस्वीर दिखा। छीठ साल पुरानी।  _[on screen: पुरानी तस्वीर]_
10. **narrator**: तस्वीर में गुरु दा खड़े थे। उन्हीं की उम्र, वही चेहरा। रूमेंट में वो वही खाली कुर्सी थी।  _[on screen: तासविर में]_
11. **narrator**: वो बस चाहते थे कि आखिरी रील में कोई साथ बैठे। तस्वीर के नीचे लिखा था: अंत।  _[on screen: इंटरवल]_

### Story 2: `openai/gpt-oss-120b` (thinking: low) with the main Groq key

- HTTP 200 in 1.4 s, finished: stop, tokens: {"queue_time": 0.019978908, "prompt_tokens": 2286, "prompt_time": 0.052108792, "completion_tokens": 731, "completion_time": 1.233843458, "total_tokens": 3017, "total_time": 1.28595225, "completion_tokens_details": {"reasoning_tokens": 80}}
- Instructions: 6946 characters. Limits after it: 100 requests a day (80 left), 8000 tokens a minute (5325 left, full again in 20.062s)
- Plot given: HOOK: a taxi driver picks up the same silent old woman outside a hospital every Thursday at midnight; she always pays with a very old note. CHARACTERS: the taxi driver (man) and the woman's son (man), whom he meets at her address. CLUE: she always says only 'drive carefully, son'. ENDING: the son says she died years ago, then stares at the driver: on her wall hangs the driver's own baby photograph. She was the nurse at his birth, and she had paid his poor mother's hospital bill.

#### The story: हॉस्पिटल की सवारी

- Automatic checks: passed
- 10 scenes, 118 spoken words, 538 letters
- Opening card: टैक्सी चालक हर गुरुवार मध्यरात को वही चुप बुजुर्गा महिला लेता है
- Cast: ravi = रवि (man), ajay = अजय (man)
- Caption: रवि हर गुरुवार रात में वही बुजुर्गा महिला को ले जाता है। उसकी अंतिम सवारी उसके खुद के अतीत को उजागर करती है।
- Caption (Roman): Ravi har guruvaar raat mein wahi bujurga mahila ko le jata hai. Uski antim sawari uske khud ke ateet ko ujagar karti hai.
- Twist, in the writer's words: The driver discovers that the silent old woman was the nurse who paid his mother’s hospital bill and kept his baby’s photo on her wall, giving new meaning to her repeated line “drive carefully, son.”

1. **narrator**: रवि टैक्सी चलाता, अस्पताल के बाहर चुप बुजुर्गा महिला को देखता।  _[on screen: अस्पताल बाहर]_
2. **narrator**: वह हर गुरुवार आधी रात को वही रास्ता लेती, बिना बात के।
3. **ravi**: ड्राइव सावधान, बेटा।
4. **narrator**: उसकी आँखों में पुरानी नोट की झलक दिखती, वह वही नोट देता।
5. **ravi**: धन्यवाद, फिर मिलते हैं।
6. **narrator**: घर पहुंचते ही रवि को दरवाज़े पर अजय मिला, वह अपने पिता के दोस्त की बात कर रहा था।
7. **ajay**: मेरे माँ को वह नर्स बचा रही थी, और अस्पताल का बिल वह भरती थी।
8. **ajay**: वो अब नहीं रही, सालों पहले ही गुजर गई।
9. **ajay**: पर दीवार पर मेरे बचपन की तस्वीर लटकती है, जहाँ मेरे पिता का बच्चा है।
10. **narrator**: रवि समझता है, वह नर्स वही थी, जो अपने बच्चे की फोटो को उसकी मदद से बचा था।  _[on screen: अंत में]_

### Story 3: `qwen/qwen3.8-27b` (thinking: none) with the main Groq key

- HTTP 200 in 6.2 s, finished: stop, tokens: {"queue_time": 0.025527409, "prompt_tokens": 2407, "prompt_time": 0.258170369, "completion_tokens": 1212, "completion_time": 5.871973088, "total_tokens": 3619, "total_time": 6.130143457}
- Instructions: 7002 characters. Limits after it: 100 requests a day (90 left), 8000 tokens a minute (4868 left, full again in 23.49s)
- Plot given: HOOK: in an inherited watch-repair shop every clock stops at ten past four each evening. CHARACTERS: the young woman who now runs it (woman) and an old customer (old man) who comes in at that very time every day. CLUE: he never brings a watch to repair. ENDING: she catches him gently stopping the pendulums. He admits it: her grandfather used to shut the shop at ten past four to sit and talk with him, and stopping the clocks was the only way he knew to make someone sit with him again. From that day she shuts the shop at ten past four.

#### The story: घड़ी की आख़िरी टिक

- Automatic checks: REJECTED: 169 spoken words (757 letters); needs 125 to 145 words to fit sixty seconds
- 10 scenes, 169 spoken words, 757 letters
- Opening card: शोर रिपेयर की दुकान पर हर शाम चार बजकर दस मिनट पर सारी घड़ियाँ रुक जाती हैं
- Cast: anya = अन्या (woman), raman = रमन जी (man_old)
- Caption: हर शाम चार बजकर दस पर दुकान की घड़ियाँ रुक जाती थीं, और एक बूढ़ा बिना किसी काम के आता था। अब अन्या जानती है कि क्यों।
- Caption (Roman): Har shaam chaar baj kar das par dukaan ki gharriyan ruk jaate thin, aur ek boodha bina kisi kaam ke aata tha. Ab Anya jaanti hai ki kyon.
- Twist, in the writer's words: The old man was artificially stopping the clock to force the owner to stay and talk, replicating his past routine with the deceased grandfather. The early clue of him never bringing a watch confirms his true motivation was companionship, not repair.

1. **narrator**: अन्या के दादा साहब की घड़ी की दुकान पर हर शाम चार बजकर दस मिनट पर सारी घड़ियाँ रुक जाती हैं।  _[on screen: घड़ी कि दुकान]_
2. **narrator**: हर दिन वही समय पर एक बूढ़ा आदमी आता है, लेकिन उसके हाथ में कभी कोई घड़ी नहीं होती।  _[on screen: बूढ़ा ग्राहक]_
3. **anya**: रमन जी, आज भी कोई घड़ी नहीं रखेंगे? तो बस बैठो, चाय पिलाती हूँ।
4. **raman**: नहीं बेटा, मुझे घड़ी नहीं चाहिए। मुझे बस समय चाहिए। दादा साहब से गप्पे मारने के लिए।
5. **narrator**: अन्या ने आज पहली बार गहरी नज़र से घड़ी देखा, और पेंडुलम को अपना हाथ छूता हुआ देखा।  _[on screen: पेंडुलम]_
6. **anya**: रमन जी, ये तो आपकी ही उंगली है। आप घड़ी को जानबूझकर रोका रहे हैं।
7. **raman**: दादा साहब चार बजकर दस पर दुकान बंद करके मेरे साथ बैठते थे। ये मेरी ज़बान है।
8. **raman**: मुझे पता था, घड़ी रुक जाएगी तो तुम भी फिर बैठ जाओगी। कोई और तरकीब नहीं थी।
9. **narrator**: उस दिन के बाद, अन्या ने दुकान का ताला चार बजकर दस मिनट पर ही लगाया।  _[on screen: दुकान बंद]_
10. **narrator**: चाय की चुस्की, गप्पों की भीड़, और सन्नाटे में भी दोस्ती की गूँज बनी रही।  _[on screen: चाय और दोस्ती]_

### Story 4: `openai/gpt-oss-120b` (thinking: low) with the main Groq key

- HTTP 200 in 2.5 s, finished: stop, tokens: {"queue_time": 0.019486073, "prompt_tokens": 2289, "prompt_time": 0.036198913, "completion_tokens": 1707, "completion_time": 2.370747479, "total_tokens": 3996, "total_time": 2.406946392, "prompt_tokens_details": {"cached_tokens": 768}, "completion_tokens_details": {"reasoning_tokens": 1026}}
- Instructions: 6952 characters. Limits after it: 100 requests a day (79 left), 8000 tokens a minute (5386 left, full again in 19.605s)
- Plot given: HOOK: a bank clerk finds one extra deposit slip on her desk every evening, one rupee into her own account, in her dead father's handwriting. CHARACTERS: the clerk (woman) and the bank's old peon (old man). CLUE: the slips are on the old paper the bank stopped using years ago. ENDING: the peon confesses. Her father filled in thousands of slips before he died and made him promise to put one in every day, so that his daughter would never feel that the account, or her father, had stopped.

#### The story: एक रुपये की याद

- Automatic checks: passed
- 10 scenes, 144 spoken words, 657 letters
- Opening card: डेस्क पर हर शाम एक अजीब जमा स्लिप आती
- Cast: ritu = रितु (woman), santosh = संतोष (man_old)
- Caption: रितु को हर शाम एक रहस्यमयी स्लिप मिलती, लिखावट उसके पिता की है। पर यह जानने को बाकी है कि इसका सच क्या है।
- Caption (Roman): Ritu ko har shaam ek rahasyamayi slip milti, likhaavat uske pita ki hai. Par yeh jaanne ko baaki hai ki iska sach kya hai.
- Twist, in the writer's words: The old peon was not a ghost; he was honoring the dying father's promise to place a one‑rupee slip each day, so his daughter never feels the account or his presence has ended.

1. **narrator**: रितु को हर शाम अपने डेस्क पर एक अतिरिक्त जमा स्लिप मिलती है, एक रुपये वाला, पिता की लिखावट में।  _[on screen: अजीब स्लिप]_
2. **narrator**: स्लिप पुरानी कागज़ की थी, जिस पर बैंक ने कई साल पहले उपयोग बंद कर दिया था।
3. **narrator**: रितु ने सोचा यह कोई मज़ाक या त्रुटि होगी और फ़ाइल में रखी।
4. **ritu**: क्या आप इस पुराने कागज़ को फिर से इस्तेमाल कर सकते हैं?
5. **santosh**: सर, यह कागज़ अब हमारे पास नहीं बचा, बस धूल है।
6. **narrator**: रात के बाद, रितु ने फिर से स्लिप देखी, वही एक रुपये, वही हस्ताक्षर।
7. **narrator**: वह हर शाम एक नई स्लिप ढूँढती, पर हमेशा वही पुराना कागज़ मिलता।
8. **santosh**: मैं इसे रोज़ रखता हूँ, क्योंकि आपका पिता ने कहा था।
9. **narrator**: संतोष ने धीरे से कहा, पिता ने हजारों स्लिप भरे थे, ताकि रितु को कभी अकेला न लगे।
10. **narrator**: अब रितु समझी, हर रुपये का मतलब सिर्फ अंक नहीं, बल्कि पिता की वादा थी।  _[on screen: पिता का वादा]_

## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: accepted, on the Free plan
- Stories: 2 of 4 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.

Requests sent by this test: 8. Counted today, both keys together: 31 requests and 40225 tokens (the writer allows itself 40 requests and 180000 tokens a day).
