"""Conservative final-answer extraction for prompts already ending in Answer:.

A response may repeat Answer: or directly complete the prefixed prompt (e.g. No).
Never reinterpret a truncated response or reasoning trace as a final answer.
"""
import re


def extract_final_answer(response, metadata):
    text = str(response).strip()
    finish_reason = (metadata or {}).get('finish_reason')
    if finish_reason in ('length', 'max_tokens', 'content_filter'):
        raise ValueError(f'QA response did not finish normally: {finish_reason}')
    if finish_reason == 'stop' and '\n' in text:
        # Compatibility extraction: use only an explicit final standalone field,
        # never infer an answer from the preceding explanation/reasoning.
        matches = list(re.finditer(r'(?:^|\n)\s*Answer:\s*([^\n]+)\s*\Z', text))
        if matches:
            answer = matches[-1].group(1).strip()
            if answer and len(answer.split()) <= 40 and len(answer) <= 512 and '<' not in answer:
                return answer, 'explicit_final_answer_field_after_noncompliant_preamble'
    if re.search(r'<\s*/?\s*think\b|<\s*analysis\b|(?:^|\n)\s*(?:Thought|Analysis|Reasoning)\s*:', text, re.I):
        raise ValueError('QA response contains reasoning rather than final-answer-only output')
    if text.startswith('Answer:'):
        answer = text[len('Answer:'):].strip()
        if not answer:
            raise ValueError('QA response has an empty explicit answer')
        if '\n' in answer or len(answer.split()) > 40 or len(answer) > 512:
            return answer, 'explicit_answer_with_format_violation'
        protocol = 'explicit_answer_prefix'
    else:
        # The user prompt already supplies Answer:. Its direct continuation is
        # a legitimate concise response, not a malformed format to retry forever.
        answer = text
        protocol = 'prompt_answer_prefix_continuation'
        if finish_reason != 'stop':
            raise ValueError('Unprefixed QA response requires finish_reason=stop')
    if not answer or '\n' in answer or len(answer.split()) > 40 or len(answer) > 512:
        raise ValueError('QA response is empty or not a concise single-line final answer')
    return answer, protocol
