# Automotive diagnostic retrieval corpus v1

This synthetic, AI-authored corpus contains 48 Markdown documents and 240
individually written questions: 24 paired English/Arabic topics, five evidence
questions per document, 120 questions per language. It replaces the generic seed
corpus for local chunker experiments. Existing seed results are not comparable;
historical cloud measurements remain available in Git history. Published local
measurements are listed in [the global comparison](../../benchmarks/COMPARISON.md).

Topics cover battery capacity, starting circuits, charging, parked current drain,
misfire, lean mixture, fuel delivery, crank signals, cooling, thermostats, oil
pressure, compression, timing, turbocharging, catalysts, DPF/EGR, hydraulic brakes,
ABS, tires, steering/suspension, transmission, HVAC, diagnostic networks and
hybrid/EV systems. Similar symptoms occur in competing documents, for example
low voltage versus starter faults, misfire versus converter shudder, or airflow
versus refrigerant problems.

Questions ask for interpretation, discriminating tests, limits of code-based
diagnosis, and safety escalation. Arabic questions are written in Arabic and
include familiar workshop vocabulary. The source corpus includes alef variants,
occasional diacritics and tatweel so normalization can be evaluated on original
text. The two language sets cover matching concepts; scores are reported
separately and are not independent samples of different automotive knowledge.

Each gold answer is an exact source paragraph, identified by filename. The runner
validates every span and records a SHA256 fingerprint of corpus and query bytes.
`.gitattributes` disables checkout newline conversion for these measured files so
Windows and Linux use identical bytes and fingerprints.
The existing metric matches source identity plus at least 50% gold-token coverage;
report this threshold and avoid interpreting retrieval recall as answer accuracy.
Larger chunks can benefit from this metric, so compare both same-size strategy
pairs and size sweeps. Questions with multiple evidence requirements, unanswerable
questions, real repair logs and vehicle-specific service-manual evaluation are
future additions; this version does not measure those capabilities.

This is a benchmark draft, not a verified repair manual or manufacturer guidance.
No proprietary service documents or customer repair records were copied. A
qualified mechanic should review technical accuracy and add real diagnostic cases
before this dataset supports deployment decisions. It deliberately avoids universal
pressure/torque specifications and high-voltage repair instructions. Original text
is preserved for display and generation; normalization only changes model input.

[generation.json](generation.json) selects four short-answer samples by ID for
generation. Each language covers a thermostat stuck open and a vacuum leak.
The lists contain accepted phrases based on the corresponding evidence.
The runner fingerprints these references separately from the retrieval corpus.
See [generation scoring](../../README.md#generation-scoring) for normalization,
exact-match accuracy, token overlap and limitations.
