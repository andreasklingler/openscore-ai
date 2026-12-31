import type {
  InstrumentKey,
  LyricsLanguage,
  ReadingChoiceRequest,
  SurveyResponse,
  SurveyStaffResponse,
} from '../../api/readingChoice.ts'
import { KEYS_OF_INSTRUMENT, type PerformerKind, VOICE_LABELS } from './performerKinds.ts'
import { INSTRUMENT_LABELS } from '../../lib/instrumentLabels.ts'

/** A staff holds one performer, or two that share it. */
export const MAXIMUM_PERFORMERS = 2

export type PerformerFields = {
  name: string
  performerKind: PerformerKind
  /** The key of a transposing instrument, as the sheet names it. */
  instrumentKey?: InstrumentKey | null
  /** The numbered name the form gave; a name the user typed differs from it. */
  numberedName?: string
}

export type StaffFields = {
  staffNumber: number
  printedLabel: string | null
  performers: PerformerFields[]
  isJoined: boolean
  isSkipped: boolean
  /** One player reads it with the staff above, as one part: a piano or organ. */
  isJoinedToStaffAbove: boolean
}

export type ChoiceForm = {
  title: string
  composer: string
  dateText: string
  hasLyrics: boolean
  lyricsLanguage: LyricsLanguage | null
  staves: StaffFields[]
}

type SurveyPerformer = SurveyStaffResponse['performers'][number]

/** One player plays everything on their staff, also where the survey lists the instrument twice. */
const SINGLE_PLAYER_INSTRUMENTS = new Set<string>([
  'guitar',
  'piano',
  'harpsichord',
  'organ',
  'harp',
  'harmonium',
  'celesta',
  'accordion',
])

function withoutRepeatedPlayer(performers: SurveyPerformer[]): SurveyPerformer[] {
  const [upper, lower] = performers
  const isOnePlayer =
    upper?.instrument != null &&
    upper.instrument === lower?.instrument &&
    SINGLE_PLAYER_INSTRUMENTS.has(upper.instrument)
  return isOnePlayer ? [upper] : performers
}

function performerKindOfSurvey(performer: SurveyPerformer): PerformerKind {
  if (performer.voice_type !== null) {
    return { kind: 'voice', voiceType: performer.voice_type }
  }
  if (performer.instrument !== null) {
    return { kind: 'instrument', instrument: performer.instrument }
  }
  return { kind: 'none' }
}

/** The name a performer of this kind starts with, or null when the kind says nothing. */
export function defaultNameOfKind(performerKind: PerformerKind): string | null {
  if (performerKind.kind === 'voice') {
    return VOICE_LABELS[performerKind.voiceType]
  }
  if (performerKind.kind === 'instrument' && performerKind.instrument !== 'other') {
    return INSTRUMENT_LABELS[performerKind.instrument]
  }
  return null
}

type KindChange = {
  performer: PerformerFields
  performerKind: PerformerKind
}

/** Whether the user has not typed a name of their own: it is blank or still the default. */
function hasDefaultName({ name, performerKind }: PerformerFields): boolean {
  if (name.trim() === '' || /^Part \d+$/.test(name)) {
    return true
  }
  const defaultName = defaultNameOfKind(performerKind)
  return defaultName !== null && name.replace(/ \d+$/, '') === defaultName
}

/** The performer as another kind; a default name follows the kind, a typed one stays. */
export function performerWithKind({ performer, performerKind }: KindChange): PerformerFields {
  const defaultName = defaultNameOfKind(performerKind)
  const takesDefault = defaultName !== null && hasDefaultName(performer)
  return { name: takesDefault ? defaultName : performer.name, performerKind }
}

/** The surveyed key, if the screen offers it for this instrument: what is sent is what shows. */
function offeredKey({ instrument, instrument_key }: SurveyPerformer): InstrumentKey | null {
  const keys = instrument === null ? undefined : KEYS_OF_INSTRUMENT[instrument]
  return keys?.find((key) => key === instrument_key) ?? null
}

/** Two players of one instrument, such as two horns, start as one part. */
function areOneInstrument([upper, lower]: SurveyPerformer[]): boolean {
  const instrument = upper?.instrument
  return instrument != null && instrument !== 'other' && instrument === lower?.instrument
}

function staffFieldsOfSurvey(staff: SurveyStaffResponse): StaffFields {
  const surveyedPerformers = withoutRepeatedPlayer(staff.performers)
  const performers = surveyedPerformers.map((performer) => {
    const performerKind = performerKindOfSurvey(performer)
    const printedName = staff.printed_label?.slice(0, MAXIMUM_NAME_LENGTH)
    const name = defaultNameOfKind(performerKind) ?? printedName ?? `Part ${staff.staff_number}`
    return { name, performerKind, instrumentKey: offeredKey(performer) }
  })
  return {
    staffNumber: staff.staff_number,
    printedLabel: staff.printed_label,
    performers,
    isJoined: areOneInstrument(surveyedPerformers),
    isSkipped: false,
    isJoinedToStaffAbove: staff.is_joined_to_staff_above,
  }
}

/** A staff that is left out, or belongs to the part of the staff above, names no part. */
function namesNoPart({ isSkipped, isJoinedToStaffAbove }: StaffFields): boolean {
  return isSkipped || isJoinedToStaffAbove
}

/** Tell parts of one name apart, as the score does: `Soprano 1`, `Soprano 2`. */
function numberRepeatedNames(staves: StaffFields[]): StaffFields[] {
  const names = staves
    .filter((staff) => !namesNoPart(staff))
    .flatMap((staff) => staff.performers.map((performer) => performer.name))
  const takenCounts = new Map<string, number>()
  return staves.map((staff) => ({
    ...staff,
    performers: staff.performers.map((performer) => {
      if (namesNoPart(staff)) {
        return performer
      }
      const isRepeated = names.indexOf(performer.name) !== names.lastIndexOf(performer.name)
      if (!isRepeated) {
        return performer
      }
      const number = (takenCounts.get(performer.name) ?? 0) + 1
      takenCounts.set(performer.name, number)
      const numberedName = `${performer.name} ${number}`
      return { ...performer, name: numberedName, numberedName }
    }),
  }))
}

// The limits of the confirm request.
export const MAXIMUM_NAME_LENGTH = 100
export const MAXIMUM_TEXT_LENGTH = 300

function textFieldOf(value: string | null): string {
  return (value ?? '').slice(0, MAXIMUM_TEXT_LENGTH)
}

/** A default name without its number, so that it can be numbered anew. */
function withoutNumber(performer: PerformerFields): PerformerFields {
  if (performer.name !== performer.numberedName) {
    return performer
  }
  return { ...performer, name: performer.name.replace(/ \d+$/, '') }
}

type StaffChange = {
  staves: StaffFields[]
  changed: StaffFields
}

/** The staves with one changed. Joining or leaving out a staff numbers the default names anew. */
export function stavesWithChange({ staves, changed }: StaffChange): StaffFields[] {
  const changedStaves = staves.map((staff) =>
    staff.staffNumber === changed.staffNumber ? changed : staff,
  )
  const isRenumbered = staves.some(
    (staff) =>
      staff.staffNumber === changed.staffNumber && namesNoPart(staff) !== namesNoPart(changed),
  )
  if (!isRenumbered) {
    return changedStaves
  }
  return numberRepeatedNames(
    changedStaves.map((staff) => ({
      ...staff,
      performers: staff.performers.map(withoutNumber),
    })),
  )
}

/** The form as the survey pre-fills it. */
export function formFromSurvey(survey: SurveyResponse): ChoiceForm {
  return {
    title: textFieldOf(survey.title),
    composer: textFieldOf(survey.composer),
    dateText: textFieldOf(survey.date_text),
    hasLyrics: survey.has_lyrics,
    lyricsLanguage: survey.lyrics_language,
    staves: numberRepeatedNames(survey.staves.map(staffFieldsOfSurvey)),
  }
}

/** Why the form cannot be sent yet, or null when it can. */
export function formProblem(form: ChoiceForm): string | null {
  const keptStaves = form.staves.filter((staff) => !staff.isSkipped)
  if (keptStaves.length === 0) {
    return 'Keep at least one staff.'
  }
  const hasSharedJoin = form.staves.some((staff, index) => {
    const above = form.staves[index - 1]
    return (
      !staff.isSkipped &&
      staff.isJoinedToStaffAbove &&
      above !== undefined &&
      Math.max(above.performers.length, staff.performers.length) > 1
    )
  })
  if (hasSharedJoin) {
    return 'A staff with two parts cannot be one instrument with another staff.'
  }
  const hasBlankName = keptStaves.some((staff) =>
    staff.performers.some((performer) => performer.name.trim() === ''),
  )
  return hasBlankName ? 'Every part needs a name.' : null
}

function performerRequest({ name, performerKind, instrumentKey }: PerformerFields) {
  return {
    // A skipped staff is left out, so its name only has to be there.
    name: name.trim() === '' ? 'Skipped' : name,
    voice_type: performerKind.kind === 'voice' ? performerKind.voiceType : null,
    instrument: performerKind.kind === 'instrument' ? performerKind.instrument : null,
    instrument_key: performerKind.kind === 'instrument' ? (instrumentKey ?? null) : null,
  }
}

export function requestFromForm(form: ChoiceForm): ReadingChoiceRequest {
  return {
    title: form.title,
    composer: form.composer,
    date_text: form.dateText,
    lyrics_language: form.lyricsLanguage,
    // Two parts chosen alike, such as two horns, are numbered.
    staves: numberRepeatedNames(form.staves).map((staff) => ({
      staff_number: staff.staffNumber,
      performers: staff.performers.map(performerRequest),
      sharing: staff.performers.length < MAXIMUM_PERFORMERS || !staff.isJoined ? null : 'joint',
      is_skipped: staff.isSkipped,
      is_joined_to_staff_above: !staff.isSkipped && staff.isJoinedToStaffAbove,
    })),
  }
}
