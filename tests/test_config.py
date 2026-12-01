import unittest

from glacia.config import Config


class ConfigPetsTest(unittest.TestCase):
    def test_pet_defaults(self) -> None:
        config = Config()
        self.assertEqual(config.critter_kind, "cat")
        self.assertTrue(config.critter_enabled)
        self.assertFalse(config.shovel_mode)
        self.assertEqual(config.critter_interval, 3.0)
        self.assertEqual(config.critter_speed, 30.0)
