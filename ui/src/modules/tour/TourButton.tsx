import { Button } from 'antd'
import { useTour } from './tourContext'

/** The app header's way into the tour. */
export function TourButton() {
  const { begin, running } = useTour()
  return (
    <Button data-tour="tour-button" data-testid="tour-button" onClick={begin} disabled={running}>
      Tour
    </Button>
  )
}
