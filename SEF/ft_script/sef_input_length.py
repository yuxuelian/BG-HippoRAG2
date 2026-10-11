"""BERT input length without loading model weights or silently truncating text."""
from pathlib import Path
from tokenizers import Tokenizer
from sef_data_common import format_sef_input

DEFAULT_TOKENIZER = Path(__file__).resolve().parents[1] / 'model/bert-base-uncased/tokenizer.json'


class InputLength:
    def __init__(self, tokenizer_path=DEFAULT_TOKENIZER, max_tokens=512):
        self.path = Path(tokenizer_path)
        self.max_tokens = max_tokens
        self.tokenizer = Tokenizer.from_file(str(self.path))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        probe = self.tokenizer.encode('probe', add_special_tokens=True)
        if probe.tokens[0] != '[CLS]' or probe.tokens[-1] != '[SEP]':
            raise ValueError('Expected BERT tokenizer with CLS/SEP postprocessor')

    def text_length(self, text):
        return len(self.tokenizer.encode(text, add_special_tokens=True).ids)

    def pair_length(self, question, context):
        return self.text_length(format_sef_input(question, context))

    def fits(self, question, context):
        return self.pair_length(question, context) <= self.max_tokens
