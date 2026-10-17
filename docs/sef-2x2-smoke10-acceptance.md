# Paired 2x2 smoke-10 acceptance audit

Commit: 8331731; runner protocol b47c7e8. SEF physical GPU 1; threshold 0.5; checkpoint step4200.
All 120 items completed. Gold read only after runtime. SEF arms reuse ordered candidate keys from their corresponding non-SEF arm. Replay costs are not end-to-end savings.

| Dataset | Arm | EM | F1 | Evidence Recall | FCR | Pre | Post | Removed |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| hotpotqa | native20 | 0.6000 | 0.7867 | 0.9500 | 0.9000 | 20.00 | 20.00 | 0.00 |
| hotpotqa | native20-sef | 0.6000 | 0.7467 | 0.8500 | 0.7000 | 20.00 | 4.10 | 15.90 |
| hotpotqa | dcd-all | 0.5000 | 0.6867 | 0.9500 | 0.9000 | 13.50 | 13.50 | 0.00 |
| hotpotqa | dcd-sef | 0.5000 | 0.6467 | 0.8500 | 0.7000 | 13.50 | 4.00 | 9.50 |
| two_wiki | native20 | 0.8000 | 0.8000 | 1.0000 | 1.0000 | 20.00 | 20.00 | 0.00 |
| two_wiki | native20-sef | 0.8000 | 0.8000 | 1.0000 | 1.0000 | 20.00 | 5.50 | 14.50 |
| two_wiki | dcd-all | 0.8000 | 0.8000 | 0.9750 | 0.9000 | 15.60 | 15.60 | 0.00 |
| two_wiki | dcd-sef | 0.8000 | 0.8000 | 0.9750 | 0.9000 | 15.60 | 5.50 | 10.10 |
| musique | native20 | 0.5000 | 0.6257 | 0.7333 | 0.5000 | 20.00 | 20.00 | 0.00 |
| musique | native20-sef | 0.3000 | 0.3857 | 0.6000 | 0.3000 | 20.00 | 6.70 | 13.30 |
| musique | dcd-all | 0.5000 | 0.6257 | 0.7083 | 0.5000 | 15.30 | 15.30 | 0.00 |
| musique | dcd-sef | 0.3000 | 0.3857 | 0.5750 | 0.3000 | 15.30 | 5.50 | 9.80 |

## Per-item changes and regressions

### hotpotqa / native20-sef / 5a75f0ea5542994ccc91866c
- Question: What major truck road is located in Backford Cross?
- Before: 'A41'; after: 'A41'
- F1 delta: 0.0000; Evidence Recall delta: -0.5000
- Context count: 20 -> 4; fallback: False

### hotpotqa / native20-sef / 5a7eb9f355429934daa2fc53
- Question: The St. Louis Bay Bridge runs between Bay St. Louis and a city in what county?
- Before: 'Harrison County'; after: 'Sonoma County'
- F1 delta: -0.4000; Evidence Recall delta: -0.5000
- Context count: 20 -> 4; fallback: False

### hotpotqa / dcd-sef / 5a75f0ea5542994ccc91866c
- Question: What major truck road is located in Backford Cross?
- Before: 'A5117'; after: 'A5117'
- F1 delta: 0.0000; Evidence Recall delta: -0.5000
- Context count: 15 -> 5; fallback: False

### hotpotqa / dcd-sef / 5a7eb9f355429934daa2fc53
- Question: The St. Louis Bay Bridge runs between Bay St. Louis and a city in what county?
- Before: 'Harrison County'; after: 'Sonoma County'
- F1 delta: -0.4000; Evidence Recall delta: -0.5000
- Context count: 15 -> 4; fallback: False

### two_wiki / native20-sef / 12a3078c097f11ebbdb0ac1f6bf848b6
- Question: Are both Gravitation: Variation In Time And Space and The Boys Of Ghost Town from the same country?
- Before: 'No'; after: 'Yes'
- F1 delta: 1.0000; Evidence Recall delta: 0.0000
- Context count: 20 -> 2; fallback: False

### two_wiki / native20-sef / a96f0a34087911ebbd67ac1f6bf848b6
- Question: Who was born later, Tony Iob or Hilary Thayer Hamann?
- Before: 'Hilary Thayer Hamann'; after: 'Tony Iob'
- F1 delta: 1.0000; Evidence Recall delta: 0.0000
- Context count: 20 -> 2; fallback: False

### two_wiki / native20-sef / ce6bd0b008a411ebbd7dac1f6bf848b6
- Question: Are The Marriage Of William Ashe (1921 Film) and Ad Astra (Film) both from the same country?
- Before: 'Yes'; after: 'No'
- F1 delta: -1.0000; Evidence Recall delta: 0.0000
- Context count: 20 -> 4; fallback: False

### two_wiki / native20-sef / e0780f7608b811ebbd88ac1f6bf848b6
- Question: Who was born earlier, Vladimir Jovančić or Denisa Dvořáková?
- Before: 'Vladimir Jovančić'; after: 'Denisa Dvořáková'
- F1 delta: -1.0000; Evidence Recall delta: 0.0000
- Context count: 20 -> 2; fallback: False

### two_wiki / dcd-sef / 12a3078c097f11ebbdb0ac1f6bf848b6
- Question: Are both Gravitation: Variation In Time And Space and The Boys Of Ghost Town from the same country?
- Before: 'No'; after: 'Yes'
- F1 delta: 1.0000; Evidence Recall delta: 0.0000
- Context count: 15 -> 2; fallback: False

### two_wiki / dcd-sef / a96f0a34087911ebbd67ac1f6bf848b6
- Question: Who was born later, Tony Iob or Hilary Thayer Hamann?
- Before: 'Hilary Thayer Hamann'; after: 'Tony Iob'
- F1 delta: 1.0000; Evidence Recall delta: 0.0000
- Context count: 14 -> 2; fallback: False

### two_wiki / dcd-sef / ce6bd0b008a411ebbd7dac1f6bf848b6
- Question: Are The Marriage Of William Ashe (1921 Film) and Ad Astra (Film) both from the same country?
- Before: 'Yes'; after: 'No'
- F1 delta: -1.0000; Evidence Recall delta: 0.0000
- Context count: 14 -> 5; fallback: False

### two_wiki / dcd-sef / e0780f7608b811ebbd88ac1f6bf848b6
- Question: Who was born earlier, Vladimir Jovančić or Denisa Dvořáková?
- Before: 'Vladimir Jovančić'; after: 'Denisa Dvořáková'
- F1 delta: -1.0000; Evidence Recall delta: 0.0000
- Context count: 17 -> 2; fallback: False

### musique / native20-sef / 2hop__132929_120537
- Question: When was the company that makes Skyflash abolished?
- Before: '1991'; after: '2001'
- F1 delta: 0.0000; Evidence Recall delta: 0.0000
- Context count: 20 -> 9; fallback: False

### musique / native20-sef / 2hop__161915_78851
- Question: which professional sports team would you not see play a home game in the arena where the last place Cream performed?
- Before: 'New York Knicks'; after: 'Washington Capitals'
- F1 delta: 0.0000; Evidence Recall delta: -0.5000
- Context count: 20 -> 5; fallback: False

### musique / native20-sef / 2hop__250030_7298
- Question: Who started out his career on adult contemporary radio along with the performer of All That Echoes?
- Before: 'Michael Bublé'; after: 'Barry Manilow'
- F1 delta: -1.0000; Evidence Recall delta: -0.5000
- Context count: 20 -> 4; fallback: False

### musique / native20-sef / 2hop__46862_68042
- Question: When did the political party that favored harsh punishment of southern states after the Civil War, gain control of the House?
- Before: '1875'; after: '1869'
- F1 delta: 0.0000; Evidence Recall delta: 0.0000
- Context count: 20 -> 3; fallback: False

### musique / native20-sef / 3hop1__109113_720914_41132
- Question: How many times did plague occur in the place where Venus with a Mirror's creator died?
- Before: '22'; after: '3'
- F1 delta: -1.0000; Evidence Recall delta: -0.3333
- Context count: 20 -> 6; fallback: False

### musique / native20-sef / 4hop1__151650_5274_458768_33633
- Question: What date did Gaspar reach the region which would be the headquarters of the record label of which the only larger label is the one that signed Desde El Principio?
- Before: 'May 1769'; after: '1995'
- F1 delta: -0.4000; Evidence Recall delta: 0.0000
- Context count: 20 -> 10; fallback: False

### musique / dcd-sef / 2hop__132929_120537
- Question: When was the company that makes Skyflash abolished?
- Before: '1991'; after: '2001'
- F1 delta: 0.0000; Evidence Recall delta: 0.0000
- Context count: 17 -> 7; fallback: False

### musique / dcd-sef / 2hop__161915_78851
- Question: which professional sports team would you not see play a home game in the arena where the last place Cream performed?
- Before: 'New York Knicks'; after: 'Washington Capitals'
- F1 delta: 0.0000; Evidence Recall delta: -0.5000
- Context count: 18 -> 4; fallback: False

### musique / dcd-sef / 2hop__250030_7298
- Question: Who started out his career on adult contemporary radio along with the performer of All That Echoes?
- Before: 'Michael Bublé'; after: 'Barry Manilow'
- F1 delta: -1.0000; Evidence Recall delta: -0.5000
- Context count: 16 -> 6; fallback: False

### musique / dcd-sef / 2hop__46862_68042
- Question: When did the political party that favored harsh punishment of southern states after the Civil War, gain control of the House?
- Before: '1875'; after: '1869'
- F1 delta: 0.0000; Evidence Recall delta: 0.0000
- Context count: 15 -> 1; fallback: True

### musique / dcd-sef / 3hop1__109113_720914_41132
- Question: How many times did plague occur in the place where Venus with a Mirror's creator died?
- Before: '22'; after: '3'
- F1 delta: -1.0000; Evidence Recall delta: -0.3333
- Context count: 12 -> 4; fallback: False

### musique / dcd-sef / 4hop1__151650_5274_458768_33633
- Question: What date did Gaspar reach the region which would be the headquarters of the record label of which the only larger label is the one that signed Desde El Principio?
- Before: 'May 1769'; after: '1949'
- F1 delta: -0.4000; Evidence Recall delta: 0.0000
- Context count: 17 -> 6; fallback: False

## Decision

HOLD: stop before smoke-100. HotpotQA and MuSiQue violate answer/evidence non-regression guards. Paired candidate IDs are identical; the evidence decline occurs after SEF filtering. No threshold/model change was made using evaluation Gold. Need review of filter false negatives and training-label/threshold calibration before a separately registered candidate.

Raw summaries: /home/kaibo/DCF-RAG/DCF-RAG/experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-b47c7e8/smoke-10/<arm>/<dataset>/offline-metrics.json
Per-item audit: /home/kaibo/DCF-RAG/DCF-RAG/experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-b47c7e8/smoke-10-paired-changes.json
