"""Offline paired analysis; consumes existing scores, never judges or regenerates."""
import argparse,json,random,statistics
from pathlib import Path
from common import atomic,OUTPUT

def compare(left,right):
 assert set(left)==set(right) and left
 ids=sorted(left);delta=[float(right[k])-float(left[k]) for k in ids];r=random.Random(42);n=len(ids)
 samples=sorted(sum(delta[r.randrange(n)] for _ in range(n))/n for _ in range(10000))
 return {'n':n,'baseline':statistics.mean(left.values()),'candidate':statistics.mean(right.values()),'delta':statistics.mean(delta),'wins':sum(x>0 for x in delta),'ties':sum(x==0 for x in delta),'losses':sum(x<0 for x in delta),'bootstrap_95_ci':[samples[249],samples[9749]],'seed':42,'bootstrap_samples':10000}
def main():
 p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--name',required=True);a=p.parse_args()
 left=json.loads(a.baseline.read_text());right=json.loads(a.candidate.read_text())
 # Input is id->semantic score after common Gold-conflict exclusions.
 out=OUTPUT/'analysis'/a.name/'paired.json';out.resolve().relative_to(OUTPUT.resolve());assert not out.exists();atomic(out,compare(left,right));print(out)
if __name__=='__main__':main()
