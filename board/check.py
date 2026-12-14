"""Run after JTAG loading the bare metal engine and model into DDR."""
import json, re, subprocess, sys, time
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import run_prompt as r

prompt = sys.argv[1] if len(sys.argv)>1 else '你好'
t = r.load_tokenizer()
ids = r.build_prompt(t,prompt,[])
limit = 32
if not 0<len(ids)<=96 or not all(0<=x<6400 for x in ids):
    sys.exit('Invalid prompt length or token')
pl = '--pl' in sys.argv[2:]
commands = ['if {([read_memory 0xf8006054 32 1] & 7) != 1} {error DDR}',
            'load_image build/board.bin 0x100000 bin',
            'mww 0x010000fc '+str(int(pl)),
            'if {[read_memory 0x100000 32 1] != 0xf10c00c0} {error firmware}',
            'write_memory 0x01000000 32 {0 0 0 0}',
            'write_memory 0x01000100 32 {'+' '.join(map(str,[len(ids),limit,*ids]))+'}',
            'resume 0x100000',
            'for {set j 0} {$j<180} {incr j} {sleep 2000; halt 2000; if {[read_memory 0x01000000 32 1]==0x4d4d0001} {break}; resume}',
            'halt 2000','echo "BOX [read_memory 0x01000000 32 36]"','shutdown']
cmd=['build/jtag/bin/openocd','-s','build/jtag/openocd/scripts','-c','set hold 1','-f','board/probe.cfg']
for c in commands: cmd.extend(['-c',c])
start=time.monotonic()
p=subprocess.run(cmd,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=420)
elapsed=time.monotonic()-start
(root/'build/jtag-run.log').write_text(p.stdout)
print(p.stdout[-950:])
p.check_returncode()
box=[int(v,0) for v in re.search(r'^BOX (.+)$',p.stdout,re.M).group(1).split()]
if box[0]!=0x4d4d0001 or not 1<=box[1]<=limit or box[2]!=len(ids)+box[1]-1:
    sys.exit('Incomplete board run')
actual=box[4:4+box[1]]
if box[3] != (57*box[2] if pl else 0): sys.exit('Unexpected accelerator count')
expected=r.reference_ids(ids,limit,t)
text=t.decode(actual,skip_special_tokens=True)
ok,notes=r.verify(actual,expected,text)
result=dict(prompt=prompt,input_ids=ids,board_ids=actual,reference_ids=expected,reply=text,passed=ok,notes=notes)
result.update(pl_calls=box[3],jtag_seconds=elapsed)
data=json.dumps(result,ensure_ascii=False,indent=2)
print(box[3],elapsed)
(root/'build'/('pl.json' if pl else 'cpu.json')).write_text(data)
(root/'build/board-result.json').write_text(data)
print(text,notes)
sys.exit(0 if ok else 1)
