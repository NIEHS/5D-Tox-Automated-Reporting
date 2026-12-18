#!/usr/bin/env Rscript
# tooling/tggates/normalize_cel.R — one Open TG-GATEs zip of CEL files, normalized.
#
# A zip holds the arrays of one test in one organ (one compound; all its dose
# levels and time points; about 48 arrays in vivo, 24 in vitro). The arrays of a
# zip are normalized together, so the values of one test are comparable across
# its dose groups and time points; values of different zips are not normalized
# against each other.
#
#   Rscript normalize_cel.R --zip <file.zip> --out <dir> [--method rma|gcrma] [--scratch <dir>]
#
# Writes into <dir>:
#   <zip name>.<method>.tsv.gz   probe sets down, arrays (barcodes) across, log2
#   <zip name>.arrays.tsv        one line per array: barcode, chip, scan date
# A zip whose table is already there is left alone (the run can be started again).
suppressPackageStartupMessages({ library(optparse); library(affy); library(data.table) })

opt <- parse_args(OptionParser(option_list = list(
  make_option("--zip"), make_option("--out"),
  make_option("--method", default = "rma"),
  make_option("--scratch", default = tempdir()))))
stopifnot(!is.null(opt$zip), !is.null(opt$out), opt$method %in% c("rma", "gcrma"))

name <- sub("[.]zip$", "", basename(opt$zip))
dir.create(opt$out, recursive = TRUE, showWarnings = FALSE)
target <- file.path(opt$out, paste0(name, ".", opt$method, ".tsv.gz"))
if (file.exists(target)) { cat("there already:", name, "\n"); quit(status = 0) }

# the CEL files are unpacked into a folder of their own, removed afterwards
work <- tempfile("cel-", tmpdir = opt$scratch)
dir.create(work, recursive = TRUE)
run <- function() {
listed <- unzip(opt$zip, list = TRUE)$Name
cels <- listed[grepl("[.]cel$", listed, ignore.case = TRUE)]
stopifnot(length(cels) > 0)
unzip(opt$zip, files = cels, exdir = work, junkpaths = TRUE)
files <- sort(list.files(work, pattern = "[.]cel$", ignore.case = TRUE, full.names = TRUE))
barcodes <- sub("[.]cel$", "", basename(files), ignore.case = TRUE)

batch <- ReadAffy(filenames = files)
if (opt$method == "gcrma") {
  suppressPackageStartupMessages(library(gcrma))
  eset <- gcrma(batch, verbose = FALSE)
} else {
  eset <- rma(batch, verbose = FALSE)
}
values <- exprs(eset)
colnames(values) <- barcodes

# when each array was scanned: what a batch effect would be looked for by
scanned <- vapply(files, function(f) {
  d <- tryCatch(affyio::read.celfile.header(f, info = "full")$ScanDate, error = function(e) NA_character_)
  if (is.null(d) || length(d) == 0) NA_character_ else as.character(d)[1]
}, character(1))
fwrite(data.table(barcode = barcodes, chip = cdfName(batch), scan_date = scanned,
                  method = opt$method, r = R.version.string,
                  affy = as.character(packageVersion("affy"))),
       file.path(opt$out, paste0(name, ".arrays.tsv")), sep = "\t")

table <- data.table(probe_set = rownames(values), round(values, 4))
part <- paste0(target, ".part")
fwrite(table, part, sep = "\t", compress = "gzip")
file.rename(part, target)
cat("done:", name, nrow(values), "probe sets,", ncol(values), "arrays\n")
}
status <- tryCatch({ run(); 0 }, error = function(e) { cat("FAILED:", name, conditionMessage(e), "\n"); 1 })
unlink(work, recursive = TRUE)
quit(status = status)
