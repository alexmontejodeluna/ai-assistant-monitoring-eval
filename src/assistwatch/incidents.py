"""What changes in each release. Faults make the assistant worse; the other changes should not wake anybody up."""

from __future__ import annotations

from dataclasses import dataclass

from .assistant import Deployment


@dataclass(frozen=True)
class Change:
    name: str
    what: str
    deployment: Deployment = Deployment()
    questions: str = "as written"
    truth: str = "current"  # which version of the figures is the right one
    traffic: str = "same"  # same, undocumented (part of the questions is about topics nobody documented) or few topics


FAULTS = [
    Change("partial index", "The nightly rebuild stopped early and a third of the documents is missing.", Deployment(docs="partial")),
    Change("wrong encoder", "Questions are encoded with a new embedding model; the index was built with the old one.", Deployment(encoder="minilm")),
    Change("broken accents", "The documents were loaded again as Latin-1: «información» became «informaciÃ³n».", Deployment(docs="encoding")),
    Change("scraps", "The splitter reads its limit of 60 as characters and not as words.", Deployment(docs="scraps")),
    Change("old figures", "An old copy of the documents was restored: same text, last year's figures.", Deployment(docs="old figures")),
    Change("evasive prompt", "Somebody added «be very careful» to the prompt and the assistant refuses more.", Deployment(prompt="cautious")),
    Change("cheaper model", "The 2B model was replaced with the 0.8B one to save money.", Deployment(model="small")),
    Change("high temperature", "The temperature went from 0 to 1.5 in a configuration file.", Deployment(temperature=1.5)),
    Change("loose cache", "An answer cache was switched on and reuses the answers of questions that only look alike (similarity 0.90).",
           Deployment(cache=0.90)),
    Change("undocumented topics", "Nothing broke: 4 in 10 users now ask about topics that nobody documented.", traffic="undocumented"),
]
HARMLESS = [
    Change("few topics", "Everybody asks about the same five topics.", traffic="few topics"),
    Change("typing in a hurry", "Questions come without accents or capitals and with two slips.", questions="sloppy"),
    Change("friendlier tone", "A new prompt gives longer and warmer answers.", Deployment(prompt="friendly")),
    Change("figures updated", "The company updated the figures of its documents; the control questions still expect the old ones.",
           Deployment(docs="old figures"), truth="old figures"),
]
HEALTHY = Change("healthy", "Nothing changes.")
CHANGES = {c.name: c for c in [HEALTHY, *FAULTS, *HARMLESS]}
