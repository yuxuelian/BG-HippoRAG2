"""Optional OpenAI-compatible decomposition-only provider. Never receives context/Gold.

No endpoint is inferred from model name; no redirects, automatic retries or
silent model substitution. Provider quota approval belongs to the experiment runner.
"""
import os
from urllib.parse import urlsplit
import httpx
from .qa_rescue import ProtocolError
from .thinking_config import component_generation_body


class QuestionPlanner:
    def __init__(self, model, base_url, api_key_env=None, json_mode='json_object', timeout=120, extra_body=None):
        self.extra_body = component_generation_body(extra_body, 'planner')
        parsed = urlsplit(base_url)
        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.query:
            raise ValueError('Invalid planner base URL; credentials must not be in URL')
        if json_mode not in ('json_object','json_schema'):raise ValueError('Unsupported planner JSON mode')
        if type(timeout) not in (int, float) or timeout <= 0:raise ValueError('Invalid planner timeout')
        self.model = model; self.base_url = base_url.rstrip('/'); self.json_mode = json_mode
        key = os.environ.get(api_key_env) if api_key_env else None
        if api_key_env and not key:raise ValueError(f'Planner credential environment variable not set: {api_key_env}')
        headers = {'Authorization': f'Bearer {key}'} if key else {}
        self.client = httpx.Client(timeout=timeout, follow_redirects=False, headers=headers)

    def __call__(self, messages, schema, budget):
        # Engine passes ONLY question at plan stage; enforce boundary at transport too.
        import json
        from .decomposition_prompt import SYSTEM_PROMPT, decomposition_question
        if messages and messages[0].get('content') == SYSTEM_PROMPT:
            try:decomposition_question(messages)
            except (ValueError, TypeError, KeyError) as error:
                raise ProtocolError('Invalid question-only decomposition template') from error
        else:
            data = json.loads(messages[-1]['content'])
            if not isinstance(data,dict) or set(data) != {'question'}:raise ProtocolError('Planner must only receive original question, not context/history/gold')
        return self.structured(messages, schema, budget, 'decompose')

    def structured(self, messages, schema, budget, purpose):
        """Question/plan-only semantic review; never accepts evidence or Gold."""
        import json
        allowed = {'decompose': {'question'}, 'review': {'question','plan'},
                   'repair': {'question','plan','review'}}
        from .decomposition_prompt import SYSTEM_PROMPT, decomposition_question
        if purpose == 'decompose' and messages[0].get('content') == SYSTEM_PROMPT:
            data = {'question':decomposition_question(messages)}
        else:data = json.loads(messages[-1]['content'])
        if purpose not in allowed or not isinstance(data,dict) or set(data) != allowed[purpose]:
            raise ProtocolError('Invalid planner review boundary')
        response_format = {'type':'json_object'} if self.json_mode=='json_object' else {
            'type':'json_schema','json_schema':{'name':'question_decomposition','strict':True,'schema':schema}}
        transport_messages = [dict(m) for m in messages]
        if self.json_mode == 'json_object':
            transport_messages[-1]['content'] += '\nReturn a JSON object matching this schema exactly: ' + json.dumps(schema)
        body = {'model':self.model,'messages':transport_messages,'temperature':0,'max_tokens':budget,
                **self.extra_body,'response_format':response_format}
        r=self.client.post(self.base_url+'/chat/completions',json=body)
        r.raise_for_status();obj=r.json()
        if len(obj.get('choices',[]))!=1:raise ProtocolError('Planner returned unexpected choices')
        choice=obj['choices'][0];message=choice['message'];text=message.get('content');usage=obj.get('usage',{})
        reasoning=message.get('reasoning_content')
        if not isinstance(text,str) or not text.strip():
            detail=f"finish_reason={choice.get('finish_reason')} reasoning_chars={len(reasoning or '')}"
            raise ProtocolError(f'Planner returned no structured content ({detail}); do not treat reasoning as output')
        meta={k:usage.get(k) for k in ('prompt_tokens','completion_tokens','total_tokens')}
        meta.update({'finish_reason':choice.get('finish_reason'),'model':obj.get('model',self.model),
                     'requested_model':self.model,'endpoint':self.base_url,'response_id':obj.get('id'),
                     'input_token_counter':'provider_usage; no local planner tokenizer configured',
                     'purpose':purpose,'effective_thinking':self.extra_body['enable_thinking'],
                     'reasoning_content':reasoning,'reasoning_tokens':(usage.get('completion_tokens_details') or {}).get('reasoning_tokens')})
        return text,meta

    def close(self):self.client.close()
