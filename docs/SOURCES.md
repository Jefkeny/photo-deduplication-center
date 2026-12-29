# Modellquellen

PDC wertet Fotos lokal aus. Bei der Image-Erstellung durch GitHub Actions werden die beiden Teile von MobileNetV2 automatisch zusammengesetzt. Das [Prüfskript](../scripts/fetch_models.py) vergleicht alle drei Modelldateien mit den erwarteten Prüfsummen. Siehe [Modelllizenz](../models/LICENSE) und [Quellenhinweise](../models/NOTICE).

- [BRISQUE-Modell und Skalierung, OpenCV Contrib 4.11.0](https://github.com/opencv/opencv_contrib/tree/4.11.0/modules/quality/samples), [Lizenz](https://github.com/opencv/opencv_contrib/blob/4.11.0/LICENSE). Die zusätzliche Quellenangabe in NOTICE stammt aus [qualitybrisque.cpp](https://github.com/opencv/opencv_contrib/blob/4.11.0/modules/quality/src/qualitybrisque.cpp).
- [MobileNetV2-12, ONNX Model Zoo](https://huggingface.co/onnxmodelzoo/mobilenetv2-12) unter Apache 2.0. Das Klassifikationsmodell liefert 1.000 Ausgabewerte pro Bild. Seine Ausgabe dient als Hilfsmerkmal für manuell zu prüfende visuelle Kandidaten.
