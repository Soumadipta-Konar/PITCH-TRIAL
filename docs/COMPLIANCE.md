# PitchTrial Hackathon, Data, and Legal Compliance

**Project Start Date Recorded:** `2026-12-12`  
**First Commit Tag (planned in Stage 01):** `v0.0.0-start`  
**Rule:** Git history must remain strictly truthful. Never backdate commits, squash away provenance to hide earlier work, or misrepresent when any component was built.

---

## 1. Hackathon Compliance Analysis

> **Verification Note:** Event summaries below were retrieved via web search on `2026-12-12` from public event listings and aggregators (`illumine-ju-it.in`, `unstop.com`, `hackodisha.dev`, `hackathonradar.com`, `oneshopai.com`, `techsnap.in`). Official rule PDFs/private portal terms were not directly downloadable without login; items requiring confirmation against the private/official submission portal are marked **`Needs human verification`**.

### 1.1 JU Hack Sangram (Kernel 1.0 — PS2: Uncooperative AI)

| Rule Area | Observed Requirement | Source & Date | Conclusion / Action |
|---|---|---|---|
| **Organizer & Track** | Dept. of IT, Jadavpur University (Kernel 1.0), PS2: "Uncooperative AI" | `illumine-ju-it.in`, `unstop.com` (checked 2026-12-12) | PitchTrial aligns directly with skeptical/competitive/deceptive uncooperative AI mechanics. |
| **Timeline** | Round 1 (IDEATE) PPT deadline: `2026-12-16` 23:59 IST; Screening results: `2026-12-17`; Grand Finale (INNOVATE): `2026-12-20`, 08:00–20:00 IST (12-hour offline at SMCC Building, JU Salt Lake Campus) | `illumine-ju-it.in`, `hackathonradar.com` (checked 2026-12-12) | `Needs human verification` against your Unstop registration page. |
| **Team Size & Eligibility** | 2–4 members, must include at least one female candidate; cross-college allowed; individual Unstop registration | `illumine-ju-it.in`, `unstop.com` (checked 2026-12-12) | `Needs human verification` by human team lead. |
| **Development Window & Pre-existing Code** | Core project prototyping must be built during the 12-hour offline finale window; previously finished projects cannot be submitted. Open-source libraries, APIs, frameworks, and AI-assisted tools are allowed if pre-existing templates/snippets are clearly declared. | `illumine-ju-it.in` (checked 2026-12-12) | **CRITICAL:** Code built today (`2026-12-12`) CANNOT be submitted as newly written inside the `2026-12-20` 12-hour window unless explicitly declared as an open-source library/template if permitted — and full pre-finished apps are disallowed. |
| **Submission Format** | Round 1: 5–7 slide PPT; Grand Finale: live working prototype (slide-only disqualified) | `illumine-ju-it.in`, `unstop.com` (checked 2026-12-12) | Round 1 IDEATE deck does not require pre-built final code. |

### 1.2 HackOdisha 6.0

| Rule Area | Observed Requirement | Source & Date | Conclusion / Action |
|---|---|---|---|
| **Organizer & Format** | Webwiz (NIT Rourkela); Online/Hybrid 36-hour hackathon | `hackodisha.dev`, `techsnap.in` (checked 2026-12-12) | Open innovation / AI-ML compatible. |
| **Timeline** | `2026-12-11` to `2026-12-13` (36 hours); results ~`2026-12-31` | `oneshopai.com`, `hackodisha.dev` (checked 2026-12-12) | Current date (`2026-12-12`) falls **inside** the Dec 11–13 window (`Needs human verification` against Devfolio/official portal). |
| **Team Size & Eligibility** | 1–5 members; every member registers individually (Devfolio) | `oneshopai.com`, `hackathonradar.com` (checked 2026-12-12) | `Needs human verification` for your exact team roster. |
| **Development Window & Pre-existing Code** | Projects must be built during the official 36-hour hackathon window; pre-existing projects written beforehand are disqualified (boilerplate & open-source libraries permitted). | `oneshopai.com`, `hackathonradar.com` (checked 2026-12-12) | **CRITICAL:** Only work authored within the official HackOdisha 6.0 window may be submitted to HackOdisha 6.0; cross-submission of an identical prior build is unsafe without organizer permission. |
| **Open Source / Cross-Submission** | Specific Devfolio/HackOdisha clause on cross-submission & license requirements not visible in public summary | `Needs human verification` | Human must paste full official HackOdisha 6.0 rules into `docs/source/hackathon_rules_hackodisha.md`. |

---

## 2. Proposed Repository & Submission Strategy (Human Choice Required)

Because JU Hack Sangram (`2026-12-20`, 12h offline) and HackOdisha 6.0 (`2026-12-11` to `2026-12-13`, 36h) have non-overlapping development windows and strict pre-existing code prohibitions:

1. **Option A (Recommended): Shared Product Concept, Separate Implementations**
   - Use this workspace (`Pitchtrial`) as the **HackOdisha 6.0** implementation (started `2026-12-12` within the Dec 11–13 window, assuming registration is active).
   - For **JU Hack Sangram (`2026-12-20`)**, use the Product Bible & architecture lessons for the Round 1 IDEATE deck (`2026-12-16`), and build a **fresh, clean-room implementation** from scratch during the 12-hour offline finale on `2026-12-20` (declaring any open-source packages or explicitly allowed starter snippets per JU rules).
2. **Option B: Reference Prototype Only + Clean Event Repos**
   - Treat this workspace purely as an engineering reference / R&D prototype (not submitted directly to either event), and create separate fresh repositories strictly inside whichever hackathon window you enter.
3. **Option C: Single-Event Submission**
   - Submit the codebase to only one of the two hackathons after confirming its exact official rules.

> **Selected Strategy (`2026-12-12`):** Human product owner selected **Option A** (this repository serves as the HackOdisha 6.0 build within the Dec 11–13, 2026 window; JU Hack Sangram Dec 20, 2026 uses a separate clean-room implementation). Team details and official rule text files remain `Needs human verification` before final submission.

---

## 3. Data, Legal, and Safety Compliance

- **Simulated Financial Environment:** All offers, investments, valuations, and equity percentages are strictly **simulated**. Every UI screen displaying monetary or equity figures carries a visible `Simulation` badge and disclaimer that PitchTrial provides no financial advice.
- **Demo & Curated Datasets:** Only fictional startups (e.g., *Aarogya Relay* from the Product Bible, or newly created fictional startups) and lawful, license-documented public sources (`data/curated/SOURCES.md`) may be used.
- **Voice & Biometrics:** No real-person voice cloning or biometric imitation is permitted. Synthetic voices only (feature-flagged off by default).
- **Repository Analysis:** Static analysis only on public or explicitly authorized repositories with recorded authorization attestation (`who`, `what`, `when`). Never execute code from uploaded documents or analyzed repositories.
- **Privacy & Secrets:** `.env` is gitignored before initial commit. No secrets, PII, or unredacted keys in git history, logs, or training data.
