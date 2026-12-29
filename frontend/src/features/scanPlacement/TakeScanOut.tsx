import { userErrorMessage } from '../../api/apiRequestError.ts'
import type { ScanOfJob } from '../../api/partSheets.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import styles from './ScanPlacement.module.css'
import { useTakeScanOut } from './useScanPlacement.ts'

type TakeScanOutProps = {
  scan: ScanOfJob
  fileName: string
}

/** Take an added scan out of the score again. */
export function TakeScanOut({ scan, fileName }: TakeScanOutProps) {
  const takeOut = useTakeScanOut(scan)

  return (
    <div className={styles.placement}>
      <div>
        <Button
          variant="secondary"
          aria-label={`Take ${fileName} out of the score`}
          disabled={takeOut.isPending}
          onClick={() => takeOut.mutate()}
        >
          Take out of the score
        </Button>
      </div>
      {takeOut.error !== null && (
        <Notice tone="error" role="alert">
          {userErrorMessage(takeOut.error)}
        </Notice>
      )}
    </div>
  )
}
