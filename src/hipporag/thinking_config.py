"""Explicit configuration normalization and project reasoning policy guard."""
from copy import deepcopy


def effective_thinking(extra_body=None):
    body = deepcopy(extra_body or {})
    if not isinstance(body, dict):
        raise ValueError('Model extra_body must be a dictionary')
    template = body.get('chat_template_kwargs', {})
    if not isinstance(template, dict):
        raise ValueError('chat_template_kwargs must be a dictionary')
    direct = body.get('enable_thinking')
    nested = template.get('enable_thinking')
    for value in (direct, nested):
        if value is not None and type(value) is not bool:
            raise ValueError('Thinking setting must be boolean')
    if direct is not None and nested is not None and direct != nested:
        raise ValueError('Contradictory thinking flags')
    value = direct if direct is not None else nested if nested is not None else False
    body['enable_thinking'] = value
    body['chat_template_kwargs'] = {**template, 'enable_thinking': value}
    return body


def permitted_generation_body(extra_body=None, component='model'):
    body = effective_thinking(extra_body)
    if body['enable_thinking']:
        raise ValueError(f'{component}: configured thinking=true is prohibited by project runtime policy; configuration was not silently overridden')
    return body
