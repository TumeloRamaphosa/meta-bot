"""Worker CLI for existing agent runtimes. Does not launch commands or models."""
import argparse
import json
import os
import sys
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def call(base, token, path, body):
    parts=urlsplit(base)
    if parts.username or parts.password or parts.query or parts.fragment or not parts.hostname:
        raise ValueError("invalid endpoint")
    if parts.scheme!="https" and not (parts.scheme=="http" and parts.hostname in ("localhost","127.0.0.1","::1")):
        raise ValueError("remote endpoints require HTTPS")
    if not token: raise ValueError("METABOT_AGENT_TOKEN is required")
    req=Request(base.rstrip("/")+path, data=json.dumps(body).encode(),
                headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    with build_opener(NoRedirect()).open(req,timeout=15) as response:
        return json.load(response)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default=os.environ.get("METABOT_URL","http://127.0.0.1:7720"))
    sub=p.add_subparsers(dest="cmd",required=True)
    claim=sub.add_parser("claim"); claim.add_argument("--seconds",type=int,default=300)
    for name in ("renew","submit","fail"):
        x=sub.add_parser(name); x.add_argument("id"); x.add_argument("--lease",required=True)
        if name=="renew": x.add_argument("--seconds",type=int,default=300)
        else: x.add_argument("--result",required=True); x.add_argument("--evidence",required=True)
    a=p.parse_args()
    try:
        if a.cmd=="claim": path,body="/v1/claim",{"lease_seconds":a.seconds}
        else:
            path="/v1/task"; body={"id":a.id,"lease":a.lease,"action":a.cmd}
            if a.cmd=="renew": body["lease_seconds"]=a.seconds
            else: body.update(result=a.result,evidence=a.evidence)
        print(json.dumps(call(a.url,os.environ.get("METABOT_AGENT_TOKEN"),path,body),indent=2))
    except (ValueError,HTTPError,URLError,TimeoutError) as e:
        print(f"worker error: {e}",file=sys.stderr); sys.exit(1)
if __name__=="__main__": main()
