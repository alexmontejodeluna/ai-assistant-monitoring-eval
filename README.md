# When does an AI assistant in production start answering worse, and who notices first?

Work in progress. The rules below were fixed in this commit, before looking at any answer of the live questions or of the faults.

- **Signals** (`src/assistwatch/signals.py`): eight numbers per answer that cost nothing and three that need a second model.
- **Alarms** (`src/assistwatch/monitor.py`): two-sided CUSUM per signal; thresholds calibrated with 400 reference answers for a 5% chance of one false alarm in 1,000 answers, counting all signals.
- **Control questions**: 40, one for every ten answers to users; alarm with two failures in the last 40.
- **Comparison**: a person who reads one answer in twenty.
- **Faults and harmless changes** (`src/assistwatch/incidents.py`): ten and four.
