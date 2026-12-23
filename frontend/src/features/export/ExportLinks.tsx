import type { ExportFormat } from '../../api/apiClient.ts'
import { exportFileUrl } from '../../api/export.ts'
import { ButtonLink } from '../../components/ButtonLink.tsx'
import styles from './ExportLinks.module.css'

const EXPORT_LINK_LABELS: Readonly<Record<ExportFormat, string>> = {
  musicxml: 'Download MusicXML',
  midi: 'Download MIDI',
  pdf: 'Download PDF',
}

const EXPORT_FORMATS_IN_LINK_ORDER: readonly ExportFormat[] = ['musicxml', 'midi', 'pdf']

type ExportLinksProps = {
  jobId: string
}

/** Download links for a job that is read, one per file format, shown as secondary buttons. */
export function ExportLinks({ jobId }: ExportLinksProps) {
  return (
    <ul className={styles.links} aria-label="Downloads">
      {EXPORT_FORMATS_IN_LINK_ORDER.map((exportFormat) => (
        <li key={exportFormat}>
          <ButtonLink variant="secondary" href={exportFileUrl({ jobId, exportFormat })} download>
            {EXPORT_LINK_LABELS[exportFormat]}
          </ButtonLink>
        </li>
      ))}
    </ul>
  )
}
