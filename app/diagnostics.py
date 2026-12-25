from word_cnn import rank_cnn
import sys, platform
from engine import check, ROOT, rank_word, LocalError
from ocr import get_image, executable

print("Sehat Guru  /  Local diagnostics")
print("OS:", platform.system(), platform.release(), platform.machine())
print("Python:", platform.python_version())
print("Tesseract (optional):", "found" if executable() else "not found")
try:
    crop = get_image(ROOT / "demo" / "practice.png").crop((170, 465, 380, 535))
    assert len(rank_word(crop)) == 3
    assert len(rank_cnn(crop)) == 3
    print("CNN and SVM both loaded and executed")
except Exception as exc:
    print("Classifier check failed:", str(exc))
    sys.exit(1)
try:
    print(check())
except LocalError as e:
    print(e)
    sys.exit(2)
print("Now run Analyze with Qwen in the app to check live generation.")
