/*
 * ProjectTables: a saved BMDExpress project as the tables BMDExpress itself would show.
 *
 *     ProjectTables <in.bm2> <category.tsv> <probe.tsv> <out.json>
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

	private static Map<String, Object> table(String group, BMDExpressAnalysisDataSet data)
	{
		Map<String, Object> out = new LinkedHashMap<>();
		out.put("group", group);
		out.put("name", data.getName());
		out.put("header", data.getColumnHeader());
		List<List<Object>> rows = new ArrayList<>();
		for (BMDExpressAnalysisRow row : data.getAnalysisRows())
		{
			List<Object> cells = new ArrayList<>();
			for (Object cell : row.getRow())
				cells.add(plain(cell));
			rows.add(cells);
		}
		out.put("rows", rows);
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

	private static <T extends BMDExpressAnalysisDataSet> void add(List<Map<String, Object>> tables,
			String group, List<T> sets)
	{
		if (sets == null)
			return;
		for (T set : sets)
			tables.add(table(group, set));
	}

	public static void main(String[] args) throws Exception
	{
		if (args.length < 4)
		{
			System.err.println("ProjectTables <in.bm2> <category.tsv> <probe.tsv> <out.json>");
			System.exit(2);
		}
		BMDProject project;
		try (ObjectInputStream in = new ObjectInputStream(
				new BufferedInputStream(new FileInputStream(new File(args[0])), 1024 * 2000)))
		{
			project = (BMDProject) in.readObject();
		}

		List<CategoryAnalysisResults> categories = new ArrayList<>();
		if (project.getbMDResult() != null)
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
		add(tables, "Expression Data", project.getDoseResponseExperiments());
		add(tables, "One-way ANOVA", project.getOneWayANOVAResults());
		add(tables, "Williams Trend Test", project.getWilliamsTrendResults());
		add(tables, "Curve Fit Prefilter", project.getCurveFitPrefilterResults());
		add(tables, "Oriogen", project.getOriogenResults());
		add(tables, "Benchmark Dose Analyses", project.getbMDResult());
		add(tables, "Functional Classifications", categories);

		// the animals and the fitted curves, for the curve viewer
		Map<String, Object> curves = new LinkedHashMap<>();
		List<Float> doses = new ArrayList<>();
		if (project.getbMDResult() != null)
			for (BMDResult bmd : project.getbMDResult())
			{
				DoseResponseExperiment experiment = bmd.getDoseResponseExperiment();
				doses.clear();
				float highest = 0;
				for (Treatment treatment : experiment.getTreatments())
				{
					doses.add(treatment.getDose());
					highest = Math.max(highest, treatment.getDose());
				}
				for (ProbeStatResult probe : bmd.getProbeStatResults())
				{
					Map<String, Object> curve = new LinkedHashMap<>();
					curve.put("responses", probe.getProbeResponse().getResponses());
					// every model that was fitted, and the one taken as best: sampled along a log dose axis,
					// which is how the engine's curve window draws them, with the control at the start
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
					curves.put(probe.getProbeResponse().getProbe().getId(), curve);
				}
			}

		Map<String, Object> out = new LinkedHashMap<>();
		out.put("project", project.getName());
		out.put("tables", tables);
		out.put("doses", new ArrayList<>(doses));
		out.put("curves", curves);
		new ObjectMapper().writeValue(new File(args[3]), out);
	}
}
