import pytest

from round2 import wording
from round2.wording import CYRILLIC, LATIN, WORD, repair


def test_repair_latin_look_alikes():
    fixed, changes = repair("Чиcло медицинских cеcтер на 100000 населения")
    assert fixed == "Число медицинских сестер на 100000 населения"
    assert len(changes) == 2


def test_repair_lost_first_letter():
    fixed, changes = repair("Ронхит, эмфизема и астма")
    assert fixed.startswith("Бронхит") and changes


def test_latin_words_stay():
    assert repair("% детей, иммунизированных против гепатита B") == ("% детей, иммунизированных против гепатита B", [])


def test_unrepairable_word_raises():
    with pytest.raises(ValueError):
        repair("Числоq")


INDICATOR = {"code": "HFA_494", "title": "Physicians per 100 000", "unit": "health professionals per 100 000 population",
             "by_sex": False}  # fmt: skip
NAMES = {"indicators": {"HFA_494": {"name": "Число врачей на 100000 населения", "unit": "медицинских работников"}}}


def test_common_questions():
    en = wording.common_question(INDICATOR, "Kyrgyzstan", 2010)
    assert '"Physicians per 100 000" for Kyrgyzstan in 2010' in en and wording.CLOSEST[0] in en
    ru = wording.common_question_ru(INDICATOR, NAMES, "KGZ", 2010)
    assert "«Число врачей на 100000 населения» в Кыргызстане в 2010 году" in ru
    assert not any(CYRILLIC.search(w) and LATIN.search(w) for w in WORD.findall(ru))


def test_both_sexes_named_when_title_says_by_sex():
    item = {**INDICATOR, "title": "Something, by sex"}
    assert "both sexes together" in wording.common_question(item, "Kazakhstan", 2010)


def test_lookup_questions():
    en = wording.lookup_question("I21", "Spain", 2019, 0, "60-64")
    assert en.endswith("in Spain in 2019 (males and females together) at ages 60-64?")
    ru = wording.lookup_question_ru("I21", "TJK", 2019, 2, None)
    assert "в Таджикистане в 2019 году среди женщин?" in ru
    for text in (en, ru):
        assert "–" not in text and "—" not in text
