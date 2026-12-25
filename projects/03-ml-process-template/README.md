# Machine learning process template

**English** · [Português](README.pt-BR.md)

The course lays out a 15-step recipe for building a classifier, applied to "predicting whether an industrial machine needs maintenance from 178 IoT sensor readings", on data it calls fictitious. The file is the UCI Epileptic Seizure Recognition dataset, in the same order and with the same values, minus the column that identifies the recording: 500 EEG recordings of 23.6 s (Andrzejak et al., 2001), each cut into 23 one-second windows. "Maintenance" is the epileptic seizure class.

I followed the course's 15 steps, using the recording each window came from. Notebook text and charts are in Portuguese.

![One recording per class](figures/one-recording-per-class.png)

## Results

| | course | here |
|---|---|---|
| split | windows drawn at random, no seed: every test window has siblings from the same recording in training | by recording (350/75/75), stratified by class |
| logistic regression | 178 raw readings, AUC 0.55 | validation AUC 0.51 on raw readings; 0.994 on six amplitude summaries |
| balancing | 50/50 undersampling | none: undersampling drops 60% of the training set, gives the same AUC and only shifts the threshold |
| selection | keeps the tuned XGBoost even though its AUC is below the default one | bootstrap over recordings: XGBoost and the six-feature logistic regression are indistinguishable; tuning adds 0.001 |
| evaluation | per-window metrics at a 0.5 threshold | test AUC 0.990 for XGBoost and 0.986 for the six-feature logistic regression, false alarms per hour and a per-recording decision |

- **Why the linear model fails.** Each column is a position in the window and the wave can start anywhere: every position averages near zero in both classes, and what sets seizures apart is spread, five times larger. With standard deviation, line length and four other summaries, logistic regression reaches an AUC of 0.994 in validation, close to XGBoost (0.996). On the test set, logistic regression gets 0.986 and XGBoost 0.990.
- **Splitting by recording changes little here.** Cross-validated AUC goes from 0.9956 (shuffled windows) to 0.9947 (recordings kept apart). The large-leakage hypothesis did not hold: seizure amplitude is similar across recordings.
- **Where the errors are.** Almost every false alarm comes from recordings of the epileptogenic zone between seizures (6.4% of that class's windows); none from healthy volunteers.
- **Alarms per hour.** A per-window specificity of 98.3% becomes 60 false alarms per hour for a monitor that scores one window per second. Raising the threshold to 0.99 still leaves 23 per hour and drops recall to 0.60. Deciding per recording (alarm when two or more windows pass 0.5), all 15 seizure recordings in the test set are caught and one of the 60 others fires.

![Mean and standard deviation of each window position](figures/mean-vs-spread.png)

![Recall against false alarms per hour](figures/recall-vs-false-alarms.png)

## Data

`data/epileptic_seizure_windows.csv.gz` is the UCI dataset (Epileptic Seizure Recognition, ID 388, CC BY 4.0) with its `window_id` column, formatted `X<position>.<recording>`. UCI has taken the dataset down; this copy came from a GitHub mirror and was checked against the course's `dataset.csv`: same 11,500 rows in the same order, same values, and the course's target is `y == 1`. Original source: R. G. Andrzejak et al., *Physical Review E* 64, 061907 (2001).

## Files

| file | contents |
|---|---|
| `eeg_windows.py` | loading, split by recording, amplitude features, metrics, alarms per hour, bootstrap |
| `ml_process_template.ipynb` | the 15 steps |
| `test_eeg_windows.py` | 6 tests |

The notebook takes from 15 to 40 minutes depending on the machine (the hyperparameter search is the slow part) and saves the model under `models/`, outside git.
