/*
 * ProjectTables: a saved BMDExpress project as the tables BMDExpress itself would show.
 *
 *     ProjectTables <in.bm2> <category.tsv | -> <probe.tsv | -> <out directory>
 *     ProjectTables curve <in.bm2> <probe id> <out.json>
 *
 * The first writes meta.json (the analyses: group, name, column headings, notes, how many rows;
 * the doses of the animals) and one table_<n>.json.gz for each analysis, its rows. A project of
 * clinical measurements is a few dozen rows; one of gene expression is tens of thousands, so the
 * rows are kept apart from the headings and read only when an analysis is looked at. The fitted
 * curves go into meta.json where there are few (up to 200 endpoints); for an array they are asked
 * for one probe at a time, by the second form. "-" for the category files runs no category analysis.
 *
 * Every analysis of the project is written with the engine's own column headings and rows
 * (BMDExpressAnalysisDataSet.getColumnHeader and getAnalysisRows: what its data view and its
 * export both use), in the groups of its project tree. The defined category analysis is run in
 * memory first, with the settings of CategoryOnBm2, since the saved projects do not hold it.
 * For each endpoint with a benchmark dose the fitted curve is sampled from the engine's own
 * model (StatResult.getResponseAt), for the curve viewer. Nothing is modeled again and the
 * project file is not written to.
 */
import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.ObjectInputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.GZIPOutputStream;
import java.io.FileOutputStream;
import java.io.OutputStream;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sciome.bmdexpress2.mvp.model.BMDExpressAnalysisDataSet;
import com.sciome.bmdexpress2.mvp.model.BMDExpressAnalysisRow;
import com.sciome.bmdexpress2.mvp.model.BMDProject;
import com.sciome.bmdexpress2.mvp.model.DoseResponseExperiment;
import com.sciome.bmdexpress2.mvp.model.category.CategoryAnalysisResults;
import com.sciome.bmdexpress2.mvp.model.info.AnalysisInfo;
import com.sciome.bmdexpress2.mvp.model.probe.Treatment;
import com.sciome.bmdexpress2.mvp.model.stat.BMDResult;
import com.sciome.bmdexpress2.mvp.model.stat.ProbeStatResult;
import com.sciome.bmdexpress2.mvp.model.stat.StatResult;
import com.sciome.bmdexpress2.service.CategoryAnalysisService;
import com.sciome.bmdexpress2.shared.CategoryAnalysisEnum;

public class ProjectTables
{
	private static Object plain(Object value)
	{
		if (value == null || value instanceof Number || value instanceof Boolean)
			return value;
		return value.toString();
	}

	private static List<List<Object>> rowsOf(BMDExpressAnalysisDataSet data)
	{
		List<List<Object>> rows = new ArrayList<>();
		for (BMDExpressAnalysisRow row : data.getAnalysisRows())
		{
			List<Object> cells = new ArrayList<>();
			for (Object cell : row.getRow())
				cells.add(plain(cell));
			rows.add(cells);
		}
		return rows;
	}

	private static Map<String, Object> table(String group, BMDExpressAnalysisDataSet data)
	{
		Map<String, Object> out = new LinkedHashMap<>();
		out.put("group", group);
		out.put("name", data.getName());
		out.put("header", data.getColumnHeader());
		out.put("rows", data.getAnalysisRows().size());
		List<String> notes = new ArrayList<>();
		try
		{
			for (AnalysisInfo info : data.getAnalysisInfo(false))
				if (info != null && info.getNotes() != null)
					notes.addAll(info.getNotes());
		}
		catch (Exception e)
		{
			// an analysis with no notes is still a table
		}
		out.put("notes", notes);
		return out;
	}

	/* One probe's animals and every model fitted to it, sampled along a log dose axis with the control at the start. */
	private static Map<String, Object> curve(ProbeStatResult probe, float highest)
	{
		Map<String, Object> curve = new LinkedHashMap<>();
		curve.put("responses", probe.getProbeResponse().getResponses());
		List<Map<String, Object>> models = new ArrayList<>();
		List<StatResult> fitted = new ArrayList<>();
		if (probe.getStatResults() != null)
			fitted.addAll(probe.getStatResults());
		StatResult best = probe.getBestStatResult();
		if (best != null && !fitted.contains(best))
			fitted.add(best);
		for (StatResult model : fitted)
		{
			List<Double> x = new ArrayList<>(), y = new ArrayList<>();
			try
			{
				for (int i = 0; i <= 160; i++)
				{
					double dose = i == 0 ? 0 : highest * Math.pow(10, -3.0 + 3.0 * i / 160.0);
					double response = model.getResponseAt(dose);
					if (Double.isNaN(response) || Double.isInfinite(response))
						continue;
					x.add(dose);
					y.add(response);
				}
			}
			catch (Exception e)
			{
				x.clear();
				y.clear();
			}
			Map<String, Object> one = new LinkedHashMap<>();
			one.put("model", model.toString());
			one.put("best", model == best);
			one.put("x", x);
			one.put("y", y);
			models.add(one);
		}
		curve.put("models", models);
		return curve;
	}

	private static float highest(BMDResult bmd)
	{
		float highest = 0;
		for (Treatment treatment : bmd.getDoseResponseExperiment().getTreatments())
			highest = Math.max(highest, treatment.getDose());
		return highest;
	}

	private static <T extends BMDExpressAnalysisDataSet> void add(List<Map<String, Object>> tables, File out,
			String group, List<T> sets) throws Exception
	{
		if (sets == null)
			return;
		for (T set : sets)
		{
			// the headings first: asking for them is what makes a project read from a file fill in its rows
			Map<String, Object> about = table(group, set);
			try (OutputStream rows = new GZIPOutputStream(new FileOutputStream(new File(out, "table_" + tables.size() + ".json.gz"))))
			{
				new ObjectMapper().writeValue(rows, rowsOf(set));
			}
			tables.add(about);
		}
	}

	public static void main(String[] args) throws Exception
	{
		if (args.length < 4)
		{
			System.err.println("ProjectTables <in.bm2> <category.tsv|-> <probe.tsv|-> <out directory>   |   ProjectTables curve <in.bm2> <probe> <out.json>");
			System.exit(2);
		}
		boolean oneCurve = args[0].equals("curve");
		BMDProject project;
		try (ObjectInputStream in = new ObjectInputStream(
				new BufferedInputStream(new FileInputStream(new File(oneCurve ? args[1] : args[0])), 1024 * 2000)))
		{
			project = (BMDProject) in.readObject();
		}

		if (oneCurve)
		{
			Map<String, Object> found = null;
			if (project.getbMDResult() != null)
				for (BMDResult bmd : project.getbMDResult())
					for (ProbeStatResult probe : bmd.getProbeStatResults())
						if (probe.getProbeResponse().getProbe().getId().equals(args[2]))
							found = curve(probe, highest(bmd));
			new ObjectMapper().writeValue(new File(args[3]), found);
			return;
		}

		File out = new File(args[3]);
		out.mkdirs();
		List<CategoryAnalysisResults> categories = new ArrayList<>();
		if (project.getbMDResult() != null && !args[1].equals("-"))
		{
			CategoryAnalysisService service = new CategoryAnalysisService();
			for (BMDResult bmd : project.getbMDResult())
			{
				CategoryAnalysisResults made = service.categoryAnalysis(CategoryOnBm2.parameters(args[1], args[2]),
						bmd, CategoryAnalysisEnum.DEFINED, (what, howFar) -> { });
				if (made == null)
					continue;
				if (made.getName() == null || made.getName().isEmpty())
					made.setName("defined categories: " + bmd.getName());
				categories.add(made);
			}
		}

		// the groups, in the order and by the names of BMDExpress's project tree
		List<Map<String, Object>> tables = new ArrayList<>();
		add(tables, out, "Expression Data", project.getDoseResponseExperiments());
		add(tables, out, "One-way ANOVA", project.getOneWayANOVAResults());
		add(tables, out, "Williams Trend Test", project.getWilliamsTrendResults());
		add(tables, out, "Curve Fit Prefilter", project.getCurveFitPrefilterResults());
		add(tables, out, "Oriogen", project.getOriogenResults());
		add(tables, out, "Benchmark Dose Analyses", project.getbMDResult());
		add(tables, out, "Functional Classifications", categories);

		// the doses of the animals; and the fitted curves where there are few enough to carry
		Map<String, Object> curves = null;
		List<Float> doses = new ArrayList<>();
		if (project.getDoseResponseExperiments() != null && !project.getDoseResponseExperiments().isEmpty())
			for (Treatment treatment : project.getDoseResponseExperiments().get(0).getTreatments())
				doses.add(treatment.getDose());
		int probes = 0;
		if (project.getbMDResult() != null)
			for (BMDResult bmd : project.getbMDResult())
				probes += bmd.getProbeStatResults().size();
		if (probes <= 200 && project.getbMDResult() != null)
		{
			curves = new LinkedHashMap<>();
			for (BMDResult bmd : project.getbMDResult())
				for (ProbeStatResult probe : bmd.getProbeStatResults())
					curves.put(probe.getProbeResponse().getProbe().getId(), curve(probe, highest(bmd)));
		}

		Map<String, Object> meta = new LinkedHashMap<>();
		meta.put("project", project.getName());
		meta.put("tables", tables);
		meta.put("doses", doses);
		meta.put("curves", curves);
		new ObjectMapper().writeValue(new File(out, "meta.json"), meta);
	}
}
