import { describeWording } from '../../test/wording'

// The glob is written out here: the bundler resolves it against this file.
const sources = import.meta.glob('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })

describeWording('the people pages', sources, ['./PeoplePage.tsx', './WhoDoesWhat.tsx', './WhoAmI.tsx', './StepWho.tsx', './words.ts'])
