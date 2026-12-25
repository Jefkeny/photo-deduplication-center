# Modellquellen

Die drei unveränderten Dateien stammen aus folgenden Projekten. Der Build prüft vor der Inferenz die in scripts/fetch_models.py hinterlegten SHA-256-Werte. Die Lizenztexte liegen in models/LICENSE und models/NOTICE.

- [BRISQUE-Modell und Skalierung, OpenCV Contrib 4.11.0](https://github.com/opencv/opencv_contrib/tree/4.11.0/modules/quality/samples), [Lizenz](https://github.com/opencv/opencv_contrib/blob/4.11.0/LICENSE). Die zusätzliche Quellenangabe in NOTICE stammt aus [qualitybrisque.cpp](https://github.com/opencv/opencv_contrib/blob/4.11.0/modules/quality/src/qualitybrisque.cpp).
- [MobileNetV2-12, ONNX Model Zoo](https://huggingface.co/onnxmodelzoo/mobilenetv2-12) unter Apache 2.0. Das Klassifikationsmodell liefert 1.000 Ausgabewerte pro Bild. Seine Ausgabe dient als Hilfsmerkmal für manuell zu prüfende visuelle Kandidaten.
