# English Writing & Anti-Slop Guide (`style/en.md`)

Every rule below is grounded in peer-reviewed cognitive/usability research or official plain-language standards.

## 1. Core Principles & Evidence

1. **Front-load the main conclusion (Inverted Pyramid & Scanning):**
   - Put the key takeaway in the first 1–2 sentences of each page and section.
   - *Source:* Jakob Nielsen (1997), *"How Users Read on the Web"* (Nielsen Norman Group): 79% of readers scan rather than read word-for-word, and concise, scannable, objective writing improves measured usability by 124%.
2. **Limit working-memory chunks (3–4 concepts per group):**
   - Group related points into bulleted lists of at most 3–4 items per chunk; break dense blocks with clear subheadings.
   - *Source:* Nelson Cowan (2001), *"The magical number 4 in short-term memory: A reconsideration of mental storage capacity"*, *Behavioral and Brain Sciences*, 24(1), 87–114 ($4 \pm 1$ chunks capacity limit).
3. **Keep sentences short and syntactically direct (Avg ≤ 20 words, Max ≤ 35 words):**
   - Use Subject–Verb–Object order and active voice. Split multi-clause nested sentences so readers do not exhaust working memory holding unresolved modifiers.
   - *Source:* John Sweller (1988), *"Cognitive load during problem solving: Effects on learning"*, *Cognitive Science*, 12(2), 257–285 (Cognitive Load Theory — extraneous syntactic complexity consumes limited working memory); US Federal Plain Language Guidelines (average 15–20 words per sentence).
4. **Keep paragraphs brief (≤ 4 sentences) and insert headings frequently (at least every 300 words):**
   - Short paragraphs and meaningful headings act as visual anchors for scanning readers.
   - *Source:* Nielsen (1997), NN/g eye-tracking & web-readability guidelines; US Plain Language Guidelines.
5. **Objective, concrete prose (zero hype or filler):**
   - Replace vague qualifiers ("very important", "game-changing") with specific facts and citations.
   - *Source:* Nielsen (1997) — removing promotional/fluff phrasing directly increases reader comprehension and trust.

## 2. Automated Thresholds (Enforced by `scripts/style_check.py`)

- Average sentence length: **≤ 20 words**
- Maximum single sentence length: **≤ 35 words**
- Maximum paragraph length: **≤ 4 sentences**
- Maximum prose words without a heading: **≤ 300 words**

## 3. Banned AI-Slop Phrases

Never use these filler phrases in wiki or report prose (exact matches fail `style_check.py`):

- `delve into`
- `it is important to note`
- `it's important to note`
- `in today's fast-paced world`
- `game-changer`
- `tapestry`
- `testament to`
- `serves as a reminder`
- `underscores the importance`
- `in conclusion`
- `furthermore, it is worth noting`
- `a double-edged sword`
- `navigating the complexities`
- `shed light on`
- `at the end of the day`
- `revolutionize`
- `unlock the potential`
- `pivotal role`

## Needs a source

- *(None — all active rules cite Sweller 1988, Cowan 2001, Nielsen 1997, or US Plain Language Guidelines.)*
