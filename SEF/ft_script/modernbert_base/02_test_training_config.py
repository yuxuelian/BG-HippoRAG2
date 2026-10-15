"""ModernBERT 1:1 training config regression tests; no model/API calls."""
from pathlib import Path
import unittest
from sef_train_config import load_training_config

HERE = Path(__file__).resolve().parent

class ConfigTests(unittest.TestCase):
    def test_frozen_profiles(self):
        profiles = [load_training_config(HERE / f'modernbert_{f}_weight1.yaml') for f in ('dense', 'random')]
        for c in profiles:
            t = c['training']
            self.assertEqual(t['expected_model_type'], 'modernbert')
            self.assertEqual(t['positive_class_weight'], 1.0)
            self.assertEqual(t['max_length'], 2048)
            self.assertEqual(t['train_batch_size'] * t['gradient_accumulation_steps'], 128)
            self.assertEqual(t['save_steps'], 134)
            self.assertEqual(t['epochs'], 6)
            self.assertEqual(t['seed'], 42)
        for k in ('learning_rate', 'weight_decay', 'warmup_ratio', 'train_batch_size', 'gradient_accumulation_steps'):
            self.assertEqual(profiles[0]['training'][k], profiles[1]['training'][k])
        self.assertEqual(profiles[0]['selection'], profiles[1]['selection'])

if __name__ == '__main__':
    unittest.main()
