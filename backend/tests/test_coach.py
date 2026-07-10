from app.services.coach import looks_like_question, should_coach_for_speaker


def test_looks_like_question():
    assert looks_like_question("What is your pricing for enterprise?")
    assert looks_like_question("how does the integration work")
    assert not looks_like_question("ok")
    assert not looks_like_question("Thanks for joining today.")


def test_should_coach_for_speaker():
    assert should_coach_for_speaker(1, self_speakers={0}, coach_all=False)
    assert not should_coach_for_speaker(0, self_speakers={0}, coach_all=False)
    assert should_coach_for_speaker(0, self_speakers={0}, coach_all=True)
    assert should_coach_for_speaker(2, self_speakers=set(), coach_all=False)
