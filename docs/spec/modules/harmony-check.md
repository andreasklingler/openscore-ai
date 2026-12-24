# Harmony check

[Back to the spec](../README.md) · Next step: AI solving (package 134)

Finds notes that are legal notation but unlikely next to the other parts. It
runs without any AI call, on the sounding (concert) pitch. Its findings are
**not** review cases: they choose what the AI looks at, so a false suspect
costs a little money and no time of the user.

| Finding | A note is reported when |
|---|---|
| `outside_chord` | the sounding notes make no triad or seventh chord, but would without it |
| `doubling_differs` | two voice lines of a bar share three or more note starts and differ in one (octaves count as equal); both notes are reported |
| `outside_key` | it is not in the key and no other voice line has it in that bar |
| `unusual_leap` | it is reached by 10 or 11 semitones, or by more than an octave |
| `augmented_interval` | it is reached by an augmented second, fourth or fifth |
| `sticks_out` | it lies a third or more above (or below) both the note before and the note after it, a note one step nearer would be a step from one of them, and that note fits the chord of at least two other sounding pitches |
| `figure_differs` | two bars of one voice line have the same rhythm and at least four notes, and differ in one note by a step; the bar whose notes occur less often holds the suspect, with a tie both |

How `outside_chord` picks the note:

- Two notes a semitone apart with nothing else sounding are a clash, not an
  incomplete seventh chord.
- Where removing a note can leave a chord with no semitone in it, only such
  notes are suspects (a triad is likelier than a major seventh chord).
- Of the suspects, the pitches the fewest voices hold are reported.

Not reported as `outside_chord`: passing and neighbour notes (by step in and
out) and a prepared or held note that moves on by step. When one note of a
moment is explained this way, nothing of that moment is reported.

Left out: instrument parts whose transposition is unknown, and voices that do
not fill their bar, because their notes cannot be placed in time.

Code: [`domain/review/harmony/`](../../../backend/app/domain/review/harmony).
