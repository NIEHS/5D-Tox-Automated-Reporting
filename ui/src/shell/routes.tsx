import type { RouteObject } from 'react-router'
import { AppFrame } from './AppFrame'
import { ModulePage } from './ModulePage'
import { Landing } from '../modules/home'
import { CrawlPage, KnowledgeBasePage, QueryPage } from '../modules/kb'
import { NewStudy, StudiesList, StudyPage } from '../modules/m1'
import { AdminPage, PeoplePage, WhoDoesWhat } from '../modules/people'
import { HowIndex, HowPage } from '../modules/tour'
import { NotFound } from './NotFound'
import { StudyFrame } from './StudyFrame'

/**
 * The app's routes, under the /app base (MODULES.md §5):
 *   /                        the first page: where to go, where the studies stand
 *   /studies                 the studies (M1, S1)
 *   /studies/new             a new study (M1, S2)
 *   /studies/:id             a study's page (M1, S3; its workflow panels are the shell's)
 *   /studies/:id/:module     a module's page (placeholders until each is built)
 *   /crawl-queries           the crawl queries and the knowledge bases made from them
 *   /crawl-queries/:name     one crawl query: its text, a crawl of it, its knowledge bases
 *   /knowledge-bases/:name   one finished knowledge base: what it holds, its papers, a comparison
 *   /how, /how/:topic        how the software accomplishes each step, in plain words (the tour links here)
 * A module replaces its placeholder by adding its page to modulePages.ts,
 * through the orchestrator.
 */
export const routes: RouteObject[] = [
  {
    element: <AppFrame />,
    children: [
      { index: true, element: <Landing /> },
      { path: 'studies', element: <StudiesList /> },
      { path: 'studies/new', element: <NewStudy /> },
      {
        path: 'studies/:id',
        element: <StudyFrame />,
        children: [
          { index: true, element: <StudyPage /> },
          // who is assigned each step and who did what (ADR-0044)
          { path: 'people', element: <WhoDoesWhat /> },
          { path: ':module', element: <ModulePage /> },
        ],
      },
      { path: 'crawl-queries', element: <CrawlPage /> },
      { path: 'crawl-queries/:name', element: <QueryPage /> },
      { path: 'knowledge-bases/:name', element: <KnowledgeBasePage /> },
      { path: 'people', element: <PeoplePage /> },
      // the page that manages the people: a name corrected, set aside, removed
      { path: 'admin', element: <AdminPage /> },
      { path: 'how', element: <HowIndex /> },
      { path: 'how/:topic', element: <HowPage /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
