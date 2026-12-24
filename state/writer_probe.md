# Writer test (Groq)

Run at 2026-12-24T09:01:39+00:00 UTC. Nothing was posted or queued by this test.

## 0. The keys

- `FACTORY_GROQ_KEY` (the main Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `openai/gpt-oss-120b` yes, `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo
- `FACTORY_GROQ_KEY_2` (the spare Groq key): accepted by Groq (the list of models came back, 11 models). Configured models on it: `openai/gpt-oss-120b` yes, `qwen/qwen3.8-27b` yes. All of them: allam-2-7b, canopylabs/orpheus-arabic-saudi, canopylabs/orpheus-v1-english, meta-llama/llama-prompt-guard-2-22m, meta-llama/llama-prompt-guard-2-86m, openai/gpt-oss-120b, openai/gpt-oss-20b, openai/gpt-oss-safeguard-20b, qwen/qwen3.8-27b, whisper-large-v3, whisper-large-v3-turbo

## 1. Each key and model: a small request, and the plan read from its limits

The Free plan allows these models 100 requests a day and 8000 tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).

- the main Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.031497231, "prompt_tokens": 78, "prompt_time": 0.001476031, "completion_tokens": 28, "completion_time": 0.034896497, "total_tokens": 106, "tota; limits: 100 requests a day (94 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the main Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.017986521, "prompt_tokens": 47, "prompt_time": 0.000139478, "completion_tokens": 18, "completion_time": 0.049784992, "total_tokens": 65, "total; limits: 100 requests a day (96 left), 8000 tokens a minute (7700 left, full again in 2.25s); **Free plan**
- the spare Groq key, `openai/gpt-oss-120b`: HTTP 200 in 0.3 s, answer: OK; tokens: {"queue_time": 0.138136267, "prompt_tokens": 78, "prompt_time": 0.001451006, "completion_tokens": 23, "completion_time": 0.025588064, "total_tokens": 101, "tota; limits: 100 requests a day (99 left), 8000 tokens a minute (7622 left, full again in 2.835s); **Free plan**
- the spare Groq key, `qwen/qwen3.8-27b`: HTTP 200 in 0.2 s, answer: OK; tokens: {"queue_time": 0.010393662, "prompt_tokens": 47, "prompt_time": 0.001542743, "completion_tokens": 25, "completion_time": 0.081603551, "total_tokens": 72, "total; limits: 100 requests a day (98 left), 8000 tokens a minute (7053 left, full again in 32.94s); **Free plan**

## 2. Stories written with the real instructions (one a request, the shorter instructions)

### Story 1: `openai/gpt-oss-120b` with the main Groq key

- HTTP 400 in 7.8 s, finished: -, tokens: {}
- Instructions: 6216 characters. Limits after it: 100 requests a day (93 left), 8000 tokens a minute (3549 left, full again in 33.382s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


### Story 2: `qwen/qwen3.8-27b` with the main Groq key

- HTTP 400 in 11.6 s, finished: -, tokens: {}
- Instructions: 6202 characters. Limits after it: 100 requests a day (95 left), 8000 tokens a minute (5771 left, full again in 16.717s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


### Story 3: `openai/gpt-oss-120b` with the spare Groq key

- HTTP 200 in 6.5 s, finished: stop, tokens: {"queue_time": 0.169952431, "prompt_tokens": 2121, "prompt_time": 0.071709153, "completion_tokens": 4254, "completion_time": 6.092783095, "total_tokens": 6375, "total_time": 6.164492248, "completion_tokens_details": {"reasoning_tokens": 3548}}
- Instructions: 6221 characters. Limits after it: 100 requests a day (98 left), 8000 tokens a minute (5543 left, full again in 18.427s)

#### The story: बाग़ की थाली

- Automatic checks: passed
- 11 scenes, 145 spoken words, 648 letters
- Opening card: खाली थाली पर अनजाना पैकेट हर शाम प्रकट होता है
- Cast: raju = राजू (man), suraj = सुरेश (man)
- Caption: राजू को नहीं पता था कि थाली का रहस्य क्या है। अजनबी की मदद से वह सुरक्षित रहता है।
- Caption (Roman): Raju ko nahi pata tha ki thali ka rahasya kya hai. Ajanabi ki madad se vah surakshit rahta hai.
- Twist, in the writer's words: The stranger was actually a hidden guard who placed the key to keep the courier safe from the stray dogs. This makes the earlier mysterious plate and key a protective measure.

1. **narrator**: बॉंगलो के चाय बागान में, हर शाम एक खाली थाली पर अनजाना पैकेट रख जाता है।  _[on screen: अनजानी थाली]_
2. **narrator**: राजू, स्थानीय कूरियर, रोज़ शाम को बागान के मुख्य द्वार से अंदर जाता है।
3. **narrator**: उसने वह थाली उठाई, पर पैकेट खाली और चुपचाप बंद था।
4. **suraj**: मैं यहाँ हूँ, तुम्हें कुछ नहीं चाहिए, बस देखो।
5. **narrator**: वह एक चाबी छोड़ गया, जो बागान के गेट की ताले में फिट होती थी।
6. **raju**: क्या यह मेरे लिए रखा था या किसी के लिए?
7. **narrator**: राजू ने चाबी को जेब में रख लिया, और थाली को वापस रख दिया।
8. **narrator**: रात के सात बजे, बागान के पास जंगली कुत्ते के कराह की आवाज़ आई।
9. **suraj**: मैं तुम्हारी मदद कर रहा हूँ, वह कुत्ते का झुंड तुम्हें नहीं देख पाएगा।
10. **narrator**: राजू ने चुपचाप घर में प्रवेश किया, और थाली को फिर रख दिया।
11. **narrator**: सच तो यह था कि वह अजनबी, बागान के रक्षक कुत्तों को रोक रहा था।  _[on screen: रक्षक अजनबी]_

### Story 4: `openai/gpt-oss-120b` with the main Groq key

- HTTP 200 in 5.0 s, finished: stop, tokens: {"queue_time": 0.063146747, "prompt_tokens": 2116, "prompt_time": 0.034748393, "completion_tokens": 3333, "completion_time": 4.734625795, "total_tokens": 5449, "total_time": 4.7693741880000005, "prompt_tokens_details": {"cached_tokens": 768}, "completion_tokens_details": {"reasoning_tokens": 2641}}
- Instructions: 6201 characters. Limits after it: 100 requests a day (91 left), 8000 tokens a minute (3551 left, full again in 33.367s)

#### The story: हॉस्टल का हस्ताक्षर

- Automatic checks: REJECTED: a spoken line has digits; numbers must be written as words
- 11 scenes, 132 spoken words, 619 letters
- Opening card: एक अजीब हस्ताक्षर और भविष्य की तारीख़
- Cast: sujata = सुजाता (woman), rahul = राहुल (man)
- Caption: हॉस्टल के कमरे में एक अनजानी सिग्नेचर मिली। क्या यह भविष्य की बुकिंग है?
- Caption (Roman): Hostel ke kamre mein ek anjani signature mili. Kya yeh bhavishya ki booking hai?
- Twist, in the writer's words: The signature was written by Sujata herself, and the date on it is tomorrow, meaning the entry hasn't occurred yet.

1. **narrator**: हॉस्टल के बस डिपो के पास कमरे की दीवार पर अजीब हस्ताक्षर था।  _[on screen: दीवार पर]_
2. **narrator**: रात दो बजते ही बसें खामोश थीं, लेकिन फ़ोन की रिंग बजी।
3. **sujata**: सुजाता ने उस हस्ताक्षर को गौर से पढ़ा, नाम के नीचे खाली तारीख़ थी।
4. **narrator**: हस्ताक्षर के बगल में पड़ी चाबी पर 'ब्याचार' टैग था।
5. **rahul**: राहुल ने कहा, 'ये तो बस डिपो का नया रजिस्टर लग रहा है।'
6. **narrator**: राहुल ने रजिस्टर खोला, वही हस्ताक्षर और खाली जगह दिखी।
7. **sujata**: उस पर लिखा था, 'सुजाता – आगमन २१ जुलाई', पर साल नहीं था।
8. **narrator**: आज की तारीख़ १९ जुलाई है, इसलिए वह तारीख़ अभी नहीं आई।
9. **rahul**: रहस्य यही था—हस्ताक्षर खुद की लिखी थी, बस भविष्य की बुकिंग।
10. **narrator**: सुजाता ने चाबी उठाई, दरवाज़ा खोलते ही फ़ोन बजा।
11. **narrator**: अंत में पता चला कि वह हस्ताक्षर उनकी ही थी, और तारीख़ कल की थी।  _[on screen: कल का दिन]_

### Story 5: `qwen/qwen3.8-27b` with the main Groq key

- HTTP 400 in 14.0 s, finished: -, tokens: {}
- Instructions: 6235 characters. Limits after it: 100 requests a day (94 left), 8000 tokens a minute (5640 left, full again in 17.7s)
- Error: {"error":{"message":"Failed to validate JSON. Please adjust your prompt. See 'failed_generation' for more details.","type":"invalid_request_error","code":"json_validate_failed","failed_generation":""}}


## In short

- The main groq key: accepted, on the Free plan
- The spare groq key: accepted, on the Free plan
- Stories: 1 of 5 passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.

Requests sent by this test: 9. Counted today, both keys together: 15 requests and 17947 tokens (the writer allows itself 40 requests and 180000 tokens a day).
