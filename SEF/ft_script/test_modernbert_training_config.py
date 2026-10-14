"""Config/collation tests; tokenizer only, no model weights, CUDA or network."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import torch
from transformers import AutoTokenizer
from sef_train_config import load_training_config

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('modernbert_trainer', HERE / '15_train_sef_modernbert.py')
trainer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trainer)


class TrainingTests(unittest.TestCase):
    def test_profiles_share_core_hyperparameters(self):
        a = load_training_config(HERE / 'modernbert_train_config.yaml')
        b = load_training_config(HERE / 'bert_shared_train_config.yaml')
        for key in ('epochs', 'learning_rate', 'weight_decay', 'warmup_ratio', 'seed', 'positive_class_weight', 'save_steps'):
            self.assertEqual(a['training'][key], b['training'][key])
        self.assertEqual(a['selection'], b['selection'])
        self.assertEqual(a['training']['train_batch_size'] * a['training']['gradient_accumulation_steps'], 64)
        self.assertEqual(a['training']['max_length'], 2048)
        self.assertEqual(b['training']['max_length'], 512)

    def test_cycle_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'loop.yaml'
            p.write_text('extends: loop.yaml\n')
            with self.assertRaises(ValueError):
                load_training_config(p)

    def test_collator_no_silent_truncation(self):
        cfg = load_training_config(HERE / 'modernbert_train_config.yaml')
        tokenizer = AutoTokenizer.from_pretrained(cfg['training']['base_model_path'], local_files_only=True)
        rows = [{'input_text': '<question>What is a planet?</question><context>A planet orbits a star.</context>', 'label': 1},
                {'input_text': '<question>Who?</question><context>' + 'Example sentence. ' * 250 + '</context>', 'label': 0}]
        batch = trainer.make_collator(tokenizer, 2048)(rows)
        self.assertEqual(batch['labels'].tolist(), [1, 0])
        self.assertGreater(batch['input_ids'].shape[1], 512)
        self.assertNotIn('token_type_ids', batch)
        with self.assertRaises(ValueError):
            trainer.make_collator(tokenizer, 512)(rows)

    def test_resume_batch_order(self):
        dataset = trainer.PairDataset([{'index': i} for i in range(17)])
        collate = lambda rows: [r['index'] for r in rows]
        def order(epoch):
            return list(trainer.make_epoch_loader(dataset, epoch=epoch, seed=42, batch_size=4,
                        num_workers=0, collate_fn=collate))
        self.assertEqual(order(1), order(1))
        self.assertNotEqual(order(1), order(2))


if __name__ == '__main__':
    unittest.main()
