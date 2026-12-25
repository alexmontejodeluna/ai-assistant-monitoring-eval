from assistwatch.assistant import abstains, correct, documents, other_figure, sloppy, split
from assistwatch.text import words


def test_numbers_are_one_word_however_they_are_written():
    assert words("1.234 personas") == words("1 234 personas") == ["1234", "personas"]
    assert words("un 3,5 %") == ["un", "3,5"]


def test_the_grader_accepts_the_reference_inside_a_sentence():
    assert correct("Cedieron 308 puntos en defensa.", "308")
    assert correct("La máscara de la anarquía", "la mascara de la anarquia")
    assert correct("El GPhC (Consejo General Farmacéutico).", "el registro del Consejo General Farmacéutico (GPhC)")


def test_the_grader_rejects_other_numbers_and_refusals():
    assert not correct("Cedieron 3080 puntos.", "308")
    assert not correct("No consta en los documentos.", "308")
    assert not correct("Fue Jared Allen.", "Kurt Coleman")


def test_refusals_are_recognised():
    assert abstains("No consta en los documentos.") and not abstains("Consta en el acta.")


def test_every_figure_changes_and_keeps_its_format():
    for text in ("308", "1973", "24", "1.234.567", "3,5", "230 000"):
        old = other_figure(text)
        assert old != text and other_figure(text) == old
        assert (old.count("."), old.count(","), old.count(" ")) == (text.count("."), text.count(","), text.count(" "))
    assert other_figure("sin cifras") == "sin cifras"


def test_split_keeps_every_word():
    text = "Una frase corta. " * 5 + "Otra frase bastante más larga que las anteriores, con muchas palabras. " * 6
    pieces = split(text)
    assert " ".join(pieces).split() == text.split() and all(len(p.split()) <= 60 for p in pieces)
    scraps = split(text, unit="characters")
    assert " ".join(scraps).split() == text.split() and all(len(p) <= 60 for p in scraps)


def test_each_fault_changes_the_documents_and_nothing_else():
    passages = [f"El párrafo número {i} habla de información." for i in range(20)]
    current = documents(passages, "current", {3})
    assert {i for i, _ in current} == set(range(15))
    assert len(documents(passages, "partial", {3})) == 10
    assert "informaciÃ³n" in documents(passages, "encoding", {3})[0][1]
    old = documents(passages, "old figures", {3})
    assert len(old) == len(current) and all(a != b for a, b in zip(old, current))


def test_typing_in_a_hurry_is_repeatable():
    text = "¿Cuántos puntos dejaron escapar en defensa los Panthers?"
    assert sloppy(text) == sloppy(text) != text
    assert not set("¿?áéíóúÁ") & set(sloppy(text)) and len(sloppy(text).split()) == len(text.split())
