import unittest
import cv2
import numpy as np

from engine.scanai_engine.image_pipeline import preprocess_image


class ImagePipelineTests(unittest.TestCase):
    def test_preprocess_returns_png_and_dimensions(self):
        image = np.full((80, 120, 3), 255, dtype=np.uint8)
        cv2.putText(image, "TEST", (8, 48), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
        ok, encoded = cv2.imencode(".png", image)
        self.assertTrue(ok)
        result, metadata = preprocess_image(encoded.tobytes())
        self.assertEqual(metadata, {"width": 120, "height": 80})
        decoded = cv2.imdecode(np.frombuffer(result, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        self.assertEqual(decoded.shape, (80, 120))

    def test_invalid_image_is_rejected(self):
        with self.assertRaises(ValueError):
            preprocess_image(b"not an image")


if __name__ == "__main__":
    unittest.main()
