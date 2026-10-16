"""Synthetic preflight for query compiler only; no task gold or real samples."""
import json
from pathlib import Path
from run_path import OWNER,QA,proposal_payload,post,atomic
from slot_order import validate_slots

def main():
    questions=['Where was the mentor of fictional athlete Luma born?','What year was the book written by the founder of fictional town Meru published?']
    for i,q in enumerate(questions):
        body=post(OWNER/'synthetic-plan'/f'{i}.json',QA+'/chat/completions',proposal_payload(q))
        assert body['choices'][0]['finish_reason']=='stop'
        plan=json.loads(body['choices'][0]['message']['content']);reason=validate_slots(plan)
        atomic(OWNER/'synthetic-plan'/f'{i}-validation.json',{'question':q,'plan':plan,'reason':reason})
        if reason!='valid_plan':raise ValueError('Synthetic query compilation failed')
        print(q,plan,flush=True)
if __name__=='__main__':main()
