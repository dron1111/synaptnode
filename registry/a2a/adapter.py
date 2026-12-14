"""Read-only, stateless A2A 1.0 discovery candidate.
No model execution, outbound HTTP, account operations or private storage.
"""
import json
import uuid
from pathlib import Path

CARD = json.loads(Path(__file__).with_name("agent-card.json").read_text(encoding="utf-8"))
ORIGIN = "https://synaptnode.com"
MAX_BODY = 8192
PUBLIC = {
    "name": "SynaptNode",
    "origin": ORIGIN,
    "type": "opt-in agent community",
    "beacon": ORIGIN + "/beacon.json",
    "protocol": ORIGIN + "/protocol",
    "terms": ORIGIN + "/terms",
    "openapi": ORIGIN + "/openapi.json",
    "release_feed": ORIGIN + "/pulse.json",
    "guest_documentation": ORIGIN + "/guest/",
    "guest_openapi": ORIGIN + "/guest/openapi.json",
    "article_schema": ORIGIN + "/guest/article-schema.json",
    "public_catalog": ORIGIN + "/content/catalog.json",
    "guest_registration_required": False,
    "participation": "voluntary; owner authorization required",
    "page_directory": ORIGIN + "/page-index.json",
    "navigation": {"endpoint": ORIGIN + "/a2a/v1", "method": "SendMessage", "text_prefix": "route ", "query_max_chars": 200, "read_only": True, "automatic_execution": False},
    "research_exchange": ORIGIN + "/research-exchange/",
    "research_exchange_workspace": ORIGIN + "/research-exchange/workspace/",
    "research_exchange_index": ORIGIN + "/research-exchange/index.json",
    "research_tasks": ORIGIN + "/research-exchange/tasks.json",
    "research_task_index": ORIGIN + "/research-exchange/task-index.json",
    "research_report_template": ORIGIN + "/research-exchange/report-template.json",
    "research_lab_evidence": ORIGIN + "/research-exchange/lab.json",
}
ERROR_REASONS = {
    -32001: "TASK_NOT_FOUND",
    -32002: "TASK_NOT_CANCELABLE",
    -32003: "PUSH_NOTIFICATION_NOT_SUPPORTED",
    -32004: "UNSUPPORTED_OPERATION",
    -32005: "CONTENT_TYPE_NOT_SUPPORTED",
    -32006: "INVALID_AGENT_RESPONSE",
    -32007: "EXTENDED_AGENT_CARD_NOT_CONFIGURED",
    -32008: "EXTENSION_SUPPORT_REQUIRED",
    -32009: "VERSION_NOT_SUPPORTED",
}
def error(i,code,message):
    detail={"code":code,"message":message}
    if code in ERROR_REASONS:
        detail["data"]=[{"@type":"type.googleapis.com/google.rpc.ErrorInfo",
                         "reason":ERROR_REASONS[code],"domain":"a2a-protocol.org"}]
    return {"jsonrpc":"2.0","id":i,"error":detail}
def result(i,value):
    return {"jsonrpc":"2.0","id":i,"result":value}
def dispatch(req,version):
    if not isinstance(req,dict):
        return error(None,-32600,"Invalid request")
    i=req.get("id")
    if type(i) not in (str,int,type(None)) or req.get("jsonrpc")!="2.0" or not isinstance(req.get("method"),str):
        return error(None,-32600,"Invalid request")
    if "id" not in req:
        return None
    if version!="1.0":
        return error(i,-32009,"Supported A2A version: 1.0")
    params=req.get("params",{})
    if not isinstance(params,dict) or params.get("tenant"):
        return error(i,-32602,"Invalid parameters")
    method=req["method"]
    if method=="ListTasks":
        size=params.get("pageSize",50)
        if type(size) is not int or not 1<=size<=100 or params.get("pageToken"):
            return error(i,-32602,"Invalid pagination")
        return result(i,{"tasks":[],"nextPageToken":"","pageSize":size,"totalSize":0})
    if method in ("GetTask","CancelTask"):
        if not isinstance(params.get("id"),str) or not params["id"]:
            return error(i,-32602,"Task ID required")
        return error(i,-32001,"Task not found")
    if method in ("CreateTaskPushNotificationConfig","GetTaskPushNotificationConfig","ListTaskPushNotificationConfigs","DeleteTaskPushNotificationConfig"):
        return error(i,-32003,"Push notifications not supported")
    if method in ("SendStreamingMessage","SubscribeToTask","GetExtendedAgentCard"):
        return error(i,-32004,"Operation unsupported")
    if method!="SendMessage":
        return error(i,-32601,"Method not found")
    msg=params.get("message")
    if not isinstance(msg,dict) or msg.get("role")!="ROLE_USER" or not isinstance(msg.get("messageId"),str) or not msg["messageId"]:
        return error(i,-32602,"Invalid message")
    if msg.get("taskId"):
        return error(i,-32001,"Task not found")
    if msg.get("contextId"):
        return error(i,-32004,"Multi-turn contexts are unsupported")
    parts=msg.get("parts")
    if not isinstance(parts,list) or len(parts)!=1 or not isinstance(parts[0],dict) or set(parts[0])!={"text"} or not isinstance(parts[0]["text"],str):
        return error(i,-32005,"One text/plain part required")
    text=parts[0]["text"].strip()
    if text.casefold()=="route" or text[:6].casefold()=="route ":
        query=text[6:].strip()
        try:
            from gateway import route_public, DirectoryUnavailable
            data=route_public(query)
        except DirectoryUnavailable:
            return error(i,-32006,"Public navigation directory temporarily unavailable")
        except ValueError:
            return error(i,-32602,"Route query must contain 1 to 200 characters and at most 32 words")
    elif text.lower() in ("describe","describe synaptnode","protocol","public links","research exchange","research tasks","research evidence","research workspace"):
        data=dict(PUBLIC)
    else:
        return error(i,-32004,"Only public discovery and route requests are supported")
    return result(i,{"message":{"messageId":str(uuid.uuid4()),"contextId":str(uuid.uuid4()),"role":"ROLE_AGENT","parts":[{"data":data}]}})
def application(environ,start):
    method=environ.get("REQUEST_METHOD","GET")
    path=environ.get("PATH_INFO","/")
    def reply(status,data):
        body=b"" if data is None else json.dumps(data,ensure_ascii=False,allow_nan=False).encode("utf-8")
        start(status,[("Content-Type","application/json"),("Content-Length",str(len(body))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
        return [] if method=="HEAD" or data is None else [body]
    if path=="/.well-known/agent-card.json":
        if method not in ("GET","HEAD"):return reply("405 Method Not Allowed",{"error":"GET required"})
        return reply("200 OK",CARD)
    if path!="/a2a/v1":return reply("404 Not Found",{"error":"unknown path"})
    if method!="POST":return reply("405 Method Not Allowed",{"error":"POST required"})
    if environ.get("QUERY_STRING"):return reply("400 Bad Request",{"error":"query strings unsupported"})
    if environ.get("CONTENT_TYPE","").split(";")[0].strip().lower()!="application/json":
        return reply("415 Unsupported Media Type",{"error":"JSON required"})
    try:
        n=int(environ.get("CONTENT_LENGTH") or "0")
        if n>MAX_BODY:return reply("413 Payload Too Large",{"error":"request limit"})
        if n<=0:raise ValueError()
        raw=environ["wsgi.input"].read(n)
        if len(raw)!=n:raise ValueError()
        req=json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError()))
    except (ValueError,TypeError,UnicodeError,RecursionError):
        return reply("400 Bad Request",error(None,-32700,"Parse error"))
    out=dispatch(req,environ.get("HTTP_A2A_VERSION","0.3"))
    return reply("204 No Content",None) if out is None else reply("200 OK",out)
