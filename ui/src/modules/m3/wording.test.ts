import { describeWording } from '../../test/wording'

// The glob is written out here: the bundler resolves it against this file.
const sources = {
  ...import.meta.glob('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }),
  ...import.meta.glob('../p1/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }),
}

describeWording('Combined data and Process', sources, ['./CombinedData.tsx', './FollowTable.tsx', './words.ts', '../p1/ProcessPage.tsx', '../p1/words.ts'])
