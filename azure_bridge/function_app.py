import logging
import os

import azure.functions as func

import bridge_core

app = func.FunctionApp()


@app.route(route="ado-webhook", auth_level=func.AuthLevel.FUNCTION,
           methods=["POST"])
def ado_webhook(req: func.HttpRequest) -> func.HttpResponse:
    expected = os.environ.get("ADO_SHARED_SECRET")
    if not expected:
        logging.error("ADO_SHARED_SECRET is not configured")
    if not bridge_core.validate_ado_secret(req.headers.get("X-ADO-Secret"), expected):
        return func.HttpResponse("unauthorized", status_code=401)

    try:
        token = bridge_core.get_databricks_token(
            os.environ["DATABRICKS_HOST"],
            os.environ["DATABRICKS_CLIENT_ID"],
            os.environ["DATABRICKS_CLIENT_SECRET"],
        )
    except Exception:
        logging.exception("databricks token mint failed")
        return func.HttpResponse("token error", status_code=502)

    try:
        status, text = bridge_core.forward_to_app(
            os.environ["APP_WEBHOOK_URL"], token,
            os.environ["REVIEW_SECRET"], req.get_body(),
        )
    except Exception:
        logging.exception("forward to app failed")
        return func.HttpResponse("upstream error", status_code=502)

    if status >= 400:
        logging.warning("app webhook returned status %s", status)
    return func.HttpResponse(text, status_code=status, mimetype="application/json")
