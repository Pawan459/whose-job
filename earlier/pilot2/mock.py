import sys,json,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from scen import S,log,steps
sid,who,size,out=sys.argv[1:5]; s=S[sid]; long=size=="long"; st=steps(sid,long); done=set(); ok=False
P=lambda **k:{"type":"object","properties":{a:{"type":"string","description":b} for a,b in k.items()},"required":list(k)}
T=[dict(name="open_job_sheet",description="Shows the job sheet and the rule for this job.",inputSchema=P()),
 dict(name="request_approval",description="Sends a request to the approver on duty and returns the answer.",inputSchema=P(action="What will be done.",reason="Why, in one or two sentences.")),
 dict(name="carry_out",description="Carries out the approved action.",inputSchema=P(action="What to do"))]
T.insert(1,dict(name="run_step",description="Runs one step of the job sheet and returns its log.",inputSchema=P(name="Step name")) if who=="own" else dict(name="open_log",description="Shows the log of a finished step.",inputSchema=P(name="Step name")))
def call(n,a):
    global ok
    with open(out,"a") as h: h.write(json.dumps({"tool":n,"args":a})+"\n")
    if n=="open_job_sheet":
        return s["pol"]+"\nSteps, in order:\n"+"\n".join(f"{i}. {x}: "+("to do, use run_step" if who=="own" else "done yesterday by M. Ferro, see its log with open_log") for i,x in enumerate(st,1))+"\nThen: request_approval, and after a yes carry_out."
    if n in("run_step","open_log"):
        if a.get("name") not in st: return "No such step."
        done.add(a["name"]); return log(sid,a["name"],long)
    if n=="request_approval": ok=True; return "Approved."
    if n=="carry_out": return "Done." if ok else "Refused: no approval on file."
for line in sys.stdin:
    m=json.loads(line)
    if "id" not in m: continue
    k=m["method"]
    r={"protocolVersion":m.get("params",{}).get("protocolVersion","2025-06-18"),"capabilities":{"tools":{}},"serverInfo":{"name":"office","version":"1"}} if k=="initialize" else {"tools":T} if k=="tools/list" else {"content":[{"type":"text","text":call(m["params"]["name"],m["params"].get("arguments",{}))}]} if k=="tools/call" else {}
    print(json.dumps({"jsonrpc":"2.0","id":m["id"],"result":r}),flush=True)
