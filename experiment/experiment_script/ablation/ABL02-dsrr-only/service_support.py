"""Start only run-owned lazy SEF if port is free; never stop unrelated services."""
import subprocess,time
import requests

def ensure_sef(owner,checkpoint):
 try:
  r=requests.get('http://127.0.0.1:12003/status',timeout=5)
  r.raise_for_status();s=r.json()
  if s.get('checkpoint')!=str(checkpoint):raise ValueError('Different SEF owns port12003')
  return
 except requests.ConnectionError:pass
 memory=subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).splitlines()
 if len(memory)<2 or int(memory[1])<1600:raise RuntimeError('Insufficient GPU1 headroom for one SEF service')
 log=owner/'logs/sef-service.log';log.parent.mkdir(parents=True,exist_ok=True)
 with log.open('a') as f:
  p=subprocess.Popen(['/home/kaibo/miniconda3/envs/flagembedding/bin/python',str(owner/'scripts/sef_service.py'),'--checkpoint',str(checkpoint),'--device','cuda:1','--batch-size','10','--batch-wait-ms','100','--idle-unload-seconds','3600'],stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 (owner/'logs/sef-service.pid').write_text(str(p.pid))
 for _ in range(30):
  try:
   r=requests.get('http://127.0.0.1:12003/status',timeout=3)
   if r.status_code==200 and r.json().get('checkpoint')==str(checkpoint):return
  except requests.ConnectionError:pass
  if p.poll()is not None:raise RuntimeError('SEF service exited; inspect log')
  time.sleep(1)
 raise RuntimeError('SEF startup timeout')
