##### Import required packages #####
# standard packages
import argparse
import os
import sys
from shutil import copy2
import shutil
from idmtools.analysis.platform_anaylsis import PlatformAnalysis
from idmtools.core import ItemType
import pandas as pd
# from within analyzers/
sys.path.append(os.path.dirname(__file__))

from analyzer_collection import (
    EventReporterAnalyzer,
    MonthlyPfPRAnalyzer,
    MonthlyIncidenceAnalyzer,
    AnnualPfPRAnalyzer,
    AnnualIncidenceAnalyzer,
    InsetChartAnalyzer,
    EventReporterSummaryAnalyzer,
    NodeDemographicsAnalyzer,
    VectorStatsAnalyzer,
    EIRAnalyzer,
    PCRAnalyzer
)
# from within environment_calibration_common submodule
from pathlib import Path
import sys

analyzers_folder = Path(__file__).resolve().parent

# add environment_calibration_common root (one level up)
environment_calibration_common_folder = analyzers_folder.parent
sys.path.insert(0, str(environment_calibration_common_folder))
from helpers import load_coordinator_df
REPO_ROOT = Path(__file__).resolve().parent.parent
# go up one level to github directory
sim_dir = REPO_ROOT.parent / "environment_calibration"/"simulations"
sys.path.append(str(sim_dir))
import manifest


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", dest="site", type=str, required=True)
    parser.add_argument("--expid", dest="expid", type=str, required=True)

    return parser.parse_args()


def analyze_experiment(platform, expid, wdir):
    output = "output"
    #os.makedirs(wdir, exist_ok=True)
    coord_df = load_coordinator_df()
    sim_start_year = int(coord_df.at['simulation_start_year','value'])
    sim_years = int(coord_df.at['simulation_years','value'])
    sweep_variables = ['Run_Number', 'Sample_ID']
    # EIR analyzer
    analyzers = [
        EIRAnalyzer,
    ]
    analyzers_args = [{"sweep_variables": sweep_variables, "working_dir":output, "start_day":min(0,(sim_years-10)*365), "end_day": sim_years*365, "channels":["Daily EIR"]}
                      ]
    download_filenames = [f"{output}/InsetChart_EIR.csv"]
    if coord_df.at['prevalence_comparison','value']:
        prevalence_df = pd.read_csv(os.path.join(manifest.base_reference_filepath,
                                                    coord_df.at['prevalence_comparison_reference','value']))
        if(coord_df.at['prevalence_comparison_diagnostic','value']=="PCR"):
            prevalence_start = int(prevalence_df['year'].min()) - sim_start_year
            prevalence_end = int(prevalence_df['year'].max()) - sim_start_year
            analyzers.append(PCRAnalyzer)
            analyzers_args.append({"sweep_variables":sweep_variables,
                                                "working_dir":output,
                                                "start_day":prevalence_start*365,
                                                "end_day":365+prevalence_end*365,
                                                "channels": ["PCR Parasite Prevalence"]})
            download_filenames.append(f"{output}/InsetChart_PCR.csv")
        if coord_df.at['prevalence_comparison_diagnostic','value']=="Microscopy":
            prevalence_start = int(prevalence_df['year'].min())
            prevalence_end = int(prevalence_df['year'].max())
            if coord_df.at['prevalence_comparison_frequency','value']=="monthly":
                print(f"Prevalence: {prevalence_start} to {prevalence_end}")
                analyzers.append(MonthlyPfPRAnalyzer)
                analyzers_args.append({"sweep_variables":sweep_variables,
                                                     "working_dir":output,
                                                     "start_year":prevalence_start,
                                                     "end_year":prevalence_end})
                download_filenames.append(f"{output}/PfPR_monthly.csv")
            if coord_df.at['prevalence_comparison_frequency','value']=="annual":
                analyzers.append(AnnualPfPRAnalyzer)
                analyzers_args.append({"sweep_variables":sweep_variables,
                                                    "working_dir":output,
                                                    "start_year":prevalence_start,
                                                    "end_year":prevalence_end})
                download_filenames.append(f"{output}/PfPR_annual.csv")
    # Don't change these - used for fitting #
    if coord_df.at['incidence_comparison','value']:
        incidence_df = pd.read_csv(os.path.join(manifest.base_reference_filepath,
                                                    coord_df.at['incidence_comparison_reference','value']))
        incidence_start = int(incidence_df['year'].min())
        incidence_end = int(incidence_df['year'].max())
        if(coord_df.at['incidence_comparison_frequency','value']=="monthly"):
            print("pass")
            analyzers.append(MonthlyIncidenceAnalyzer)
            analyzers_args.append({"sweep_variables":sweep_variables, "working_dir":output, "start_year":incidence_start, "end_year":incidence_end+1})
            download_filenames.append(f"{output}/ClinicalIncidence_monthly.csv")
        if(coord_df.at['incidence_comparison_frequency','value']=="annual"):
            analyzers.append(AnnualIncidenceAnalyzer)
            analyzers_args.append({"sweep_variables":sweep_variables, "working_dir":output, "start_year":incidence_start, "end_year":incidence_end+1})
            download_filenames.append(f"{output}/ClinicalIncidence_annual.csv")
    wi_name = f"ssmt_analysis_{manifest.SITE}"
    analysis = PlatformAnalysis(platform=platform,
                                experiment_ids=[expid],
                                analyzers=analyzers,
                                analyzers_args= analyzers_args,
                                analysis_name=wi_name,
                                extra_args=dict(partial_analyze_ok=True))
    analysis.analyze()
    wi = analysis.get_work_item()
    #wi = platform.get_item("c48190af-f888-f011-9f19-b88303912b51", ItemType.WORKFLOW_ITEM)
    # wi = platform.get_item("f3e00bd4-5d64-f011-9f17-b88303912b51", item_type=ItemType.WORKFLOW_ITEM)  #calculon
    # wi = platform.get_item("561b6ae1-868a-f011-9313-f0921c167864",
    #                         item_type=ItemType.WORKFLOW_ITEM)  # slurmstage
    # remove any existing output from previous runs before downloading
    shutil.rmtree(Path(wdir), ignore_errors=True)
    # download the output files from workitem to local wdir dir
    platform.get_files_by_id(wi.id, ItemType.WORKFLOW_ITEM, download_filenames, wdir)

    src = Path(wdir)/wi.id/output
    for f in src.glob("*"):  # or src.rglob("*") if you want nested files too
        if f.is_file():
            shutil.move(str(f), str(Path(wdir) / f.name))

    # (optional) remove the empty tree
    shutil.rmtree(Path(wdir)/wi.id, ignore_errors=True)

if __name__ == "__main__":
    
    from idmtools.core.platform_factory import Platform
    import manifest
    args = parse_args()
    platform = Platform(manifest.platform_name)
    outdir = args.site
    analyze_experiment(platform,
                       "71b57bc4-f188-f011-9f19-b88303912b51",
                       "output")
