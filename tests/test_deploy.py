import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tg_auto import deploy
from tg_auto.task_config import load_tasks


class DeployTests(unittest.TestCase):
    def test_legacy_schedule(self):
        output = "[Timer]\nOnCalendar=*-*-* 09:42:00\nRandomizedDelaySec=5min\n"
        with patch.object(deploy, "ctl", return_value=SimpleNamespace(returncode=0, stdout=output)):
            self.assertEqual(deploy.legacy_schedule("tg-auto", "09:10"), ("09:42", 300))

    def test_complex_schedule_refused(self):
        with patch.object(deploy, "ctl", return_value=SimpleNamespace(returncode=0, stdout="OnCalendar=weekly\n")):
            with self.assertRaises(ValueError):
                deploy.legacy_schedule("tg-auto", "09:10")

    def test_sync_config_and_remove_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, units, state = root / "config", root / "units", root / "state"
            for path in (config, units, state):
                path.mkdir()
            for unit in ("tg-auto@.service", "tg-auto@.timer"):
                (units / unit).write_text("test")
            manifest = state / "managed-timers.json"
            manifest.write_text('["stale"]')
            (config / "tasks.toml").write_text('[tasks.demo]\ntype="token"\nbot="@bot"\nenabled=true\nschedule="08:30"\n')
            with patch.multiple(deploy, CONFIG=config, UNITS=units, STATE=state, MANIFEST=manifest), \
                    patch.object(deploy, "ctl", return_value=SimpleNamespace(returncode=1, stdout="")) as ctl:
                deploy.sync()
                self.assertIn("08:30:00", deploy.dropin("demo").read_text())
                self.assertEqual(deploy.owned_names(), {"demo"})
                self.assertTrue(any(c.args == ("disable", "--now", "tg-auto@stale.timer") for c in ctl.call_args_list))
                self.assertTrue(any(c.args == ("enable", "--now", "tg-auto@demo.timer") for c in ctl.call_args_list))


if __name__ == "__main__":
    unittest.main()
