/** The words of the pages that look at a knowledge base; what the numbers mean is the backend's. */

export const KB_TITLE = 'Knowledge base'
export const TAB_OVERVIEW = 'What it holds'
export const TAB_PAPERS = 'Its papers'
export const TAB_COMPARE = 'Compare with another'
export const LOOK = 'Look at what it holds'

export const NOTICE_TITLE = 'To notice'
export const BY_SOURCE_TITLE = 'Papers by crawl of the query'
export const BY_SOURCE_WHY = 'Each crawl of the query, in the order they were run. A name opens that crawl’s papers.'
export const BY_YEAR_TITLE = 'Papers by year'
export const RELEVANCE_TITLE = 'Relevance scores of the papers kept'
export const THRESHOLD = 'threshold'
export const NUMBERS = 'The numbers'
export const EVIDENCE_TITLE = 'Agreement between the papers'
export const EVIDENCE_WHY = 'How many values the consensus counted at each level of agreement.'
export const fieldTitle = (field: string) => `Values of “${field}” read out of the papers`

export const SEARCH = 'Words in the title, the venue, the DOI or a claim'
export const CRAWL = 'Crawl'
export const ANY_CRAWL = 'Any crawl'
export const FIELD = 'A value read out of the paper'
export const FIELD_PICK = 'Field'
export const VALUE = 'Value'
export const YEAR_FROM = 'From year'
export const YEAR_TO = 'To year'
export const CLAIMS = 'Claims'
export const CLAIMS_ANY = 'With or without claims'
export const CLAIMS_WITH = 'With claims'
export const CLAIMS_WITHOUT = 'Without claims'
export const SEEDS_ONLY = 'Seed papers only'
export const CLEAR = 'Clear the filters'
export const notIn = (other: string) => `Only the papers that ${other} does not hold are listed.`
export const SHOW_ALL = 'List all the papers'
export const SEED = 'Seed'
export const REVIEW = 'Review'
export const UNTITLED = '(no title on record)'

export const PAPER_TITLE = 'Paper'
export const ABSTRACT = 'Abstract'
export const NO_ABSTRACT = 'No abstract is on record.'
export const PAPER_CLAIMS = 'Claims read out of it'
export const PAPER_VALUES = 'Values read out of it'
export const CITES = 'It cites'
export const CITED_BY = 'It is cited by'
export const OPEN_DOI = 'Open the paper by its DOI'
export const NO_DOI = 'No DOI is on record.'

export const COMPARE_WITH = 'Compare with'
export const COMPARE_PICK = 'Choose a knowledge base'
export const NO_OTHERS = 'There is no other finished knowledge base to compare with.'
export const COMPARE_WHY =
  'What another knowledge base holds that this one does not, and what it lacks. Worth reading before a knowledge base is made the default: every report that names none reads the default.'
export const IN_BOTH = 'In both'
export const onlyIn = (name: string) => `Only in ${name}`
export const SEE_PAPERS = 'List these papers'
export const COMPARE_SOURCES = 'Papers by crawl, side by side'
export const COMPARE_FIELDS = 'Values read out of the papers'
export const COMPARE_EVIDENCE = 'Agreement that changed'
export const COMPARE_EVIDENCE_WHY = 'Values whose level of agreement is not the same in the two, with examples.'
export const COMPARE_TABLES = 'Rows per table'
export const COMPARE_QUERY = 'How the two query texts differ'
export const NONE = 'None.'

export const TAB_CLAIMS = 'Its claims'
export const TAB_VALUE = 'A value'
export const VALUE_WHY = 'A value opens its page.'
export const CLAIM_SEARCH = 'Words in a claim'
export const CLAIM = 'Claim'
export const CLAIMS_OF = (field: string, value: string) => `Only the claims of the papers that “${value}” (${field}) was read out of are listed.`
export const ALL_CLAIMS = 'List all the claims'
export const LIST_PAPERS = 'List its papers'
export const LIST_CLAIMS = 'List the claims of its papers'
export const VALUE_SOURCES = 'Its papers by crawl of the query'
export const VALUE_YEARS = 'Its papers by year'
export const CONSENSUS = 'In the consensus'
export const GROUPED_BY = 'Counted with:'
export const GO_TERMS = 'GO terms'
export const PATHWAYS = 'Pathways'
export const MORE = (n: number) => `and ${n.toLocaleString('en-US')} more`
export const OPEN_VALUE = 'Open the page of this value'

export const gridTab = (rows: string, cols: string) => `${rows.charAt(0).toUpperCase()}${rows.slice(1)} by ${cols}`
export const GRID_ROWS = 'Rows shown'
export const GRID_LEVELS = 'Keep the rows whose level of agreement is'
export const GRID_SORTED = (col: string) => `Rows in the order of the column “${col}”.`
export const GRID_UNSORTED = 'Rows in the order of the papers each was read out of, in all.'
export const GRID_SORT_ALL = 'Order by all papers'
export const GRID_SORT_BY = (col: string) => `Order the rows by ${col}`
export const GRID_SCALE = 'Papers in a cell'
export const GRID_ALL = 'In all'
export const GRID_NONE = 'No row fits.'
export const alsoHas = (field: string, value: string) => `Only the papers that “${value}” (${field}) was also read out of are listed.`
export const DROP_ALSO = 'Drop this second value'

export const TAB_GO = 'GO term map'
export const GO_FIND = 'Words in a term'
export const GO_CLUSTER = 'Cluster'
export const GO_ANY_CLUSTER = 'No cluster marked'
export const GO_SCALE = 'Genes of a term that the papers name'
export const GO_MARKED = (n: number, why: string) => `${n.toLocaleString('en-US')} ${n === 1 ? 'term is' : 'terms are'} marked: ${why}. The rest are faint.`
export const GO_MARKED_NONE = (why: string) => `No term is marked: ${why}.`
export const GO_UNMARK = 'Mark nothing'
export const GO_WHY_GENE = (gene: string) => `the terms ${gene} is annotated to`
export const GO_WHY_CLUSTER = (c: number) => `the terms of cluster ${c}`
export const GO_WHY_WORDS = (w: string) => `the terms with “${w}” in their name`
export const GO_MARKED_LIST = 'The marked terms'
export const GO_CLUSTERS = 'The clusters'
export const GO_CLUSTERS_WHY = 'Each cluster by the terms of it the papers name the most genes of. A number on the map is a cluster’s.'
export const GO_PICK = 'Choose a dot, or a term from a list, to see the genes of it the papers name.'
export const GO_TERM_GENES = 'Its genes that the papers name'
export const GO_TERM_NEARBY = 'Other terms of its cluster'
export const GO_NO_GENES = 'The papers name none of its genes.'
export const GO_ON_MAP = 'Mark its GO terms on the map'
export const GO_HOVER_NONE = 'Point at a dot to read its term.'
