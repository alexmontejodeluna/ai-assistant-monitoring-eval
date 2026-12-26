# When does an AI assistant in production start answering worse, and who notices first?

An assistant that answers from a company's documents can quietly get worse for a dozen reasons: the nightly index rebuild stops
half-way, someone swaps the embedding model, the documents are reloaded with broken accents, a prompt change makes it refuse more, a
cheaper model is wired in to save money, an answer cache starts serving the wrong replies. The answers still *look* fine. By the time a
person notices, hundreds of them have gone out.

This project builds a monitor that watches the assistant's own traces — the question, the passages it retrieved with their scores, the
answer, and the model's token probabilities — turns each answer into a handful of numbers, and raises an alarm when those numbers
drift. It then **measures** the monitor: on a real local assistant (Qwen3.5 on CPU, dense retrieval over Spanish Wikipedia passages),
with **ten faults** provoked on purpose and **four changes that do no harm**, it asks which signal notices, how many bad answers go out
first, and how often it cries wolf.

**[▶ Try the demo](https://alexmontejodeluna.github.io/ai-assistant-monitoring-eval/)** — run a shift on call: read the answers, raise the alarm when you would, and compare yourself with the monitor.

![How many bad answers reach users before each watcher notices](docs/harm_before_alarm.png)

## The two signals, and why you need both

The monitor watches two kinds of signal, calibrated on healthy days alone to **5%** chance of one false alarm in 1,000 answers:

- **Free signals** (eight numbers that cost nothing, because the assistant already computed them): retrieval score, the gap between
  the best and worst passage read, how much of the question is echoed in the passages, refusals, answer length, how much of the answer
  is supported by the passages, the model's confidence, and odd characters. A two-sided CUSUM per signal rings when the drift adds up.
- **Control questions**: 40 questions with known answers, re-asked one in every ten, that ring when two of the last forty fail.

Neither is enough alone, and that is the finding:

| Fault | Free signals catch it | Control questions catch it | Bad answers before the alarm (both) |
|---|---|---|---|
| Wrong embedding model | yes, in 7 answers | yes | **5** |
| Temperature set to 1.5 | yes | yes | **2** |
| Splitter cuts text into scraps | yes, in 20 | yes | **13** |
| Evasive prompt (refuses too much) | yes | yes | **9** |
| Cheaper, weaker model | yes | yes | **6** |
| A third of the index missing | yes | yes | **13** |
| Documents loaded with broken accents | yes, in 109 | yes | **5** |
| **Last year's figures restored** (answers look right, values wrong) | **almost never (7%)** | **yes** | **11** |
| **An answer cache serving look-alike answers** | **no (5%)** | **no** | **55** |

The free signals are a fast tripwire: they catch most faults within a handful to a few dozen answers. But they are **blind to a fault
that leaves the answers looking normal** — restoring last year's figures changes nothing about length, retrieval or confidence, so the
free signals miss it (**7%**) while the control questions catch it every time. Run together, the two catch **every one of the ten
faults**, a healthy assistant rings only **3%** of the time, and the median fault is caught long before a person would notice.

## Much faster than a person reading one answer in twenty

A common safeguard is to have someone skim a sample of answers. On these faults, that person — reading **1 in 20** — lets far more bad
answers through before the error rate alone makes them act:

| Fault | Bad answers before the monitor | Bad answers before a person reading 1 in 20 |
|---|---|---|
| Last year's figures | **11** | 200 |
| Evasive prompt | **9** | 192 |
| A third of the index missing | **13** | 191 |
| Temperature 1.5 | **2** | 143 |
| Wrong embedding model | **5** | 122 |
| Cheaper model | **6** | 111 |

## What it gets wrong (the honest part)

A monitor that only reported its wins would be worthless to a security-minded team, so here is where it fails:

- **The answer cache is a blind spot.** When a cache serves a real, confident, well-grounded answer that belongs to a *different*
  question, almost nothing notices (**5%**), and it does the most damage: a median of **55** bad answers. Catching it needs a signal
  this project does not have — checking that the answer actually matches *this* question, not just that it looks like a good answer.
- **The cheap signals are a tripwire, not an auto-rollback.** They fire on benign changes too: when traffic narrows to a few topics
  (**77%** of runs) or a new prompt simply makes answers longer. They detect *change*, not *harm*. The right deployment is a person
  triaging the alarm, not an automatic rollback.
- **Control questions go stale.** When the company legitimately updates its documents, the control answers are now out of date and the
  monitor cries wolf (a false alarm on every run) until someone refreshes them. That is an operational cost worth stating up front.
- **Some "changes" really are degradations.** When users start typing in a hurry — no accents, typos — correctness drops **13 points**.
  The monitor flags it, which is the right call, but the cause is the users, not a bad release, and the fix is different.

![False alarms on benign changes](docs/false_alarms.png)

## Run it

```bash
pip install -e ".[dev]"                 # the tests use the recorded answers; no model needed

assistwatch fit answers.jsonl -o monitor.json    # calibrate on a period that worked well
assistwatch watch day.jsonl --monitor monitor.json   # read a day of answers; exit 1 if it rang
assistwatch replay "wrong encoder"               # replay a recorded fault and see when it rings
assistwatch serve --monitor results/monitor.json # the HTTP service
```

Reproduce the measurement (hours, needs two `llama-server` instances for the recording; the study itself is pure NumPy):

```bash
assistwatch record    # run the assistant under every release -> results/traces/
assistwatch cases     # turn the traces into numbers -> results/tables.npz
assistwatch study     # measure every watcher -> results/metrics.json
```

## How it is built

| Piece | File |
|---|---|
| The signals, from one answer's trace | `src/assistwatch/signals.py`, `second_model.py` |
| The monitor: a CUSUM per signal, thresholds set jointly to a false-alarm budget | `src/assistwatch/monitor.py` |
| The watched assistant, the faults, and the benign changes | `src/assistwatch/assistant.py`, `incidents.py` |
| Recording answers under every release (resumable) | `src/assistwatch/record.py` |
| The study: thresholds on healthy days, everything else bootstrapped | `src/assistwatch/study.py` |
| HTTP service (keeps only numbers, never the text of an answer), CLI, tests, Docker, CI | `src/assistwatch/service.py`, `cli.py` |

Every bold figure in this README is produced by `assistwatch study` and checked against `results/metrics.json` by `assistwatch report`
in CI, so the prose cannot drift from the measurement. The rules and thresholds were frozen in a commit before any fault was scored.

## Data and licence

MIT, see [LICENSE](LICENSE). The questions and documents are the Spanish split of XQuAD (CC BY-SA 4.0, from Wikipedia); the models
(Qwen3.5, multilingual-e5, mDeBERTa-NLI) are downloaded, not redistributed. The assistant's answers were generated locally for this
study.

— Alejandro Montejo de Luna
