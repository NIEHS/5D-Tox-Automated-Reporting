/** The words of the "Ask" panel. */

export const ASK_BUTTON = 'Ask'
export const ASK_TITLE = 'Ask about this study'
export const ASK_WHAT =
  'A language model answers from this study alone: it looks things up in the study’s tables, the report’s sections and the knowledge base, and cites what it found. Its answer is a reading, not a result: nothing it says changes the study or the report.'
export const ASK_NO_STUDY = 'Open a study to ask about it.'
export const ASK_PLACEHOLDER = 'For example: which organ weights changed, and at what dose?'
export const ASK_QUESTION = 'The question'
export const ASK_SEND = 'Ask'
export const ASK_NEW = 'New conversation'
export const ASK_DELETE = 'Delete this conversation'
export const ASK_EMPTY = 'Nothing has been asked in this conversation yet.'
export const ASK_SOURCES = 'What the answer cites'
export const ASK_UNRESOLVED = 'The answer cites something no lookup returned. That part has no source behind it.'
export const ASK_CONVERSATIONS = 'Conversations'

/** What the model is doing, from the name of the lookup it asked for. */
export const TOOL_SAY: Record<string, string> = {
  list_tables: 'Looking at which tables the study has',
  run_sql: 'Querying the study’s data',
  list_report_sections: 'Looking at the report’s sections',
  read_report_section: 'Reading a section of the report',
  kb_gene_evidence: 'Looking genes up in the knowledge base',
  kb_papers_for_genes: 'Looking for papers on genes in the knowledge base',
  kb_pathway_genes: 'Looking a pathway up in the knowledge base',
}
