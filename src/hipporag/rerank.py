import json
import difflib
from pydantic import BaseModel, Field, TypeAdapter
from copy import deepcopy
from typing import Union, Optional, List, Dict, Any, Tuple, Literal
import re
import ast
import logging
from .prompts.filter_default_prompt import best_dspy_prompt

logger = logging.getLogger(__name__)

class Fact(BaseModel):
    fact: list[list[str]] = Field(description="A list of facts, each fact is a list of 3 strings: [subject, predicate, object]")


class DSPyFilter:
    def __init__(self, hipporag):
        """
        Initializes the object with the necessary configurations and templates for processing input and output messages.

        Parameters:
        hipporag : An object that provides the global configuration and the LLM model required for inference.

        Attributes:
        dspy_file_path : The file path for reranking as specified in the global configuration.
        one_input_template : A string template for formatting the input message with placeholders for specific fields.
        one_output_template : A string template for formatting the output message with specific fields.
        message_template : A template generated using the specified dspy file path.
        llm_infer_fn : A function reference for making inferences using the provided LLM model.
        model_name : The name of the language model as specified in the global configuration.
        default_gen_kwargs : A dictionary for storing the default generation keyword arguments.
        """
        dspy_file_path = hipporag.global_config.rerank_dspy_file_path
        self.one_input_template = """[[ ## question ## ]]\n{question}\n\n[[ ## fact_before_filter ## ]]\n{fact_before_filter}\n\nRespond with the corresponding output fields, starting with the field `[[ ## fact_after_filter ## ]]` (must be formatted as a valid Python Fact), and then ending with the marker for `[[ ## completed ## ]]`."""
        self.one_output_template = """[[ ## fact_after_filter ## ]]\n{fact_after_filter}\n\n[[ ## completed ## ]]"""
        self.message_template = self.make_template(dspy_file_path)
        self.llm_infer_fn = hipporag.extraction_llm.infer
        self.default_gen_kwargs = {"max_new_tokens": 512}
        self.last_usage = {"calls": 0, "cache_hits": 0, "metadata": {}}

    def make_template(self, dspy_file_path):
        if dspy_file_path is not None:
            dspy_saved = json.load(open(dspy_file_path, 'r'))
        else:
            dspy_saved = best_dspy_prompt

        system_prompt = dspy_saved['prog']['system']
        message_template = [
            {"role": "system", "content": system_prompt},
        ]
        demos = dspy_saved["prog"]["demos"]
        for demo in demos:
            message_template.append({"role": "user", "content": self.one_input_template.format(question=demo["question"], fact_before_filter=demo["fact_before_filter"])})
            message_template.append({"role": "assistant", "content": self.one_output_template.format(fact_after_filter=demo["fact_after_filter"])})
        return message_template

    def parse_filter(self, response):
        """Parse one rerank response without conflating empty output and failure.

        Returns ``(facts, status)`` where status is one of ``valid_nonempty``,
        ``valid_empty``, ``missing_fact_field`` or ``parse_error``. Callers
        must not treat a malformed model response as an intentional empty
        selection.
        """
        if not isinstance(response, str):
            return [], "parse_error"
        sections = [(None, [])]
        field_header_pattern = re.compile('\\[\\[ ## (\\w+) ## \\]\\]')
        for line in response.splitlines():
            match = field_header_pattern.match(line.strip())
            if match:
                sections.append((match.group(1), []))
            else:
                sections[-1][1].append(line)

        fact_values = ["\n".join(value).strip() for key, value in sections if key == "fact_after_filter"]
        if len(fact_values) != 1:
            return [], "missing_fact_field"
        value = fact_values[0]
        try:
            try:
                parsed_value = json.loads(value)
            except json.JSONDecodeError:
                parsed_value = ast.literal_eval(value)
            facts = TypeAdapter(Fact).validate_python(parsed_value).fact
        except Exception:
            return [], "parse_error"
        return facts, "valid_nonempty" if facts else "valid_empty"

    def llm_call(self, question, fact_before_filter):
        # make prompt
        messages = deepcopy(self.message_template)
        messages.append({"role": "user", "content": self.one_input_template.format(question=question, fact_before_filter=fact_before_filter)})
        # call openai

        response = self.llm_infer_fn(
            messages=messages,
            **self.default_gen_kwargs
        )
        self.last_usage = {"calls": 1, "cache_hits": 0, "metadata": {}}
        if isinstance(response, tuple):
            message = response[0]
            metadata = response[1] if len(response) > 1 and isinstance(response[1], dict) else {}
            cache_hit = bool(response[2]) if len(response) > 2 else False
            self.last_usage = {"calls": 1, "cache_hits": int(cache_hit), "metadata": metadata}
            return message
        if isinstance(response, list) and len(response) > 1 and isinstance(response[0], str):
            return response[0]
        return response

    def __call__(self, *args, **kwargs):
        return self.rerank(*args, **kwargs)

    def rerank(self,
               query: str,
               candidate_items: List[Tuple],
               candidate_indices: List[int],
               len_after_rerank: int =None) -> Tuple[List[int], List[Tuple], dict]:
        fact_before_filter = {"fact": [list(candidate_item) for candidate_item in candidate_items]}
        try:
            response = self.llm_call(query, json.dumps(fact_before_filter))
            generated_facts, parse_status = self.parse_filter(response)
        except Exception as exc:
            generated_facts, parse_status = [], "inference_error"
            logger.warning("Fact rerank inference failed: %s", exc)
        result_indices = []
        if parse_status.startswith("valid_"):
            for generated_fact in generated_facts:
                matches = difflib.get_close_matches(str(generated_fact), [str(i) for i in candidate_items], n=1, cutoff=0.0)
                if not matches:
                    continue
                try:
                    result_indices.append(candidate_items.index(ast.literal_eval(matches[0])))
                except (ValueError, SyntaxError):
                    continue

        sorted_candidate_indices = [candidate_indices[i] for i in result_indices]
        sorted_candidate_items = [candidate_items[i] for i in result_indices]
        return sorted_candidate_indices[:len_after_rerank], sorted_candidate_items[:len_after_rerank], {
            'confidence': None,
            'parse_status': parse_status,
            'llm_usage': dict(self.last_usage),
        }
