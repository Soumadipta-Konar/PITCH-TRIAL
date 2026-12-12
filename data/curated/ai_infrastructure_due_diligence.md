# Technical Architecture & AI Infrastructure Due Diligence Reference

> Note: Benchmark criteria below are original engineering due-diligence rules authored for PitchTrial testing (`CC0-1.0`). No third-party proprietary architecture claims are asserted.

- **Thin LLM Wrapper vs. Defensible System:** Calling a hosted LLM completion endpoint directly with prompt engineering alone provides minimal defensibility. Defensible AI systems separate deterministic rules, state machines, domain-grounded retrieval, and verifiable tool outputs from generative inference.
- **Hallucination & Citation Grounding:** Production RAG and agent workflows must constrain citations strictly to retrieved passage IDs (`evidence_id`), preserve provenance hashes, separate observed evidence from model inferences, and refuse fabricated references.
- **Latency, Memory & Quantized Serving:** Claims of "sub-second local 7B inference on consumer laptops" require verified VRAM/RAM budgets, batching profiles, and P95 measurements; running quantized 7B weights alongside a heavy desktop stack on <= 16 GB RAM commonly causes timeout degradation without fallback routing.
- **Distributed Scale vs. Monolith Audits:** Static AST analysis confirming synchronous HTTP handlers (`requests`/`httpx`) or absence of broker imports (`celery`, `kafka`, `ray`) indicates unverified scale claims in inspected code — never an outright proof that external cloud workers do not exist.
- **Security & Prompt Boundary Hygiene:** Untrusted uploads and user prompts must be delimited strictly as data, validated against typed output schemas, isolated per session scope, and stripped of arbitrary filesystem/shell tools.
