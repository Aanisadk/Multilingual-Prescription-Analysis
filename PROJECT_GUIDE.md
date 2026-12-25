# Sehat Guru

**Project title**  
A Multimodal Multilingual Artificial Intelligence Framework for Symptom Intelligence, Prescription Interpretation and Healthcare Data Analytics

## Version 8 · Speed and deadlines

Start with **02-Start-Sehat-Guru.cmd**. The desktop uses 59 seconds for a background task to leave roughly a second to draw the response. This starts when analysis begins, after the file is opened. The clock includes the Ollama check, both image reads and comparison. If time runs out, the app marks the page Pending, enables draft export and ignores late answers. A missing model or broken file can give an earlier error. Slow hardware, disk access and system freezes can still delay the display. A timeout does not confirm any medicine.

**Try it**. Open Practice → Ask → Timing twice. Hover on the timing line to see the route. Change Dijkstra to DAG, Bellman-Ford, Floyd-Warshall or Enumeration and repeat. Only the chosen method runs for a question. A change clears the saved answers. See the V8 speed report for diagrams and the measured Linux examples in **research**. The original V7 report is archived in **training/routing**.

| Launcher after setup | What it tests | Output |
|---|---|---|
| 04-Test-Ask-Speed.cmd | Local replies and branch calibration | Ask_speed_… and routing_costs.json |
| 05-Test-Live-Qwen-Speed.cmd | Three general questions twice with local Ollama | Ask_speed_…/results.json |
| 06-Compare-Paths.cmd | Five solvers, 500 cases and desktop reply timing | Study_…/paths.json and ask.json |
| 07-Test-Printed-OCR.cmd | Four filters and paired OCR runs with Tesseract | Image_test_…/printed.csv and paired.json |
| 08-Test-Live-Image.cmd | Two sample images with local Ollama | Study_…/live_image.json |

The 59-second desktop limit applies per background action. The scripts can take longer as they run multiple trials. Script 08 uses the desktop's image pipeline with the shared request budget. In a command window there is no desktop watchdog. Read kind alongside total_ms. Add no overlapping stages. A pending or failed run should be counted separately from successful reads.

### Read the code in this order

1. **app/main.py** opens the window. **views.py** builds the tabs. **window.py** handles clicks.
2. Follow **ask** to **routing.py**. The app checks the question and context first. **paths.py** selects the lowest estimated cost among allowed branches. Skipping redundant work saves time. Selecting a path also has a cost.
3. Follow **live** to **engine.analyze**. A CPU worker prepares the enhanced photo during the original read, unless the preview already exists. Two fresh visual reads are required for a prescription. If the normalized line lists match exactly, the desktop reuses the first text parse. Any difference requires another parse. The comparison withholds disagreements. Both reads can share an error. The evaluation tool retains the older independent parser calls for comparison.
4. **jobs.py** gives each job a separate queue. **window.poll_job** stops listening to a queue at the deadline. An older model request may still finish on the server. **ocr.py** runs at most two Tesseract passes concurrently. **image_study.py** implements Sauvola and Levenshtein distance for the experiment only.
5. **test_v8.py** checks the controls and late results with short simulated deadlines. The full 61-second simulated reader check is in **research/timeout.json**.

## Local Ask and the earlier benchmark

Ask now displays the selected route, elapsed time until answer insertion and time spent planning. Press **Timing** twice on Practice and hover over the line to see the planned path. Dijkstra chooses the lowest estimated cost among eligible paths. It has no training phase. The prototype retains a graph for teaching and measurement. With only two choices, a simpler comparison could also select a minimum.

The saved-reply path uses up to 24 answers in memory. Reuse requires an exact question and matching context. Changing the page, fields, reviews, language or condition invalidates earlier entries. A new general-health answer requires the existing safety screen. Warnings, unavailable models and unchecked names on the model route are retried. Urgent and personal-request routes bypass reuse. Search history is separate from the cache.

1. Start **02-Start-Sehat-Guru.cmd** once for setup. Run **04-Test-Ask-Speed.cmd** for calibration and a local benchmark. It measures branch work in microseconds, saves local cost estimates to **routing_costs.json** and writes results in a dated **Ask_speed_** folder. Restart the app to use the estimates. Delete the profile to use the defaults.
2. Run **05-Test-Live-Qwen-Speed.cmd** separately with Ollama running. It uses three fixed prompts and records each first and repeated request, elapsed milliseconds and whether an educational answer was returned. Label a cache hit separately from new generation. Neither benchmark uses your history or images.
3. Read **training/routing/Sehat_Guru_Dijkstra_Report.pdf**. The PNG diagrams and measured Linux run are in **training/routing**. The reference run covers the 34 local questions in **app/routing_cases.csv**. Six other questions exercise route selection only. A 40/40 match checks intended routing on those examples. It is not a clinical accuracy estimate.

The first local call can take longer due to planning. The speed benefit comes from avoiding repeated work. No ChatGPT comparison or new full-page recognition result was measured. The local model, prior CNN and training notebooks are unchanged.

## New Search, PDF and History

**New Search** clears the active page, selected crop, condition and conversation. Choose a photo to start local analysis immediately. Cancelling leaves a blank workspace. **Open image** lets you preview before running Qwen.

**Timing → Export PDF** saves the current draft even if no checkboxes are selected, some readings conflict or no rows could be read. Pending fields are highlighted and the whole-page and row review states are printed separately. The report excludes raw guesses, chat and photos. Editing a field resets its review status. A tick only records a comparison. The unchanged Bengali viva guide describes an earlier version. Its PDF lock and restricted Ask description no longer apply.

**History** shows the most recent 25 searches, updated results, review states and up to 12,000 recent chat characters per search. Select a record to read it or export its draft. A chat-only entry has no prescription PDF. Entries are local and cannot reconstruct past searches from V5. The history file omits original images, filenames and raw OCR, but the fields and chat can still contain sensitive information. Anyone using the same Windows login can read them.

History starts enabled. Open History to pause saving, delete a record or clear all records. Re-enable before a new search. On Windows the app uses pywin32 and current-user DPAPI in **%LOCALAPPDATA%\SehatGuru\history.dat**. If protected storage is unavailable or the file cannot be read, the app keeps new records in memory only. A failed disk update may leave an earlier saved copy. Check History for storage warnings. Exported PDFs are separate, unencrypted files. Delete them separately. Use only authorized, de-identified classroom material.

## How Ask works

- Try **Timing**, **Names**, **#2**, or **২ নম্বর ওষুধের ডোজ কী?** to retrieve a field. These lookups work with incomplete rows. Source wording stays unchanged.
- For general health questions, type a named topic, such as “What are common symptoms of asthma?” or “আয়ুর্বেদিক পণ্যের ঝুঁকি কী?” The optional condition field accepts the wording from the clinician. The app does not derive a disease from a medicine list. You can ask a general question without loading a page.
- Ask “What is #1 used for?” after comparing the row. Unchecked or conflicting names cannot be used as row context. For a follow-up the local model can receive the previous question, optional condition and one eligible name. It receives no image through Ask. Do not type personal identifiers.
- The three shortcut examples use in-app reference notes. Other educational answers use local Qwen, a restricted output schema, text checks and a second model request to screen the answer. No web search, verified drug database or clinician review is performed at runtime. The model and language detection can be wrong. Some follow-ups, ambiguous questions and local brands may go unanswered.
- This coursework demo is unsuitable for independent diagnosis, medicine selection, doses, treatment changes or emergency triage. The alert word list is incomplete. In an emergency in India call 112 directly.

Sources for the example notes and alerts include [MedlinePlus fever](https://medlineplus.gov/fever.html), [MedlinePlus azithromycin](https://medlineplus.gov/druginfo/meds/a697037.html), [NCCIH on Ayurveda](https://www.nccih.nih.gov/health/ayurvedic-medicine-in-depth), [emergency signs](https://medlineplus.gov/ency/article/001927.htm) and [India ERSS](https://112.gov.in/). See also [Windows data protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata).

## Reading a difficult page

1. Choose **Open image** and use one upright, de-identified page. **Enhanced preview** shows the lighting correction. Toggle it off to compare the original. It never changes the source file.
2. Choose **Analyze with Qwen · 2 views**. The app checks the unprocessed and enhanced page sequentially even when the preview is off. It runs the same local Qwen model in separate conversations. Each view uses a vision request followed by structured extraction if readable. This can take longer than V4.
3. Use **Read transcript** to inspect the unverified text. When readings conflict, the dialog separates the two drafts. If names disagree, a row is ambiguous, or row counts differ, the app withholds the affected rows. If only a quantity or instruction differs, it withholds the conflicting field where possible. The draft PDF highlights unresolved fields. Try a sharper full-page photo. Ask the prescriber to clarify uncertain handwriting.
4. For a difficult line, open **OCR**, drag tightly around one line and select **Qwen handwriting**. A closer view gives the model more pixels for that word. Disagreement is masked with **[?]**. This separate check cannot populate the report. Missing strokes cannot be recovered from the source with certainty.
5. Select the output language beside **Enhanced preview**. Review fields, checkboxes, Ask responses, Timing and PDF labels support English, Bengali, Hindi, Tamil, Telugu, Marathi, Gujarati, Urdu, Nepali and Assamese. The navigation and technical messages remain in English. Choose the printed input language independently on **OCR**. Automatic question language detection is heuristic, particularly for shared scripts. Use the manual choice for ambiguous cases.
6. Review each field beside the original. Names, numbers, units and directions stay in their source language. Whitespace and equivalent Unicode representations are normalized. Never fill gaps just to export. The review checkboxes are available for incomplete drafts. Export is available whether or not review is complete.

**For a paper.** The two views can repeat the same mistake. Image processing can also obscure faint marks, increase omissions or change line breaks. Test accuracy on separately labelled handwriting before claiming an improvement. The word-classifier benchmark below has a different scope. No Qwen retraining was performed. The original Bengali viva guide remains unchanged.

## Handwritten word recognition · V4 ensemble retained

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

## Research questions

1. How accurately can classifiers distinguish known handwritten medicine names from cropped images?
2. On a separate set of complete prescriptions, how often does a local vision-language model extract the correct medicine and instructions before correction?

A native PyQt5 window lets a reviewer compare the source with extracted fields. The machine learning work runs independently of that interface. The two experiments have different inputs, supervision and metrics.

## Experiment 1 · Train and evaluate handwritten word recognition

Open **training/Train_and_Compare.ipynb** in a fresh Colab CPU runtime and run the cells in order. The notebook includes all code and downloads the public dataset into the runtime. The final cell exports metrics, the confusion matrix and NumPy model weights. Keep a copy of your own run for your viva.

For local training, open PowerShell in the extracted Sehat_Guru_v8 folder after setup.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r training\requirements-comparison.txt
$env:OPENBLAS_NUM_THREADS="1"
.\.venv\Scripts\python.exe training\compare.py --output my_experiment
~~~

The delivered weights are already in **app/model**. To install your own reproduction, first check that the class count is 78, the cleaned split counts match, and the export has zero prediction mismatches. Back up the supplied weights before replacing them. The HOG + SVM option reports the supplied baseline experiment. Report your own numbers separately if you retrain.

### Method

The [Hugging Face mirror](https://huggingface.co/datasets/lance-format/handwriting-ocr) provides labelled Latin-script medication name crops from Bangladesh. See [dataset sources and limitations](training/DATASET.md). Data are downloaded for training only. No source patient scans are included in the application.

- Verify the version of each source file using its content digest. Reject blank and corrupt crops and remove exact file or normalized-image duplicates, preserving test first, then validation, then training.
- Normalize ink contrast and centre each word on a 48 × 160 canvas. Extract 4,068 histogram of oriented gradients (HOG) features at two cell sizes. These describe the local direction of pen strokes.
- Use the same features for a nearest-class-centre classifier, one-nearest-neighbour and a support vector machine (SVM) with a radial basis function kernel. The first averages examples within each class. The second compares with individual examples. The third learns nonlinear boundaries.
- Fix C = 2 and gamma = 0.5 from the earlier validation search. Training uses 2,885 crops. Validation uses 753. The test set has 747 crops. The rerun uses the same holdout as the prior project, so it is a reproducibility check. Writer overlap and near-duplicates may remain.

| Classifier | Validation accuracy | Test correct | Test accuracy | Test macro F1 |
|---|---:|---:|---:|---:|
| Nearest centroid | 58.70% | 362 / 747 | 48.46% | 0.469 |
| One nearest neighbour | 77.82% | 492 / 747 | 65.86% | 0.645 |
| RBF SVM | 81.54% | 540 / 747 | 72.29% | 0.713 |

The SVM recognized 48 more test crops than its nearest-neighbour baseline. It still misclassified 207 crops. Every prediction is restricted to one of 78 labels. The vote share shows how many pairwise classifiers a label won among its 77 contests. It is not the probability that a drug name is correct. Even a completely unfamiliar word can win all its contests. This is why the UI keeps those guesses separate from the medication report.

The measured outputs are in **training/results_comparison**. Each row of the confusion matrix is the reference class, each column the prediction. Macro F1 averages the per-class F1 scores with equal weights. The earlier validation evidence and figures are retained in **training/results_baseline**. The older optional CNN implementation differs from the trained V4 ensemble.

## Experiment 2 · Full-page transcription with local Qwen

The app uses the existing pretrained **qwen3.5:4b** through the local Ollama service. Qwen was not trained or fine-tuned during this project. The project makes no claim of clinical-grade handwriting recognition.

1. Correct image orientation and reject nearly uniform images. Check the installed tag and its declared vision capability on the local Ollama service.
2. Ask the model to classify the page and copy visible medication lines. Stop on unrelated pages. Retry unreadable pages with enhancement and withhold uncorroborated results. The model can still make a wrong decision.
3. Extract medicine name, strength, dose, frequency, timing and duration with a second text-only structured request. Prompts and schemas are in **app/prompts.py**.
4. Repeat on the enhanced page. Match complete evidence lines and case-sensitive field spans, then compare rows in order across views. Lighting correction uses a blurred grayscale background, partial shading correction, contrast stretching and mild sharpening. There is no generative image restoration or spell correction. Unsupported fields are blanked. A quote can itself be wrong, and a matching substring can still belong to a different drug. Check the original photograph for omissions, extra rows, digit errors and swapped values.
5. Timing previews the draft immediately. A row check records comparison even if details are missing. Editing revokes that check and the whole-page check. Draft export includes the available fields and review states. The timing record preserves source wording without calculating doses or times.
6. Ask uses row numbers, names and field keywords to retrieve draft data with localized labels. General health questions follow the separate educational path described above. The program displays field values directly and preserves source wording. This is a transcription aid, with no drug database, interaction checker or medical verification.

### OCR and ML lab

With the OCR tab open, draw around a single line. Qwen handwriting checks the original and enhanced selection in two requests. Run Tesseract compares block and sparse layouts, favouring the pass with the most tokens scoring at least 80. Mean score breaks ties. The default display marks uncertain readings with [unclear]. The optional unfiltered view may contain entirely wrong words or digits. Neither view writes back to the review table.

For ML lab, select only one Latin-script name. A shape check warns about tall or square crops. This heuristic may reject short words or miss multi-word selections. Inspect the preview and retry if necessary.

### Measure full-page performance on your laptop

The two supplied cases check software behaviour only. Run **Evaluate-Samples.cmd** to test connectivity and live extraction. The blank page is rejected before model inference. For a defensible evaluation, collect a separate, approved set of fictional or de-identified scans with independently checked reference labels. A pilot of 30–50 pages is a practical start. Include clear, cursive, difficult and irrelevant inputs. Record counts and keep writers and templates used during prompt development out of the final test when possible.

Copy the format in **app/demo/labels.json** into your own folder as **labels.json**. Each image path is relative to this file. Use an empty string for an absent field. For clear pages with ambiguous handwriting, document the annotation decision and abstentions separately. Confirm clinical transcriptions with a qualified reviewer. Keep all reference labels outside the model prompt.

~~~powershell
.\.venv\Scripts\python.exe app\evaluate.py my_test\labels.json --out my_test\run01.json
~~~

The evaluator scores unedited extraction. It preserves case, units and punctuation after Unicode NFC and whitespace normalization. The **by_view** section records original, enhanced and combined metrics for the same inputs. The enhanced path shares the initial blank and unrelated-page checks. Skipped views count as empty, so this is a comparison inside the pipeline. Read **enhanced_run**, **disagreement** and **withheld_rows** for each page. Withheld names count as missed when the reference has a medicine. For a controlled study, also record how many rows were withheld, timings, model version and input conditions. Names are compared per page as multisets, so duplicate and extra predictions count. Other fields are paired with their associated medicine name. A swapped strength is an error. Whole-row matching requires all six fields. Blank reference values contribute no positive field. Predicting a value for one counts as a false positive. Document accuracy measures the page category separately. A null metric has no denominator.

Report precision, recall, F1, number of missing fields, error examples and inference time. Keep raw and human-corrected results separate. No full-page accuracy is available until this experiment runs. Never use the word-classification accuracy for this purpose.

## Demonstration and viva

Start with the training results. Draw a crop and explain why the fixed classifier can suggest an incorrect name for a fictional word. Click Analyze with Qwen to run actual inference. Show the source lines and review stage. Clear one field and export a draft to demonstrate Pending. Restore only a verifiable value. Finish with the reviewed timing record. If Ollama is unavailable, explicitly label Practice as a UI walkthrough.

**What did we train?** Two CNNs for the ensemble and three earlier supervised baselines on labelled word crops. Qwen is a pretrained component.

**Why use a local model?** It works through the existing local Ollama installation and avoids a paid inference API. Real latency depends on the laptop.

**Why do we need a reviewer?** Both transcription and extraction can introduce errors. A structured JSON response guarantees neither medical correctness nor completeness.

**How can the work improve?** Evaluate writer-disjoint full pages, study unknown medicine names and compare extraction errors by handwriting quality and language.

## References and privacy

- [Ollama model card](https://ollama.com/library/qwen3.5:4b), [vision inputs](https://docs.ollama.com/capabilities/vision) and [structured output](https://docs.ollama.com/capabilities/structured-outputs)
- [Qubrid tutorial that inspired the workflow](https://www.youtube.com/watch?v=EYr0-IDm78g)
- [WHO guidance on multimodal models in health](https://www.who.int/news/item/18-01-2024-who-releases-ai-ethics-and-governance-guidance-for-large-multi-modal-models)

Only the desktop and local Ollama service handle the selected image in the live workflow. Local services, operating systems and backup tools may retain data. Use fictional examples for presentations. The app writes reports only on request. The evaluator writes numeric results and document categories. Git repositories and public submissions should exclude patient data, environment folders, exported reports and dataset caches. Check dataset and software licence terms before redistribution.

## Included resources

**app/tessdata** contains ten Tesseract language files. The seven added packs come from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). See **app/tessdata/LICENSE**. Install the Tesseract executable separately for printed OCR. **app/fonts** contains Noto Sans fonts with their license in **LICENSE.txt**. Fonts are registered in this application only.
