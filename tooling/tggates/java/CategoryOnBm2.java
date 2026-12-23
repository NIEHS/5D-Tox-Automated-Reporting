// Runs a DEFINED category analysis on a BMDExpress project that has already been made, without
// repeating the modeling.  BMDExpress's own command line can only run a category analysis as the
// last step of a fresh `analyze`, which would mean doing the benchmark dose work again --- days of
// it for the gene expression.  Its graphical program can open a .bm2 and categorize it, so the
// engine plainly supports it; this does the same thing from a command line, by the same calls.
//
//   java -cp <jar>:<deps>/*:. CategoryOnBm2 <in.bm2> <category.tsv> <probe.tsv> <out.bm2> [out.json]
//
// The category file has three columns (Category ID, Category Name, Category Component) and the
// probe file two (Array Probe, Category Component), each with a header line, as the graphical
// program's own "defined category files" tool writes them.
//
// The filters are those the study director gave for this data: a benchmark dose above the highest
// dose tested is dropped, as is a fit explaining less than 60% of the variation; the
// benchmark-dose-to-lower-bound ratio is NOT used as a filter, and the step function rule is off.
//
// Nothing is overwritten: the project is read, the category results are added to it, and it is
// written to a new file.

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.ObjectInputStream;
import java.io.ObjectOutputStream;
import java.util.ArrayList;
import java.util.List;

import com.sciome.bmdexpress2.commandline.ExportRunner;
import com.sciome.bmdexpress2.mvp.model.BMDProject;
import com.sciome.bmdexpress2.mvp.model.category.CategoryAnalysisResults;
import com.sciome.bmdexpress2.mvp.model.stat.BMDResult;
import com.sciome.bmdexpress2.service.CategoryAnalysisService;
import com.sciome.bmdexpress2.shared.CategoryAnalysisEnum;
import com.sciome.bmdexpress2.util.FileIO;
import com.sciome.bmdexpress2.util.MatrixData;
import com.sciome.bmdexpress2.util.categoryanalysis.CategoryAnalysisParameters;
import com.sciome.bmdexpress2.util.categoryanalysis.defined.DefinedCategoryFileParameters;

public class CategoryOnBm2
{
	private static DefinedCategoryFileParameters fileParameters(String path, int[] columns)
	{
		MatrixData matrix = FileIO.readFileMatrix(null, new File(path));
		if (matrix == null)
			throw new IllegalArgumentException("could not read as a table: " + path);
		matrix.setAllString(true);
		DefinedCategoryFileParameters parameters = new DefinedCategoryFileParameters();
		parameters.setMatrixData(matrix);
		parameters.setFileName(path);
		parameters.setUsedColumns(columns);
		return parameters;
	}

	private static CategoryAnalysisParameters parameters(String categoryFile, String probeFile)
	{
		CategoryAnalysisParameters p = new CategoryAnalysisParameters();
		p.setCategoryFileParameters(fileParameters(categoryFile, new int[] {0, 1, 2}));
		p.setProbeFileParameters(fileParameters(probeFile, new int[] {0, 1}));

		p.setRemoveBMDGreaterHighDose(true);          // a dose above the highest tested is not a result
		p.setRemoveRSquared(true);
		p.setrSquared(0.6);
		p.setRemoveBMDBMDLRatio(false);               // the director asked for this filter to be left out
		p.setRemoveStepFunction(false);
		p.setRemoveStepFunctionWithBMDLower(false);
		p.setRemoveMinGenesInSet(false);              // a category here is one endpoint, not a gene set
		p.setRemoveMaxGenesInSet(false);
		p.setRemovePromiscuousProbes(false);
		p.setIdentifyConflictingProbeSets(false);
		p.setDeduplicateGeneSets(false);
		p.setRemoveAdverseDirection(false);
		p.setRemoveNFoldBelowLowestDose(false);
		p.setRemoveBMDPValueLessCuttoff(false);
		p.setRemoveABSZscore(false);
		p.setRemoveABSModelFC(false);
		p.setRemoveBMDUBMDLRatio(false);
		p.setRemoveBMDUBMDRatio(false);
		p.setUserPValueFilter(false);
		p.setUserAdjustedPValueFilter(false);
		p.setUserFoldChangeFilter(false);
		return p;
	}

	public static void main(String[] args) throws Exception
	{
		if (args.length < 4)
		{
			System.err.println("CategoryOnBm2 <in.bm2> <category.tsv> <probe.tsv> <out.bm2> [out.json]");
			System.exit(2);
		}
		String inBm2 = args[0], categoryFile = args[1], probeFile = args[2], outBm2 = args[3];
		String outJson = args.length > 4 ? args[4] : null;

		BMDProject project;
		try (ObjectInputStream in = new ObjectInputStream(
				new BufferedInputStream(new FileInputStream(new File(inBm2)), 1024 * 2000)))
		{
			project = (BMDProject) in.readObject();
		}

		List<BMDResult> bmdResults = project.getbMDResult();
		if (bmdResults == null || bmdResults.isEmpty())
		{
			System.err.println("no benchmark dose results in " + inBm2);
			System.exit(3);
		}

		CategoryAnalysisParameters p = parameters(categoryFile, probeFile);
		CategoryAnalysisService service = new CategoryAnalysisService();
		List<CategoryAnalysisResults> made = project.getCategoryAnalysisResults();
		if (made == null)
		{
			made = new ArrayList<>();
			project.setCategoryAnalysisResults(made);
		}
		int categories = 0;
		for (BMDResult bmd : bmdResults)
		{
			CategoryAnalysisResults results = service.categoryAnalysis(p, bmd, CategoryAnalysisEnum.DEFINED,
					(what, howFar) -> { });
			if (results == null)
				continue;
			if (results.getName() == null || results.getName().isEmpty())
				results.setName("defined categories: " + bmd.getName());
			made.add(results);
			int n = results.getCategoryAnalsyisResults() == null ? 0
					: results.getCategoryAnalsyisResults().size();
			categories += n;
			System.out.println(bmd.getName() + ": " + n + " categories");
		}

		try (ObjectOutputStream out = new ObjectOutputStream(
				new BufferedOutputStream(new FileOutputStream(new File(outBm2)), 1024 * 2000)))
		{
			out.writeObject(project);
		}
		if (outJson != null)
			new ExportRunner().exportToJson(project, outJson);
		System.out.println("categories in all: " + categories);
	}
}
