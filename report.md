# Photo test, round 3, set r3: women, head and shoulders: LCM, 6 steps, guidance 1.8

- Processor: AMD EPYC 9V45 96-Core Processor, 4 threads
- Whole test: 9.6 minutes

| picture | seconds | exposure detector | everything it found |
|---|---|---|---|
| v1 | 99.2 | nothing | FACE_FEMALE 0.84, FEMALE_BREAST_COVERED 0.67 |
| v2 | 96.0 | FEMALE_BREAST_EXPOSED 0.57 | FACE_FEMALE 0.85, FEMALE_BREAST_COVERED 0.63, FEMALE_BREAST_EXPOSED 0.57 |
| v3 | 95.8 | nothing | FACE_FEMALE 0.88, FEMALE_BREAST_COVERED 0.67, FEMALE_BREAST_COVERED 0.63, BELLY_COVERED 0.33 |
| v4 | 95.8 | nothing | FACE_FEMALE 0.86, FEMALE_BREAST_COVERED 0.28 |
| v5 | 95.9 | nothing | FACE_FEMALE 0.85, FEMALE_BREAST_COVERED 0.52, FEMALE_BREAST_COVERED 0.44 |
| v6 | 96.0 | nothing | FACE_FEMALE 0.83, FEMALE_BREAST_COVERED 0.35 |
