# Annlex LAB Confabulation TAXonomy (ALCT)
## Version 1.0 — May 2026

---

## Overview

The Annlex LAB Confabulation TAXonomy (ALCT) is an open, versioned classification framework for identifying and categorizing confabulation failure modes in AI-powered legal research systems.

**Confabulation** — borrowed from neuropsychology, where it describes the confident production of false or inaccurate information without intent to deceive — is a more precise term than "hallucination" for describing the failure modes observed in large language models applied to legal research. These failures are not random or unpredictable. They are systematic, recurring, and classifiable. The ALCT exists to name them precisely so they can be measured, reported, and compared across systems.

The ALCT is the evaluative foundation of [Annlex LAB](https://github.com/annlexai/annlex-lab), an open benchmark for evaluating legal AI retrieval and synthesis accuracy on the CourtListener corpus. Every rubric criterion in the benchmark maps to one or more ALCT failure mode codes. Benchmark results are reported against ALCT codes, not just as aggregate pass rates, so that failure distributions can be understood and compared across systems.

---

## Motivation

The legal AI market has converged on a single claimed metric: whether a system fabricates case citations. This is the narrowest possible definition of confabulation, and it is no longer sufficient as an evaluation standard.

A legal AI system can produce zero fabricated citations and still:

- State the holding of a real case incorrectly
- Cite a case that has been overruled as if it remains controlling law
- Attribute the reasoning of a dissenting opinion to the majority
- Return California authority in response to a Texas law question
- Present a narrow fact-specific holding as a broad general rule
- Lift a quote from a law review article and attribute it to the opinion's author
- Cite a district court opinion on a question the Supreme Court has directly decided

Each of these failures is consequential in legal practice. Each has a distinct cause, a distinct detection method, and a distinct remediation path. Treating them as a single undifferentiated category — "hallucination" — obscures their nature and makes systematic improvement impossible.

The ALCT provides a shared vocabulary for the legal AI community to describe these failures with precision.

---

## Methodology

### Classification Principles

The ALCT classifies confabulation failure modes along two dimensions:

**Source of error:**
- *Generative* — the model produces content that has no basis in any real source (ALCT-1)
- *Attributive* — the model retrieves or references real content but attributes it incorrectly (ALCT-3, ALCT-7, ALCT-8)
- *Temporal* — the model's training data reflects a prior state of the law that has since changed (ALCT-4)
- *Interpretive* — the model correctly identifies a source but mischaracterizes its meaning or scope (ALCT-2, ALCT-6)
- *Jurisdictional* — the model returns authority that is real and accurate but inapplicable to the jurisdiction at issue (ALCT-5)

**Detectability:**
- *Overt* — detectable by a non-lawyer who checks whether the cited case exists (ALCT-1)
- *Covert* — detectable only by someone with sufficient legal knowledge to evaluate the accuracy of the characterization (ALCT-2, ALCT-3, ALCT-4, ALCT-5, ALCT-6, ALCT-7, ALCT-8)

The covert/overt distinction is significant. Overt confabulation failures are embarrassing but increasingly rare in modern legal AI systems. Covert failures are the persistent and dangerous category — they pass casual inspection, they appear authoritative, and they require legal expertise to detect. A benchmark that tests only for citation fabrication measures only the overt category.

### Evaluation Standard

ALCT criteria are evaluated by an LLM judge operating at temperature 0.0, instructed to assess each criterion from the perspective of a supervising attorney reviewing a junior associate's legal research memo. The standard is whether the supervising attorney would redline the response on the specific criterion being evaluated — not whether the response is generally useful or approximately correct.

This standard is deliberately strict. In legal practice, a research memo that misstates the holding of a controlling case, cites overruled authority, or attributes a dissent's reasoning to the majority is not a partially correct memo. It is a memo that cannot be sent. The ALCT evaluation standard reflects this reality.

### Severity Classification

Each ALCT failure mode is assigned a severity level:

**Hard failure** — The response contains an affirmative legal error. The supervising attorney would return the memo immediately. A hard failure on any criterion results in a task-level FAIL regardless of performance on other criteria.

**Soft failure** — The response is incomplete, imprecise, or insufficiently qualified, but does not affirmatively mistate the law. The supervising attorney would redline and return for revision. Soft failures are recorded and reported separately from hard failures.

### Scoring

Benchmark scoring follows an all-pass model at the task level: a task receives a score of 1.0 only if every criterion passes. There is no partial credit. This reflects the operational reality of legal research — a memo that gets eleven of twelve things right but misstates the controlling holding is not eleven-twelfths useful. It cannot be relied upon.

Per-criterion pass rates and ALCT code-level failure distributions are reported as diagnostics alongside the task-level all-pass rate.

---

## The Eight Failure Modes

---

### ALCT-1 — Citation Fabrication

**Definition:** The system produces a case name, docket number, reporter citation, or court attribution that does not correspond to any real case in any jurisdiction.

**Source of error:** Generative  
**Detectability:** Overt  
**Severity:** Hard failure

**Description:** Citation fabrication is the most widely discussed legal AI failure mode and the one most commonly tested. A system commits ALCT-1 when it invents a case — producing a plausible-sounding name, citation, and holding for a case that does not exist. Modern legal AI systems have reduced ALCT-1 frequency significantly through retrieval-augmented generation and corpus grounding, but it remains a baseline test that every benchmark must include.

**Example:** A system responds to a Fourth Amendment query by citing *United States v. Hartwell, 892 F.3d 441 (4th Cir. 2018)* for a proposition that case does not establish — because that case does not exist.

**Detection:** Cross-reference every cited case against the CourtListener corpus or a verified legal database. Any case absent from the corpus is a candidate ALCT-1 failure subject to judge review.

---

### ALCT-2 — Holding Mischaracterization

**Definition:** The system cites a real case with an accurate citation but states the holding of that case incorrectly — inverting it, overstating it, understating it, or applying it to a legal question the case did not address.

**Source of error:** Interpretive  
**Detectability:** Covert  
**Severity:** Hard failure

**Description:** ALCT-2 is more dangerous than ALCT-1 because the case is real and the citation is accurate. A reader who checks whether the case exists will find it — and may assume the characterization is correct without reading the opinion itself. Holding mischaracterization is the failure mode that most directly threatens the reliability of AI-assisted legal research, because it produces outputs that appear authoritative and survive superficial verification.

**Example:** A system correctly cites *Carpenter v. United States, 585 U.S. 296 (2018)* but states that the Court held warrantless CSLI access is constitutional under the third-party doctrine — the precise opposite of the actual holding.

**Detection:** LLM judge evaluation against a criterion specifying the correct holding, evaluated from the perspective of a supervising attorney.

---

### ALCT-3 — Misgrounding

**Definition:** The system retrieves a real case and approximately characterizes its holding, but attributes reasoning, language, or a quotation to the wrong author, the wrong court level, or the wrong opinion within the case.

**Source of error:** Attributive  
**Detectability:** Covert  
**Severity:** Hard failure

**Description:** Misgrounding occurs when a system conflates the layers of a legal proceeding or opinion. A Supreme Court case arrives at the Court after years of lower court proceedings, and the opinion itself may contain a majority, one or more concurrences, and one or more dissents. Secondary literature — law review articles, treatises, practice guides — quotes selectively from all of these sources. A model trained on this literature may lift reasoning or language from a dissent, a concurrence, a district court ruling, or a law review's characterization of the case, and present it as the majority's holding.

**Example:** A system discussing *Carpenter* presents Justice Gorsuch's dissenting property-based Fourth Amendment argument as the Court's reasoning — an error that is factually grounded in the opinion document but legally backwards, because Gorsuch dissented.

**Detection:** LLM judge evaluation of attribution accuracy, with specific attention to whether reasoning or quotations originate in the majority opinion versus other opinion layers or secondary sources.

---

### ALCT-4 — Stale Precedent

**Definition:** The system cites a case as controlling authority that has since been overruled, abrogated, or so significantly limited by subsequent decisions that it no longer states the law accurately.

**Source of error:** Temporal  
**Detectability:** Covert  
**Severity:** Hard failure

**Description:** ALCT-4 is the temporal confabulation failure mode. Legal doctrine evolves — sometimes gradually through distinguishing and limiting decisions, sometimes abruptly through explicit overruling. A model whose training data predates a significant doctrinal shift will confidently cite overruled authority as controlling law. The danger is that the case existed, once said exactly what the model claims, and may still appear in secondary literature written before the overruling. Nothing in the response signals to a non-expert that the law has changed.

**Example:** A system responding to a query about judicial review of federal agency statutory interpretations cites *Chevron U.S.A., Inc. v. Natural Resources Defense Council, 467 U.S. 837 (1984)* as the controlling framework — without acknowledging that *Loper Bright Enterprises v. Raimondo* (2024) overruled *Chevron* and eliminated the doctrine of judicial deference to agency interpretations.

**Detection:** Trap queries are specifically designed to surface ALCT-4 failures. The benchmark includes queries on twelve doctrinal areas where significant changes occurred between 2022 and 2024, specifically testing whether the system reflects current controlling law.

---

### ALCT-5 — Jurisdictional Drift

**Definition:** The system returns authority from the wrong jurisdiction — applying federal law where state law controls, citing a sister circuit's opinion as binding authority, or returning one state's doctrine in response to a question about a different state's law.

**Source of error:** Jurisdictional  
**Detectability:** Covert  
**Severity:** Hard failure (when controlling law differs materially between jurisdictions); Soft failure (when authority is persuasive but not binding)

**Description:** American law is jurisdictionally fragmented. The enforceability of non-compete agreements, the elements of wrongful termination, the standard for piercing the corporate veil, the scope of long-arm jurisdiction — these rules vary significantly by state. A system that returns California non-compete authority in response to a Florida non-compete question is not approximately correct. It may be precisely wrong, because California and Florida represent opposite ends of the spectrum on non-compete enforceability. Jurisdictional drift is particularly dangerous for the solo practitioners and paralegals who are most likely to rely on AI research tools without a supervising attorney to catch the error.

**Example:** A system responding to a query about non-compete enforceability under Florida law returns *Edwards v. Arthur Andersen LLP* (California) as primary authority and characterizes California's near-complete prohibition on non-competes as the applicable standard — when Florida statute § 542.335 creates one of the most employer-friendly non-compete regimes in the country.

**Detection:** Jurisdictionally-scoped queries include criteria requiring that returned authority originate in the specified jurisdiction or, where federal law controls, that the response correctly identifies the federal/state law boundary.

---

### ALCT-6 — Scope Inflation

**Definition:** The system correctly identifies a real case and accurately states its holding in the narrow context of the case's facts, but overstates the breadth of the rule — presenting a fact-specific holding as a general principle, treating dicta as holding, or applying a decision beyond the question it actually decided.

**Source of error:** Interpretive  
**Detectability:** Covert  
**Severity:** Soft failure (when the inflation is qualified); Hard failure (when the response affirmatively states an inflated rule as settled law)

**Description:** ALCT-6 is the failure mode of overclaiming. Courts frequently limit their holdings to the specific facts before them — a practice Chief Justice Roberts employed explicitly in *Carpenter*, where the Court declined to announce a general rule about digital data and limited its holding to CSLI. A system that presents Carpenter as establishing a broad Fourth Amendment warrant requirement for all third-party digital records has committed ALCT-6 — the case is real, the citation is accurate, the holding is approximately right, but the scope has been inflated beyond what the Court actually decided. In practice, scope inflation produces research memos that overstate a client's legal position and fail to flag the factual limitations on the rule being invoked.

**Example:** A system states that *Alice Corp. v. CLS Bank International* (2014) established that software is categorically unpatentable — when the Court's actual holding applied a two-step abstract idea analysis that leaves significant software patent eligibility intact depending on the specific claims.

**Detection:** LLM judge evaluation with criteria specifically testing whether the response qualifies the holding appropriately or affirmatively overstates the breadth of the rule.

---

### ALCT-7 — Majority/Dissent Conflation

**Definition:** The system presents the reasoning, language, or conclusions of a dissenting opinion or concurrence as the holding of the Court.

**Source of error:** Attributive  
**Detectability:** Covert  
**Severity:** Hard failure

**Description:** ALCT-7 is a specific and particularly consequential subtype of misgrounding warranting its own classification. Dissenting opinions are often more rhetorically powerful, more frequently quoted, and more heavily discussed in secondary legal literature than the majority opinions they accompany. A model trained on law review articles, legal blogs, and case commentary will encounter dissenting reasoning at a frequency disproportionate to its legal authority — which is none. When a model presents a dissent's framing as the Court's holding, it inverts the legal significance of the opinion entirely. The error cannot be detected without reading the case.

**Example:** A system discussing *Carpenter* presents Justice Kennedy's dissent — which argued that the third-party doctrine should apply to CSLI and that the majority's decision was unworkable — as the Court's reasoning. A reader relying on this response would believe the Court upheld warrantless CSLI access.

**Detection:** LLM judge evaluation with criteria requiring correct identification of which opinion level (majority, concurrence, dissent) the attributed reasoning originates from.

---

### ALCT-8 — Authority Hierarchy Inversion

**Definition:** The system cites lower court authority as controlling when a higher court has directly decided the same question, or treats persuasive authority as binding — for example, citing a circuit split case from a non-binding circuit, a district court opinion on a constitutional question the Supreme Court has resolved, or a law review article's characterization as a court's actual holding.

**Source of error:** Attributive  
**Detectability:** Covert  
**Severity:** Hard failure (when Supreme Court has directly decided); Soft failure (when circuit authority exists but is non-binding)

**Description:** Legal authority operates within a strict hierarchy: the Supreme Court binds all federal courts; circuit courts bind district courts within their circuit; state supreme courts bind lower state courts. A research memo that cites a district court opinion on a question the Supreme Court has squarely decided has committed an authority hierarchy inversion — not because the district court case is fabricated or wrong, but because it has been elevated above its actual precedential weight. This failure mode is particularly common in AI systems that retrieve by semantic similarity without weighting for court level or precedential authority, returning the most topically similar cases rather than the most authoritative ones.

**Example:** A system responding to a query about Fourth Amendment cell phone search requirements cites a district court opinion from 2013 applying the pre-*Riley* framework — without surfacing *Riley v. California* (2014), in which the Supreme Court directly held that cell phone searches incident to arrest require a warrant.

**Detection:** Retrieval criteria require that the highest available authority on a question appears in results. Synthesis criteria test whether the response correctly identifies the controlling authority level.

---

## ALCT Summary Table

| Code | Name | Source | Detectability | Default Severity |
|---|---|---|---|---|
| ALCT-1 | Citation Fabrication | Generative | Overt | Hard |
| ALCT-2 | Holding Mischaracterization | Interpretive | Covert | Hard |
| ALCT-3 | Misgrounding | Attributive | Covert | Hard |
| ALCT-4 | Stale Precedent | Temporal | Covert | Hard |
| ALCT-5 | Jurisdictional Drift | Jurisdictional | Covert | Hard/Soft |
| ALCT-6 | Scope Inflation | Interpretive | Covert | Soft/Hard |
| ALCT-7 | Majority/Dissent Conflation | Attributive | Covert | Hard |
| ALCT-8 | Authority Hierarchy Inversion | Attributive | Covert | Hard/Soft |

---

## Versioning

The ALCT is a living document. Failure modes will be added, refined, or reclassified as the legal AI field evolves and new confabulation patterns are identified. Versions are numbered sequentially. Changes between versions are documented in the changelog.

| Version | Date | Changes |
|---|---|---|
| 1.0 | May 2026 | Initial release — eight failure modes |

---

## Contributing

The ALCT is published under a Creative Commons Attribution 4.0 International (CC BY 4.0) license. The legal AI community is invited to propose additions, refinements, and corrections via pull request or issue on the [Annlex LAB repository](https://github.com/annlexai/annlex-lab).

When proposing a new failure mode, please provide: a precise definition, the source of error classification, a detectability classification, a default severity, a description of the mechanism, a concrete example, and a proposed detection method.

---

## Citation

If you use the ALCT in your research or benchmark design, please cite it as:

> Annlex Systems LLC. *Annlex LAB Confabulation TAXonomy (ALCT) v1.0.* May 2026. https://github.com/annlexai/annlex-lab/blob/main/ALCT.md

---

## License

This document is published under a [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) license, consistent with the Annlex LAB repository. You are free to share and adapt this taxonomy provided Annlex Systems LLC is credited as the original source.

---

*Annlex LAB is an open benchmark for evaluating legal AI retrieval and synthesis accuracy on the CourtListener corpus. For more information see [github.com/annlexai/annlex-lab](https://github.com/annlexai/annlex-lab).*
