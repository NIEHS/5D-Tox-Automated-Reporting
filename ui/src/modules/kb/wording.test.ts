import { describeWording } from '../../test/wording'

// The glob is written out here: the bundler resolves it against this file.
const sources = import.meta.glob('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })

describeWording('Crawl queries and the knowledge bases', sources, ['./QueryPage.tsx', './words.ts', './queries.ts', './CrawlPage.tsx', './common.tsx', './KnowledgeBasePage.tsx', './KbPapers.tsx', './browseWords.ts', './charts.tsx', './KbClaims.tsx', './KbValue.tsx', './KbGrid.tsx', './KbGoMap.tsx', './address.ts', './PaperDrawer.tsx'])
