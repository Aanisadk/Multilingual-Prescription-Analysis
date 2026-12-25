# Reading the timing results

These are measurements from one Linux environment with Python 3.12.16, PyQt5 5.15.11, Pillow 13.0.0, NumPy 2.3.5 and Tesseract 5.5.0. Host scheduling and load can change timings. The examples use fictional pages. No live model or patient data was used.

- **ask.json** records routing, direct calls, planned calls and offscreen Qt text insertion. Each time is in microseconds. Divide by 1,000 to get milliseconds. The desktop run used one warm-up round. The core run used two. The screenshot shows one example and can differ from the median.
- **paths.json** and **path_batches.csv** compare five solvers. The 500 correctness cases have 3 to 8 nodes, directed forward edges with probability 0.45, integer costs from 0 to 20 and seed 808. First and last nodes are the endpoints. The independent recursive search checks the optimum. Separately, for speed, the app builds 80 graphs using default weights before timing. Each batch uses 40 labels, once with and once without a possible saved answer. Safety cases have only one path. Seed 801 shuffles the order. Ignore the first five batches. The graph check inside ask.json is a separate Dijkstra-only test that also allows cycles.
- **printed.csv** contains 144 readings. Each of 12 generated pages has a clean, shaded and blurred version. The images have 1,536 by 480 pixels. Tesseract uses English, page segmentation 6 and one thread. Seed 802 shuffles pages and filters after one warm-up. The app filter estimates background light and sharpens text. The test-only Sauvola filter uses a 31-pixel window, k of 0.2 and R of 128. **printed.json** divides total Levenshtein edits by total reference characters after collapsing whitespace. It preserves case. The three groups each contain 1,611 characters. This test does not measure prescription field accuracy.
- **paired.json** compares the app's multi-pass OCR on three bundled printed images with one versus two workers. Four rounds alternate execution order, with no discarded pairs. Equality includes text, confidence, line types, boxes and language. Medians pool the 12 calls for each setting.
- **timeout.json** records one simulated 61-second delay with the actual 59-second desktop budget. The automated test uses a shorter time limit. This is distinct from measuring a live model. The timeout releases the window even when an earlier task finishes late.

Run 06 and 07 to repeat the experiments. Commands 05 and 08 measure your local Qwen setup. Keep full responses, refusals, unavailable results and timeouts separate when comparing timings.

## Reading list

- [E. W. Dijkstra, A note on two problems in connexion with graphs, 1959](https://doi.org/10.1007/BF01386390)
- [R. Bellman, On a routing problem, 1958](https://doi.org/10.1090/qam/102435)
- [R. W. Floyd, Algorithm 97, Shortest path, 1962](https://doi.org/10.1145/367766.368168)
- [MIT 6.006, shortest paths in directed acyclic graphs and Dijkstra](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-fall-2011/6277a1f06100c26a7ff21031af6757b5_MIT6_006F11_lec16.pdf)
- [R. Smith, An Overview of the Tesseract OCR Engine, 2007](https://doi.org/10.1109/ICDAR.2007.4376991)
- [J. Sauvola and M. Pietikäinen, Adaptive document image binarization, 2000](https://doi.org/10.1016/S0031-3203(99)00055-2)
- [NIST, Levenshtein distance](https://xlinux.nist.gov/dads/HTML/Levenshtein.html)
