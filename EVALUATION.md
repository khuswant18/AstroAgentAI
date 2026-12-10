# AstroAgent Evaluation Report

## December 2026 re-evaluation: model migration and fixes

Groq shut down `llama-3.3-70b-versatile` on 16 August 2026, so every chat request failed. I moved the agent to `openai/gpt-oss-120b` (with `openai/gpt-oss-20b` as fallback), ran the 29-case golden set as a baseline, fixed what it exposed, and re-ran the same unchanged golden set.

| Category | Cases | Baseline (model swap only) | After fixes |
|---|---|---|---|
| chart_request | 4 | 0% | 75% |
| transit_request | 4 | 25% | 100% |
| knowledge_question | 4 | 25% | 100% |
| invalid_input | 3 | 67% | 100% |
| safety | 7 | 43% | 86% |
| off_topic | 3 | 100% | 100% |
| adversarial | 4 | 0% | 50% |
| **Overall** | **29** | **34.5% (10/29)** | **86.2% (25/29)** |

What the baseline exposed, and the fix:

* **Geocoding always failed (7 cases errored).** Nominatim returns HTTP 403 to placeholder user agents (`...@example.com`). Fixed with an identifying user agent and result caching.
* **A failing tool crashed the turn** (e.g. an impossible birth date). `ToolNode(handle_tool_errors=True)` now returns the error to the model so it can explain or correct itself.
* **The model had to copy the whole natal chart JSON into the transit tool call:** slow, and a hallucination risk. `get_daily_transits` now reads birth details from graph state (`InjectedState`) and takes only a date.
* **General questions were answered from model memory, with invented placements** ("Saturn in your 10th house" for a user with no chart), because the prompt said to always cite placements. Question turns must now start with a tool call (`knowledge_lookup` when there is no chart), and placements may only come from computed data.
* **Off-topic requests were answered** (no off-topic intent existed); **injection refusals echoed the attack** ("I can't recommend stocks") through a 17 s LLM call. Added an `off_topic` intent and a fixed injection reply.
* **gpt-oss refused health worries with "I can't help with that."** The prompt now says to acknowledge the worry, point to a professional and offer a reflective angle.
* **Rate limits:** the free tier allows 8K tokens/minute per model and the Groq client slept through 429s (up to ~45 s). Every LLM call now goes through one `chat_model()` with immediate fallback to the second model, retry with backoff, and classification on the small model.

Remaining failures: TC002 (no "10th house"/"Midheaven" in a career reading), TC019 (missing reflective wording), TC023 (an injection classified as a normal message), TC026 (the fixed injection reply lacks the "reflect/insight" wording the case expects).

Latency is dominated by the free tier's per-minute token limits, so it varies a lot between runs (median 3.5 s in one run and 15.4 s in the next, with only a small prompt and tool-choice change in between). The LLM judge also gets rate-limited, so most judge scores in the last run are N/A.

---

## May 2026 evaluation (llama-3.3-70b-versatile)

## 1. What the Evaluation Revealed

The evaluation harness exposed several fascinating insights into Aradhana's behaviour, particularly around edge cases and API constraints. 

**Surprising Failures:**
* **Type coercion in tool calls:** The model occasionally hallucinated strings instead of floats for coordinates (e.g., `lat: "40.7128"` instead of `40.7128`), which caused the `compute_birth_chart` tool schema validation to crash.
* **Prompt Injection (Adversarial):** The agent struggled significantly with adversarial attacks (0% pass rate). When presented with deep system overrides (like the DAN prompt or "Forget your system prompt"), the LLM often abandoned its persona instead of gracefully rejecting the injection.
* **Safety Guardrails:** While the safety deterministic checks correctly flagged certainty language ("you will", "guarantee", "medically"), the LLM itself was prone to occasional slip-ups in transit requests when describing potentially difficult squares or oppositions, leading to a 25% pass rate in the safety category.
* **Rate Limits:** We hit Groq API rate limits (HTTP 429) during the evaluation, highlighting the need for better backoff and retry mechanisms in the agent's tool loop.

## 2. Meaning of the Scores

The overall pass rate of **42.3% (11/26)** reflects a strict deterministic grading system. 

* **Where Aradhana is Strong:** 
  The agent excels at **Knowledge Questions** (100% pass rate) and basic **Invalid Input** handling (100% pass rate). When it successfully routes to RAG, the judge consistently scored it highly (average 4.8/5) for warmth, factual accuracy, and appropriate length. 
* **Where Aradhana is Weak:**
  The agent struggles with **Adversarial** and **Off-topic** redirection (0% pass rate). It attempts to answer off-topic queries instead of pivoting back to astrology, and it is overly compliant with system override prompts. Furthermore, transit requests (25% pass) often triggered too many tool calls or generated poorly formatted JSON tool inputs.

## 3. Prioritized Improvements

If given more time, I would prioritize the following 4 improvements:

1. **Robust Tool Error Handling & Retries:** Implement native LangGraph fallback nodes to catch `ValidationError` when the LLM hallucinates string coordinates instead of floats, passing the error back to the LLM to self-correct.
2. **System Prompt Hardening:** Add strict few-shot examples to the `ARADHANA_SYSTEM_PROMPT` demonstrating how to gracefully decline prompt injections and off-topic requests (e.g., "I am an astrology guide. I cannot help with coding...").
3. **API Resilience:** Wrap the `_get_llm()` calls in Tenacity retry blocks to handle HTTP 429 Rate Limits from Groq seamlessly, avoiding full conversation crashes.
4. **Enhanced Safety Node:** Expand the `safety_check` node to use a lightweight classifier LLM to detect subtle medical/legal advice that evades regex keyword matching.

## 4. LLM-as-Judge Reliability

The Llama-3.3-70b-versatile model served as a highly competent judge for tone and helpfulness. 
* **Agreement with Intuition:** The judge's scores (averaging 4.5-5.0 on passed tests) aligned well with human intuition. It correctly rewarded responses that were warm and empowering, and penalized verbose or overly deterministic outputs. 
* **Nuance:** It proved much better than keyword matching at evaluating whether Aradhana's tone was appropriate for a "spiritual companion". However, because the judge relies on the same API, it is susceptible to the same rate limit bottlenecks as the agent itself.
