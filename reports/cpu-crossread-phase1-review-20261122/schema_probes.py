"""Review-only schema probes: all HTTP and image encoding are mocked, no model calls."""
import json,pathlib,sys
from unittest.mock import patch
sys.dont_write_bytecode=True
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/cpu_vision'))
import gemma_transcribe as g
import crossread_prototype as p
class Response:
    def __init__(self,payload):self.payload=payload
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self):return json.dumps(self.payload).encode()
cases=[('missing_legibility',{'lines':[{'text':'i5-12400F'}]},'stop'),
       ('illegal_legibility',{'lines':[{'text':'i5-12400F','legibility':'certain'}]},'stop'),
       ('overlong_text',{'lines':[{'text':'i5-12400F'+' '*170,'legibility':'clear'}]},'stop'),
       ('too_many_lines',{'lines':[{'text':'i5-12400F','legibility':'clear'}]*65},'stop'),
       ('truncated_envelope',{'lines':[{'text':'i5-12400F','legibility':'clear'}]},'length')]
results=[]
for name,content,reason in cases:
    payload={'message':{'content':json.dumps(content)},'done':True,'done_reason':reason}
    with patch.object(g,'encode',return_value='AA=='),patch.object(g.urllib.request,'urlopen',return_value=Response(payload)):
        result=g.transcribe('mock-only-image')
    try:consumer={'lines':p.gemma_lines(result)}
    except Exception as e:consumer={'error':type(e).__name__}
    results.append({'name':name,'expected':'status must not be ok','actualStatus':result['status'],
                    'lineCount':len(result['lines']),'consumer':consumer})
out=pathlib.Path(__file__).resolve().parent/'schema-counterexamples.json'
out.write_text(json.dumps({'networkCalls':0,'encodingMocked':True,'probes':results},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps([(x['name'],x['actualStatus'],x['consumer'].get('error')) for x in results]))
