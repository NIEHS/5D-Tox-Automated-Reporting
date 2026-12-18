#!/usr/bin/env Rscript
# tooling/tggates/catreg_run.R — one categorical regression with EPA's CatReg 3.1.0.7,
# without its Windows program.
#
# CatReg's statistics are R scripts; the Windows program only writes a list of
# settings and sources catreg.R. This does the same: it builds that list, then
# sources EPA's script, unchanged. (Checked 2026-12-18 against the example the
# CatReg user guide prints: the same deviance, coefficients and extra risk
# concentrations to the last printed digit, under R 4.2.2.)
#
#   Rscript catreg_run.R --input <file.csv> --code <folder of CatReg's R scripts>
#           --time <name of the time column, or none> --times "3,6,9,24" --sevs <highest severity level>
#           [--zero-background N] [--dose-scale log|linear] [--time-scale log|linear]
#           [--link logit] [--bmr 0.1] [--confidence 95] [--scratch <dir>]
#
# The input has the columns Dose, <time>, SevLo, SevHi, Nsub, Incid (one line per
# treatment group and severity level). Written beside it: <file>.otx (CatReg's
# report) and <file>_summary.csv (the same as a table). CatReg's own messages go
# to <file>.log; a run that stops says why on the last line of this script's output.
suppressPackageStartupMessages(library(optparse))
opt <- parse_args(OptionParser(option_list = list(
  make_option("--input"), make_option("--code"), make_option("--time"), make_option("--times"),
  make_option("--sevs", type = "integer"),
  make_option("--zero-background", default = "N"), make_option("--dose-scale", default = "log"),
  make_option("--time-scale", default = "log"), make_option("--link", default = "logit"),
  make_option("--bmr", type = "double", default = 0.1), make_option("--confidence", type = "double", default = 95),
  make_option("--scratch", default = tempdir()))))
stopifnot(!is.null(opt$input), !is.null(opt$code), !is.null(opt$time), !is.null(opt$sevs))

input <- normalizePath(opt$input)
stem <- sub("[.]csv$", "", input)
# CatReg sets its working directory to its code and names its scripts in other
# letter case than their files have: a copy of its own for each run, with both
work <- tempfile("catreg-", tmpdir = opt$scratch)
dir.create(work, recursive = TRUE)
for (f in list.files(opt$code, pattern = "[.]R$", full.names = TRUE)) {
  file.copy(f, file.path(work, basename(f)))
}
for (alias in list(c("Winstall.R", "winstall.R"), c("Winplot.R", "winplot.R"), c("Util.R", "util.R"), c("logconc.R", "Logconc.R"))) {
  if (!file.exists(file.path(work, alias[2]))) file.copy(file.path(work, alias[1]), file.path(work, alias[2]))
}

xVars <- list(
  required = c(conc = "Dose", time = opt$time, loscore = "SevLo", hiscore = "SevHi", incid = "Incid", nsub = "Nsub"),
  info = list(workDir = work, InputFile = input, outputFile = paste0(stem, ".otx"),
              Date = format(Sys.Date()), LinkFunction = opt$link, ModelForm = "cumulative odds model",
              ZeroBackResponse = opt[["zero-background"]], WorstCaseAnalysis = "n", Risks = "extra risk",
              Bmr = opt$bmr, ConfidenceLevel = opt$confidence,
              Dose = if (opt[["dose-scale"]] == "log") "C" else "", Time = if (opt$time != "none" && opt[["time-scale"]] == "log") "T" else "",
              sevs = opt$sevs, sevsLevel = seq_len(opt$sevs),
              duration = if (opt$time == "none") 1 else as.numeric(strsplit(opt$times, ",")[[1]]),
              clusterCnt = 0, interceptCnt = 0, doseCnt = 0, timeCnt = 0, filterCnt = 0,
              mappedTime = opt$time != "none", mappedSevHi = TRUE,
              conc = "Dose", time = opt$time, loscore = "SevLo", hiscore = "SevHi", incid = "Incid", nsub = "Nsub"),
  Cluster = NULL, Filter = list(selected = NULL), Strata = list(intercept = NULL, dose = NULL, time = NULL))

setwd(work)
log <- file(paste0(stem, ".log"), open = "wt")
sink(log); sink(log, type = "message")
status <- tryCatch({ source("catreg.R"); "ok" }, error = function(e) paste("stopped:", conditionMessage(e)))
while (sink.number() > 0) sink()
sink(type = "message"); close(log)
setwd(tempdir()); unlink(work, recursive = TRUE)
cat(basename(stem), "|", gsub("\\s+", " ", status), "\n")
