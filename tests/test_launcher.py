import tempfile,unittest
from pathlib import Path
from uuid import uuid4
from sagaastro.launcher import observation_command

class LauncherTests(unittest.TestCase):
    def test_argv_keeps_paths_as_arguments(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"video with spaces.avi"
            source.touch()
            db=root/"db.sqlite3"
            db.touch()
            p=str(uuid4())
            cmd=observation_command(source,root/"session",db,p,2)
            self.assertEqual(cmd[cmd.index("--file")+1],str(source.resolve()))
            self.assertEqual(cmd[cmd.index("--revision")+1],"2")
            self.assertEqual(cmd[cmd.index("--profile")+1],p)
    def test_refuse_existing_session(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            db=root/"db.sqlite3"
            db.touch()
            with self.assertRaises(FileExistsError):
                observation_command(0,root,db,str(uuid4()),1)
    def test_invalid_camera(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            db=root/"db.sqlite3"
            db.touch()
            with self.assertRaises(ValueError):
                observation_command(-1,root/"session",db,str(uuid4()),1)

    def test_optional_archive_and_monitor_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);db=root/"db.sqlite3";db.touch()
            cmd=observation_command(0,root/"session",db,str(uuid4()),1,
                                    archive_policy="deferred",ring_mb=64,resource_monitor=True)
            self.assertEqual(cmd[cmd.index("--archive-policy")+1],"deferred")
            self.assertEqual(cmd[cmd.index("--ring-mb")+1],"64")
            self.assertIn("--resource-monitor",cmd)
            with self.assertRaises(ValueError):
                observation_command(0,root/"session",db,str(uuid4()),1,ring_mb=513)

    def test_queue_and_workers(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);db=root/"db.sqlite3";db.touch()
            cmd=observation_command(0,root/"session",db,str(uuid4()),1,archive_policy="deferred",
                                    capture_queue=8,archive_queue=4,encode_workers=3)
            for flag,value in (("--capture-queue","8"),("--archive-queue","4"),("--encode-workers","3")):
                self.assertEqual(cmd[cmd.index(flag)+1],value)
            with self.assertRaises(ValueError):
                observation_command(0,root/"session",db,str(uuid4()),1,encode_workers=2)

    def test_recorded_range_headless(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/"video.MTS";source.touch();db=root/"db";db.touch()
            cmd=observation_command(source,root/"session",db,str(uuid4()),1,start_frame=5,end_frame=20,preview=False,progress=True)
            self.assertNotIn("--preview",cmd)
            self.assertIn("--progress",cmd)
            self.assertEqual(cmd[cmd.index("--start-frame")+1],"5")
            self.assertEqual(cmd[cmd.index("--end-frame")+1],"20")
            with self.assertRaises(ValueError):observation_command(0,root/"session",db,str(uuid4()),1,start_frame=1)

    def test_pts_decoder_argv(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/"video.mp4";source.touch();db=root/"db";db.touch()
            cmd=observation_command(source,root/"session",db,str(uuid4()),1,decoder="pyav",preview=False)
            self.assertEqual(cmd[cmd.index("--decoder")+1],"pyav")
            with self.assertRaises(ValueError):observation_command(0,root/"session",db,str(uuid4()),1,decoder="pyav")

    def test_dashboard_headless_camera_cooperative_stop(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);db=root/"db";db.touch()
            cmd=observation_command(0,root/"session",db,str(uuid4()),1,preview=False,progress=True,dashboard=True,night_preview=True)
            self.assertIn("--dashboard",cmd);self.assertIn("--night-preview",cmd);self.assertNotIn("--preview",cmd)
            with self.assertRaises(ValueError):observation_command(0,root/"bad",db,str(uuid4()),1,preview=False,dashboard=True)

    def test_sky_configuration_argv(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/"db";db.touch();sky=root/"sky config.json";sky.touch()
            cmd=observation_command(0,root/"session",db,str(uuid4()),1,preview=False,progress=True,dashboard=True,sky_config=sky)
            self.assertEqual(cmd[cmd.index("--sky-config")+1],str(sky.resolve()))
            with self.assertRaises(ValueError):observation_command(0,root/"bad",db,str(uuid4()),1,sky_config=sky)
