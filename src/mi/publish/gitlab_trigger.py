"""Notify GitLab Pages only after the Hadoop batch marker is committed."""

import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configuration():
    url = os.getenv("MI_GITLAB_TRIGGER_URL", "").strip()
    ref = os.getenv("MI_GITLAB_REF", "").strip()
    token = os.getenv("MI_GITLAB_TRIGGER_TOKEN", "").strip()
    if not any((url, ref, token)):
        return None
    target = urlsplit(url)
    if (not ref or not token or target.scheme != "https" or not target.hostname
            or target.username is not None or target.query or target.fragment
            or not re.fullmatch(r"/api/v4/projects/[0-9]+/trigger/pipeline", target.path)):
        raise ValueError("Set MI_GITLAB_TRIGGER_URL to the HTTPS project trigger endpoint and provide "
                         "MI_GITLAB_REF and MI_GITLAB_TRIGGER_TOKEN")
    return url, ref, token


def trigger(config, batch_id):
    url, ref, token = config
    body = urlencode({"token": token, "ref": ref, "variables[MI_PAGES_BATCH_ID]": batch_id})
    request = Request(url, data=body.encode("ascii"), method="POST",
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=30) as response:
            pipeline_id = json.load(response)["id"]
            if type(pipeline_id) is not int:
                raise ValueError("invalid GitLab pipeline id")
    except HTTPError as exc:
        raise RuntimeError(f"Hadoop batch {batch_id} is committed; GitLab trigger returned HTTP {exc.code}. "
                           "Retry the same Hadoop publication after checking GitLab configuration.") from None
    except (URLError, TimeoutError, ValueError, KeyError, TypeError):
        raise RuntimeError(f"Hadoop batch {batch_id} is committed; GitLab trigger could not be confirmed. "
                           "Check GitLab before retrying the same Hadoop publication.") from None
    return pipeline_id
