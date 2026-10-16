"""Explicit configuration normalization for per-component reasoning settings.

Thinking is configuration-controlled: each component reads its own setting and
that setting is sent as-is. This module never overrides an explicit value; it only
normalizes the two request forms to agree and rejects contradictory input.
"""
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


def component_generation_body(extra_body=None, component='model'):
    """Return the setting to send. Never forces an explicit true to false."""
    body = effective_thinking(extra_body)
    if not isinstance(component, str) or not component:
        raise ValueError('component must be a non-empty string')
    return body
