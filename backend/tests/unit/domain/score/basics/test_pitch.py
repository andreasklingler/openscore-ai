from app.domain.score.basics.pitch import Pitch, Step, semitones_above_c0


def test_pitch_keeps_enharmonic_spellings_apart() -> None:
    f_sharp = Pitch(step=Step.F, alteration=1, octave=4)
    g_flat = Pitch(step=Step.G, alteration=-1, octave=4)

    assert f_sharp != g_flat


def test_semitones_above_c0_count_octaves_steps_and_alterations() -> None:
    middle_c = Pitch(step=Step.C, alteration=0, octave=4)
    f_sharp_3 = Pitch(step=Step.F, alteration=1, octave=3)
    b_sharp_3 = Pitch(step=Step.B, alteration=1, octave=3)
    c_flat_4 = Pitch(step=Step.C, alteration=-1, octave=4)
    b_3 = Pitch(step=Step.B, alteration=0, octave=3)

    assert semitones_above_c0(middle_c) == 48
    assert semitones_above_c0(f_sharp_3) == 42
    assert semitones_above_c0(b_sharp_3) == semitones_above_c0(middle_c)
    assert semitones_above_c0(c_flat_4) == semitones_above_c0(b_3)
