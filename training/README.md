## Version 4 · Handwritten word recognition

Open **ML lab** and select **Ensemble A+B**. Draw a box around one Latin-script name in the left pane. The classifier knows 78 names. Choose **HOG + SVM** to compare the baseline on the same crop. Practice uses fictional words outside the vocabulary. A guess on a fictional or unfamiliar word can be wrong even with a high score.

| Method | Correct / all 747 test words | Accuracy |
|---|---:|---:|
| HOG + SVM | 540 | 72.29% |
| V3 compact CNN | 675 | 90.36% |
| V4 ensemble | 677 | 90.63% |

The Colab run trained a compact CNN for 23 epochs and a residual CNN for 21 epochs. Both used 2,885 crops. Validation selected the average of six score vectors from the two models at three scales. Validation yielded 719/753 (95.48%). On the separate test partition, macro F1 was 0.9030. The test set has been used for previous comparisons and may share writers with the training set.

The display hides candidates below a top score of 0.50. On this test set the filter kept 646 words, with 628 correct (97.21%) and 18 errors, covering 86.48% of inputs. The headline score includes all 747 words, including 101 hidden ones. Scores do not establish clinical reliability.

The app uses the uploaded ONNX ensemble in **app/model/cnn** on CPU. **training/results_ensemble** includes both networks in the PyTorch checkpoint, metrics, training curves, predictions and confusion matrix. The model weights are unchanged. Preprocessing in the app and model.py uses the float32 quantile from the corrected training cell. Open **training/Sehat_Guru_Training_Fixed.ipynb** with SECOND_MODEL = True for a new run. A rerun may produce different metrics.

**Whole-page check**. Run 03-Check-Qwen.cmd with Ollama open. Its demonstration data are six synthetic pages, saved beside the launcher with the results. See summary.txt in the dated output folder. This tests extra and missed fields separately. No clinical conclusions can be drawn from the check.

## Previous experiments

**Start with Train_and_Compare.ipynb for the SVM baseline.** It reproduces three models and checks the desktop export. See ../PROJECT_GUIDE.md. The notes below describe the earlier reference and optional CNN extension.

# Handwritten prescription-word benchmark

This is one component of the native research app, **not full-page OCR**. It ranks 78 known brand labels on single pre-cropped Latin-script words. See DATASET.md for the source and benchmark limits.

## Reproduce

- Colab: Upload Prescription_Analysis_Training.ipynb. Select a GPU runtime if available, then Run all. It creates a local results archive at the end and does not need your Google Drive or Kaggle credentials.
- Terminal: Install requirements-train.txt in a virtual environment. From this folder execute `python train.py --epochs 12 --output results`. For a smaller fixed CPU experiment pass `--architecture compact --epochs 8 --threads 2`. For a longer GPU experiment pass `--epochs 35`. A GPU is selected automatically when available. Run `python baseline.py --output results_baseline` for the optional HOG–SVM baseline.
- Source data downloads on the first run. No clinical images, credentials, or source dataset bytes are included. Use the notebook for research only. Do not use its output to make medication decisions.

## Read the result

- Top-1 accuracy = correct exact class among all retained crops. Macro F1 gives each of the 78 different labels equal weight.
- Learning curves show validation and augmented training data; report the **best validation** and separate held-out **test** scores.
- The coverage/risk plot shows performance conditional on retaining a subset, not overall accuracy. Never report selective accuracy as meeting a blanket 90% requirement.
- The app’s English/Bengali/Hindi output options are separate from this Latin-script handwriting benchmark. Neither this benchmark nor the app is clinically validated.

## Runtime contract

The TorchScript model accepts float32 tensors [N, 1, 48, 160] from medname_runtime.py and returns unscaled class logits [N, 78] in labels.json order. It does not return medication advice or calibrated clinical confidence. Reject blank crops before inference. All candidates require a professional check.
