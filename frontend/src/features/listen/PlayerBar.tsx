import { useContext, useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { CurrentBarScan } from './CurrentBarScan.tsx'
import { namedLines, presentLineKey } from './playbackTones.ts'
import styles from './PlayerBar.module.css'
import { PlayerContext } from './playerContext.ts'

const SPEED_PERCENTS = [50, 60, 70, 80, 90, 100, 110, 125]
const ALL_VOICES = ''

/** The player under the score: play or stop, pick out one voice, change the speed. */
export function PlayerBar() {
  const player = useContext(PlayerContext)
  const [showsScan, setShowsScan] = useState(false)
  if (player === null) {
    return null
  }
  const { playback, choice, isPlaying, playOrStop, changeChoice } = player
  const canPlayOrStop = isPlaying || playback !== undefined
  const lines = playback === undefined ? [] : namedLines(playback)
  const loudLineKey =
    playback === undefined ? null : presentLineKey({ playback, loudLineKey: choice.loudLineKey })

  return (
    <div className={styles.playerBar} role="group" aria-label="Listen" data-keeps-note-box>
      <Button variant="secondary" disabled={!canPlayOrStop} onClick={playOrStop}>
        {isPlaying ? 'Stop' : 'Play'}
      </Button>
      <label>
        Louder{' '}
        <select
          className={styles.select}
          value={loudLineKey ?? ALL_VOICES}
          onChange={(event) => {
            const value = event.target.value
            const pickedLineKey = value === ALL_VOICES ? null : value
            changeChoice({ ...choice, loudLineKey: pickedLineKey })
          }}
        >
          <option value={ALL_VOICES}>All voices alike</option>
          {lines.map((line) => (
            <option key={line.key} value={line.key}>
              {line.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Speed{' '}
        <select
          className={styles.select}
          value={choice.speedPercent}
          onChange={(event) =>
            changeChoice({ ...choice, speedPercent: Number(event.target.value) })
          }
        >
          {SPEED_PERCENTS.map((percent) => (
            <option key={percent} value={percent}>
              {percent} %
            </option>
          ))}
        </select>
      </label>
      <label>
        <input
          type="checkbox"
          checked={showsScan}
          onChange={(event) => setShowsScan(event.target.checked)}
        />{' '}
        Show the scan of the bar
      </label>
      {player.hasFailed && <span className={styles.problem}>The sound could not be loaded.</span>}
      {showsScan && <CurrentBarScan player={player} />}
    </div>
  )
}
