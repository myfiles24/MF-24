import json
from unittest.mock import patch

import test_tools


class CapacityTests(test_tools.ConversionCase):
    def test_refuse_before_parsing_and_recover(self):
        with patch("limits.free_mib", return_value=50), patch("app.open_image") as decode:
            response = self.client.post("/image-to-image", data={"image_file": test_tools.image()})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.headers["Retry-After"], "60")
            decode.assert_not_called()
            self.assertEqual(self.client.get("/healthz").json, {"status": "ok"})
            self.assertEqual(self.client.get("/image-to-image").status_code, 200)
        with patch("limits.free_mib", return_value=600), patch("limits.print") as log:
            self.download("/image-to-image", image_file=test_tools.image())
            event = json.loads(log.call_args.args[0])
            self.assertEqual(event["free_before_mib"], 600)
            self.assertGreater(event["response_bytes"], 0)
            self.assertNotIn("red.png", str(event))
