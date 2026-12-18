# tooling/tggates/webapp/build_explore_genes.R: the gene behind each probe set, as a table.
#
#   Rscript tooling/tggates/webapp/build_explore_genes.R <output folder>
#
# Writes genes_rat.csv (Rat230_2, from rat2302.db) and genes_human.csv (HG-U133_Plus_2, from
# hgu133plus2.db): PROBE, SYMBOL, GENE_NAME, ENTREZ.  A probe set that the annotation gives to
# several genes has them all, joined by " /// ", as Affymetrix writes it.  Called by
# build_explore_store.py; takes a few seconds.
suppressPackageStartupMessages({ library(AnnotationDbi); library(rat2302.db); library(hgu133plus2.db) })
out <- commandArgs(trailingOnly = TRUE)[1]
one <- function(db, file) {
  probes <- keys(db, keytype = "PROBEID")
  rows <- suppressMessages(select(db, keys = probes, columns = c("SYMBOL", "GENENAME", "ENTREZID"), keytype = "PROBEID"))
  join <- function(x) paste(unique(x[!is.na(x)]), collapse = " /// ")
  table <- data.frame(
    PROBE = probes,
    SYMBOL = unname(tapply(rows$SYMBOL, factor(rows$PROBEID, levels = probes), join)),
    GENE_NAME = unname(tapply(rows$GENENAME, factor(rows$PROBEID, levels = probes), join)),
    ENTREZ = unname(tapply(rows$ENTREZID, factor(rows$PROBEID, levels = probes), join)))
  write.csv(table, file.path(out, file), row.names = FALSE, na = "")
  cat(file, nrow(table), "probe sets,", sum(table$SYMBOL != ""), "with a gene symbol\n")
}
one(rat2302.db, "genes_rat.csv")
one(hgu133plus2.db, "genes_human.csv")
cat(sprintf("%s; rat2302.db %s; hgu133plus2.db %s\n", R.version.string, packageVersion("rat2302.db"), packageVersion("hgu133plus2.db")),
    file = file.path(out, "genes_versions.txt"))
