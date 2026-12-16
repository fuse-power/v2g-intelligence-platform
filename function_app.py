import logging

import azure.functions as func

from src.ingestion.pipeline import run_ingestion_pipeline


app = func.FunctionApp()


@app.timer_trigger(
    schedule="%INGESTION_SCHEDULE%",
    arg_name="timer",
    run_on_startup=False,
    use_monitor=True,
)
def scheduled_ingestion(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logging.warning("The scheduled ingestion timer is past due.")

    result = run_ingestion_pipeline()
    logging.info(
        "Ingestion completed: %d RSS, %d PDF, and %d HTML versions added.",
        result.rss_versions_added,
        result.pdf_versions_added,
        result.html_versions_added,
    )
