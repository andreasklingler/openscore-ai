from app.domain.review.ai_solving.resolutions import DoubtfulBar, ToldFact
from app.llm.review.bar_text import told_question_text
from tests.support.sample_scores import score_with_a_short_middle_measure


def test_the_question_names_the_voices_and_shows_the_repeated_bar() -> None:
    score = score_with_a_short_middle_measure()
    fact = ToldFact(statement="The same again.", voice_names=("Soprano",), repeat_offset=1)

    question = told_question_text(
        score=score, bar=DoubtfulBar(measure_index=0, doubts=()), fact=fact
    )

    heading = "## The bar the user says the doubted bar repeats\n"
    repeated_line = question.split(heading)[1].splitlines()[0]
    assert "Selected voices: Soprano" in question
    assert repeated_line.count("quarter") == 3
