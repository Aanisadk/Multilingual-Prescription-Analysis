<div align="center">
  <img src="docs/media/sehat-guru.svg" width="100%" alt="Sehat Guru v8 — multilingual prescription analysis for Windows">
  <p><strong><a href="https://github.com/Aanisadk/Multilingual-Prescription-Analysis/archive/refs/heads/main.zip">Download for Windows</a></strong> &nbsp; · &nbsp; <a href="#quick-start">Quick start</a> &nbsp; · &nbsp; <a href="training/Sehat_Guru_Training_Fixed.ipynb">Training notebook</a> &nbsp; · &nbsp; <a href="Sehat_Guru_v8_Speed_Report.pdf">Speed report</a></p>
</div>

Sehat Guru turns a prescription photo into a draft you can check against the original. The Windows app runs locally, lets you ask about one line at a time and keeps unclear details marked **Pending** in the exported PDF.

## Try it with a fictional prescription

What if you can read a medicine name but its strength is unclear? In this demo, we deliberately clear one value in **Review**, check how it appears in **Timing**, then ask about the second entry. The record says “evening,” so the reply leaves the exact hour open.

![Animated walkthrough of the desktop app showing a missing strength, the draft timing record and a question about a fictional medicine](docs/media/practice.gif)

[Open a still screenshot](docs/media/review.png) · [Inspect the fictional example](app/demo/practice.json)

> **Research prototype.** A plausible reading can still be wrong. Confirm prescription details with a pharmacist or prescriber. Do not use this app to choose a medicine, change a dose or diagnose a condition.

## Quick start

1. Install [64-bit Python 3.12 or 3.11](https://www.python.org/downloads/windows/). Extract the [project ZIP](https://github.com/Aanisadk/Multilingual-Prescription-Analysis/archive/refs/heads/main.zip) into a writable folder.
2. Open the folder containing **01-Check-PC.cmd**. Run it to check Python, memory and installed Ollama models.
3. Double-click **02-Start-Sehat-Guru.cmd**. The first launch needs internet to install dependencies in a local virtual environment. **Practice** opens with a pre-filled page and works without Ollama.

To analyse a new photo, start [Ollama](https://ollama.com/) and check your models in PowerShell.

```powershell
ollama list
# Only run this if qwen3.5:4b is missing
ollama pull qwen3.5:4b
```

Choose **Open image** to preview a photo, then **Analyze with Qwen**. Use **New Search** to start a separate case. The optional printed OCR comparison requires a [Tesseract installation](https://github.com/UB-Mannheim/tesseract/wiki). The language files are included.

## Reading a page

| Step | What happens |
| --- | --- |
| **Compare** | Qwen reads both the original and a copy with more even lighting. The app flags conflicting readings. Both passes can make the same mistake. |
| **Review** | Check each name, strength, dose, frequency, timing and duration beside the source. A review tick records a human check. Missing values stay visible. |
| **Ask** | Look up a row, ask about timing or open general reference notes. Dijkstra chooses the lowest estimated time among allowed reply paths. Changing the record clears saved answers. |
| **Export** | Save a PDF with the current review status, even when some fields are pending. |

**Ten language options** cover English, Bengali, Hindi, Tamil, Telugu, Marathi, Gujarati, Urdu, Nepali and Assamese. Review labels, questions and PDF headings support these languages. Medicine names, units and directions retain their source wording. Some navigation and technical messages remain in English.

## What we measured

The **ML Lab** experiment reads one cropped handwritten medicine name from a vocabulary of 78 Latin-script names. Its suggestions stay separate from the full-page transcription.

| Handwriting test | Correct / 747 | Accuracy |
| --- | ---: | ---: |
| HOG + SVM | 540 | 72.29% |
| Compact CNN | 675 | 90.36% |
| **Two-network ensemble** | **677** | **90.63%** |

The ensemble misread 70 words. We have not established accuracy for complete prescriptions or clinical use. [Dataset and limitations](training/DATASET.md) · [Test predictions](training/results_ensemble/predictions.csv) · [Learning curves](training/results_ensemble/learning_curves.png)

<details>
<summary><strong>How fast is a local reply?</strong></summary>

The shortest-path check matched an independent search on 500 generated graphs, including 113 with no path. On the small application graphs, Dijkstra took 1.922 μs per graph and direct enumeration took 1.428 μs.

In 340 paired Linux desktop tests the median time to insert local text fell from 0.370 ms to 0.309 ms on repeat. The 95th percentile rose from 1.123 ms to 1.237 ms. These measurements exclude image reading, live model generation and screen redraw.

[Routing code](app/routing.py) · [Graph tests](research/paths.json) · [Desktop timings](research/ask.json) · [Methods](research/README.md)

</details>

<details>
<summary><strong>Training, models and reproducibility</strong></summary>

The [training notebook](training/Sehat_Guru_Training_Fixed.ipynb) covers data cleaning, training, validation, test evaluation and ONNX export. The app uses the [included ensemble](app/model/cnn/) on CPU. No training is required for the demo. The optional SVM baseline ships in two parts. The loader combines and verifies them in memory automatically.

Run **Run-Tests.cmd** after setup to exercise the interface and local models with simulated Ollama responses. **03-Check-Qwen.cmd** tests a live local model on synthetic pages. See the [test notes](TEST_NOTES.txt) for the scope of each check.

</details>

## Privacy

Use fictional or authorised, de-identified samples. History starts enabled. On Windows, it can retain up to 25 records with recent questions under the current user account. Pause or clear it in **History** before sharing the computer. Draft PDFs are separate, unencrypted files. Keep them outside the repository and never attach real prescriptions to public issues.

## Project resources

[Setup guide](START_HERE.txt) · [Project guide](PROJECT_GUIDE.md) · [Application code](app/main.py) · [Experiments](training/) · [Evaluation data](research/)

The word experiment uses the [Doctor’s Handwritten Prescription BD dataset](https://doi.org/10.17632/zjjtptvn6f.1) through its [Parquet mirror](https://huggingface.co/datasets/lance-format/handwriting-ocr). The repository includes fictional practice pages and trained weights. Source handwriting images remain with the dataset providers. See the included [Noto font notices](app/fonts/LICENSE.txt) and [Tesseract language data licence](app/tessdata/LICENSE).
